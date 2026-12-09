#!/usr/bin/env python3
"""
全量迁移脚本：把 Echo 中的全部 X-Article 和 X 推文批量转换为 Obsidian Markdown。
先转换所有 X-Article，再转换所有普通推文，确保所有双链与封面图 100% 命中。
"""

import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import echo_x_to_obsidian as conv

SCRATCH = Path("/Users/shen/Library/Application Support/orca/agy-sessions/45a773b26d2d5edbe0fcf6286a52845c/brain/7faaad45-acfb-41bc-bfe6-4088a710fc71/scratch")
MANIFEST_PATH = SCRATCH / "x_manifest.json"
VIDEO_CACHE_PATH = SCRATCH / "fx_video_cache.json"
AI_META_DIR = SCRATCH / "ai_meta"


def load_all_ai_meta() -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for p in sorted(AI_META_DIR.glob("meta_*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged.update(data)
    return merged


def main():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    video_cache = json.loads(VIDEO_CACHE_PATH.read_text(encoding="utf-8")) if VIDEO_CACHE_PATH.exists() else {}
    ai_meta_all = load_all_ai_meta()

    print(f"Manifest: {len(manifest)} posts | AI meta: {len(ai_meta_all)} | Video cache: {len(video_cache)}")

    # 覆盖 fetch_fxtwitter_videos 使用本地缓存（避免全量转换时发网络请求）
    url_to_id = {}
    for item in manifest:
        if item.get("pageURL"):
            url_to_id[item["pageURL"]] = item["id"]

    def cached_fetch_videos(page_url: str) -> list[dict]:
        pid = url_to_id.get(page_url)
        if pid and pid in video_cache:
            return video_cache[pid]
        m = re.search(r"/status/(\d+)", page_url or "")
        if m and m.group(1) in video_cache:
            return video_cache[m.group(1)]
        return []

    conv.fetch_fxtwitter_videos = cached_fetch_videos

    # 清空 Clippings/X 下旧的试点 .md 文件（保留 X 收藏库.base）
    conv.OUT_NOTES_DIR.mkdir(parents=True, exist_ok=True)
    conv.OUT_ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    for f in conv.OUT_NOTES_DIR.glob("*.md"):
        f.unlink()
    for f in conv.OUT_ARTICLES_DIR.glob("*.md"):
        f.unlink()

    # 按两阶段转换：1) 先转全部 X-Article  2) 再转全部普通推文
    articles = [p for p in manifest if p["is_article"]]
    tweets = [p for p in manifest if not p["is_article"]]

    used_filenames: set[Path] = set()
    cat_counter = Counter()
    prio_counter = Counter()

    def run_one(item: dict):
        pid = item["id"]
        is_art = item["is_article"]
        echo_folder = item.get("echo_folder", "")
        ai = dict(ai_meta_all.get(pid, {}))

        # 使用 convert_post 生成
        out_path, cover_rel = conv.convert_post(Path(item["dir"]), ai_meta=ai, is_article=is_art)

        # 如果文件名撞车（同日同标题），追加短 ID 后缀防覆盖
        if out_path in used_filenames:
            short_id = pid[-5:]
            new_path = out_path.with_name(f"{out_path.stem} ({short_id}).md")
            out_path.rename(new_path)
            out_path = new_path
        used_filenames.add(out_path)

        # 补充 echo_folder 属性；如果原在「X - 看过」则把 status 设为 read
        txt = out_path.read_text(encoding="utf-8")
        if echo_folder:
            txt = txt.replace(
                "status: unread\n",
                f"status: {'read' if echo_folder == 'X - 看过' else 'unread'}\necho_folder: {conv.yaml_quote(echo_folder)}\n",
                1,
            )
            out_path.write_text(txt, encoding="utf-8")

        # 注册到 _CONVERTED_ARTICLES 以便后续普通推文双链直接命中（含正确文件名和 AI 元数据）
        if is_art:
            conv._CONVERTED_ARTICLES[pid] = {
                "stem": out_path.stem,
                "rel_path": f"Clippings/X/Articles/{out_path.stem}",
                "cover": cover_rel,
            }

        cat_counter[ai.get("category", "待分类")] += 1
        prio_counter[ai.get("priority", 5)] += 1

    for idx, item in enumerate(articles, 1):
        run_one(item)
    print(f"Converted {len(articles)} X-Articles.")

    for idx, item in enumerate(tweets, 1):
        run_one(item)
    print(f"Converted {len(tweets)} regular X tweets.")

    print("\n=== CATEGORY DISTRIBUTION ===")
    for k, v in cat_counter.most_common():
        print(f"  {k:14s}: {v}")
    print("\n=== PRIORITY DISTRIBUTION ===")
    for k in sorted(prio_counter.keys(), reverse=True):
        print(f"  P{k:<2d}: {prio_counter[k]}")


if __name__ == "__main__":
    main()
