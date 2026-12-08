# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 多用戶訂閱與組合快取排程器
1. --build：從 Firebase Firestore 讀取有效訂閱清單，依勾選組合去重產片與建置 GitHub Pages。
   （若尚未設定 FIREBASE_SERVICE_ACCOUNT_JSON 或無訂閱資料，自動回退為單人預設模式）
2. --push：依 dispatch_plan.json 將各組合專屬播放頁 Flex 卡片推播至對應訂閱者的 LINE。
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

from build_pages import build_github_pages_bundle
from config import BASE_DIR, DEFAULT_MODULES, WORK_DIR
from line_sender import push_flex_to_users
from main import run_pipeline

DISPATCH_PLAN_PATH = WORK_DIR / "dispatch_plan.json"


def _normalize_subscription(raw: dict, fallback_uid: str = "") -> dict | None:
    """標準化單筆訂閱資料，若未啟用則回傳 None"""
    if raw.get("active", True) is False:
        return None
    uid = str(raw.get("user_id") or fallback_uid).strip()
    if not uid:
        return None

    modules = dict(DEFAULT_MODULES)
    raw_mods = raw.get("modules")
    if isinstance(raw_mods, dict):
        for k in modules:
            if k in raw_mods:
                modules[k] = bool(raw_mods[k])

    if not any(modules.values()):
        return None

    style = str(raw.get("style") or "auto").strip().lower()
    valid_styles = (
        "auto",
        "ghibli",
        "realistic",
        "ink_wash",
        "watercolor_floral",
        "taiwan_landmark",
        "festive_gold",
        "dark_fintech",
    )
    if style not in valid_styles:
        style = "auto"

    voice = str(raw.get("voice") or "auto").strip().lower()
    if voice not in ("auto", "male", "female"):
        voice = "auto"

    return {
        "user_id": uid,
        "modules": modules,
        "style": style,
        "voice": voice,
    }


def _load_subscriptions() -> list[dict]:
    """從 Firestore 讀取訂閱清單；未設定金鑰或尚無訂閱者時回退至 LINE_USER_ID 預設組合"""
    sa_raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    default_uid = os.environ.get("LINE_USER_ID", "").strip()
    subs: list[dict] = []

    if sa_raw:
        try:
            import firebase_admin
            from firebase_admin import credentials, firestore

            cred_dict = json.loads(sa_raw) if sa_raw.startswith("{") else json.loads(Path(sa_raw).read_text(encoding="utf-8"))
            if not firebase_admin._apps:
                firebase_admin.initialize_app(credentials.Certificate(cred_dict))
            db = firestore.client()

            for doc in db.collection("morning_subscriptions").stream():
                item = _normalize_subscription(doc.to_dict() or {}, fallback_uid=doc.id)
                if item:
                    subs.append(item)
            print(f"已從 Firestore 載入 {len(subs)} 筆有效訂閱。")
        except Exception as exc:
            print(f"[警告] 讀取 Firestore 失敗，將暫時改用單人預設模式：{exc}")

    if not subs and default_uid:
        subs.append(
            {
                "user_id": default_uid,
                "modules": dict(DEFAULT_MODULES),
                "style": "auto",
                "voice": "auto",
            }
        )
        print("目前無雲端訂閱資料，已啟用單人預設模式（LINE_USER_ID）。")

    return subs


def _combo_signature(sub: dict) -> tuple[str, dict]:
    """依訂閱偏好產生去重用的唯一雜湊鍵"""
    spec = {
        "modules": {k: sub["modules"][k] for k in sorted(DEFAULT_MODULES.keys())},
        "style": sub["style"],
        "voice": sub["voice"],
    }
    raw = json.dumps(spec, sort_keys=True, ensure_ascii=False)
    combo_id = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
    return combo_id, spec


def build_all_subscriptions() -> None:
    """依訂閱組合去重產片，並建置 GitHub Pages 靜態網站"""
    subs = _load_subscriptions()
    if not subs:
        raise RuntimeError("找不到任何訂閱者與預設 LINE_USER_ID，無法產出。")

    grouped: dict[str, dict] = {}
    for sub in subs:
        combo_id, spec = _combo_signature(sub)
        if combo_id not in grouped:
            grouped[combo_id] = {"spec": spec, "user_ids": []}
        if sub["user_id"] not in grouped[combo_id]["user_ids"]:
            grouped[combo_id]["user_ids"].append(sub["user_id"])

    pages_root = BASE_DIR / "pages_dist"
    if pages_root.exists():
        shutil.rmtree(pages_root)
    pages_root.mkdir(parents=True, exist_ok=True)

    dispatch_plan: list[dict] = []
    print(f"共 {len(subs)} 位訂閱者，合併為 {len(grouped)} 組影片組合。")

    for idx, (combo_id, group) in enumerate(grouped.items()):
        spec = group["spec"]
        os.environ["MORNING_MODULES"] = json.dumps(spec["modules"])
        style_arg = None if spec["style"] == "auto" else spec["style"]
        voice_arg = None if spec["voice"] == "auto" else spec["voice"]

        print(f"\n=== 產出組合 {idx + 1}/{len(grouped)} ({combo_id})：共 {len(group['user_ids'])} 人 ===")
        run_pipeline(cloud_mode=True, style_override=style_arg, voice_override=voice_arg)

        combo_dir = pages_root / "c" / combo_id
        build_github_pages_bundle(output_dir=combo_dir, include_liff=False)

        # 第一組同時輸出至根目錄，維持首頁與 /liff/ 入口完整
        if idx == 0:
            build_github_pages_bundle(output_dir=pages_root, include_liff=True, clean=False)
            subpath = ""
        else:
            subpath = f"c/{combo_id}/"

        dispatch_plan.append(
            {
                "combo_id": combo_id,
                "subpath": subpath,
                "user_ids": group["user_ids"],
            }
        )

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    DISPATCH_PLAN_PATH.write_text(json.dumps(dispatch_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n多用戶建置完成！分派計畫已寫入：{DISPATCH_PLAN_PATH}")


def push_all_subscriptions() -> None:
    """依 dispatch_plan.json 推播各組合專屬卡片給訂閱者"""
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    base_page_url = os.environ.get("PAGE_HTTPS_URL", "").strip()
    if not token or not base_page_url.startswith("https://"):
        raise RuntimeError("缺少 LINE_CHANNEL_ACCESS_TOKEN 或合法的 PAGE_HTTPS_URL")
    if not base_page_url.endswith("/"):
        base_page_url += "/"

    if not DISPATCH_PLAN_PATH.exists():
        raise FileNotFoundError(f"找不到分派計畫：{DISPATCH_PLAN_PATH}")

    plan = json.loads(DISPATCH_PLAN_PATH.read_text(encoding="utf-8"))
    errors: list[str] = []

    for item in plan:
        subpath = item.get("subpath", "")
        target_page = f"{base_page_url}{subpath}"
        target_preview = f"{target_page}cover.jpg"
        user_ids = item.get("user_ids", [])
        try:
            push_flex_to_users(token, user_ids, target_page, target_preview)
        except Exception as exc:
            errors.append(f"組合 {item.get('combo_id')} 推播失敗：{exc}")

    if errors:
        raise RuntimeError("\n".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="早安短影音多用戶訂閱排程器")
    parser.add_argument("--build", action="store_true", help="依訂閱清單產出全部組合影片與網頁")
    parser.add_argument("--push", action="store_true", help="推播已產出的各組合卡片至 LINE")
    args = parser.parse_args()

    if args.build:
        build_all_subscriptions()
    if args.push:
        push_all_subscriptions()
    if not args.build and not args.push:
        parser.print_help()
