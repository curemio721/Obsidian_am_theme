#!/usr/bin/env python3
"""
Migrate Echo Clips (Xiaohongshu + WeChat/Web/Bilibili -> Others) to Obsidian.
- Compresses images to WebP (max 1600px, quality 82)
- Copies videos into Obsidian Attachments/xhs/<note_id>/ (for Mac + iOS playback)
- Supports two-stage workflow: --export (for AI tagging) and --apply (write notes)
"""
import os
import re
import sys
import json
import time
import shutil
import argparse
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

ECHO_WEB = Path("/Users/shen/Movies/Echo Clips/web")
VAULT = Path("/Users/shen/Library/Mobile Documents/iCloud~md~obsidian/Documents/markdown")
CLIP_XHS = VAULT / "Clippings/Xiaohongshu"
CLIP_OTHERS = VAULT / "Clippings/Others"
ATT_XHS = VAULT / "Attachments/xhs"
ATT_OTHERS = VAULT / "Attachments/others"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".gif"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
WORKERS = 6


def sanitize_filename(name: str, max_len: int = 55) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" ._-")
    if len(name) > max_len:
        name = name[:max_len].rstrip(" ._-")
    return name or "无标题"


def yaml_escape(val: str) -> str:
    val = str(val or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").strip()
    return f'"{val}"'


def extract_date(meta: dict) -> tuple[str, str]:
    pub = str(meta.get("publishedAt") or "").strip()
    sav = str(meta.get("createdAt") or "").strip()
    pub_date = pub[:10] if len(pub) >= 10 else (sav[:10] if len(sav) >= 10 else "2026-01-01")
    sav_date = sav[:10] if len(sav) >= 10 else pub_date
    return pub_date, sav_date


def normalize_author(meta: dict) -> str:
    a = meta.get("author")
    if isinstance(a, dict):
        return str(a.get("name") or a.get("nickname") or a.get("handle") or "").strip()
    return str(a or "").strip()


def discover_posts(filter_dirs: list[str] | None = None) -> list[dict]:
    posts = []
    filter_set = set(filter_dirs) if filter_dirs else None

    for root, _, files in os.walk(ECHO_WEB):
        if "meta.json" not in files:
            continue
        pdir = Path(root)
        if filter_set is not None and pdir.name not in filter_set:
            continue
        try:
            meta = json.loads((pdir / "meta.json").read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue

        src_raw = str(meta.get("source") or "").lower().strip()
        url = str(meta.get("pageURL") or "").strip()
        rel = str(pdir.relative_to(ECHO_WEB))
        is_xhs = (
            "xiaohongshu" in src_raw or "xhs" in src_raw
            or "xiaohongshu.com" in url.lower() or "小红书" in rel
        )
        source = "xiaohongshu" if is_xhs else (src_raw or "web")
        note_id = str(meta.get("noteID") or pdir.name.split("_")[-1]).strip()

        pub_date, sav_date = extract_date(meta)
        title = str(meta.get("title") or "").strip()
        author = normalize_author(meta)
        text = str(meta.get("text") or "").strip()

        # Fallback text from note.md if meta["text"] is empty
        note_md_path = pdir / "note.md"
        note_md = note_md_path.read_text(encoding="utf-8", errors="ignore") if note_md_path.exists() else ""
        if not text and note_md:
            text = note_md[:1500]

        img_dir = pdir / "images"
        imgs = sorted(
            [f for f in img_dir.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS],
            key=lambda x: x.name,
        ) if img_dir.exists() else []

        vids = sorted(
            [f for f in pdir.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXTS],
            key=lambda x: x.name,
        )

        folder_group = rel.split(os.sep)[0] if os.sep in rel else ""

        posts.append({
            "note_id": note_id,
            "dir": str(pdir),
            "dir_name": pdir.name,
            "source": source,
            "is_xhs": is_xhs,
            "folder_group": folder_group,
            "title": title,
            "author": author,
            "url": url,
            "published": pub_date,
            "saved": sav_date,
            "text_preview": text[:600],
            "image_count": len(imgs),
            "video_count": len(vids),
        })

    posts.sort(key=lambda x: (x["published"], x["note_id"]), reverse=True)
    return posts


def compress_image(src: Path, dst_dir: Path) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    if ext == ".gif":
        dst = dst_dir / src.name
        if not dst.exists():
            shutil.copy2(src, dst)
        return dst

    dst = dst_dir / f"{src.stem}.webp"
    if dst.exists() and dst.stat().st_size > 0:
        return dst

    tmp = dst_dir / f"{src.stem}.tmp.webp"
    res = subprocess.run(
        ["magick", str(src), "-auto-orient", "-resize", "1600x1600>", "-quality", "82", str(tmp)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=60,
    )
    if res.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
        # If source was already webp and smaller, keep original
        if ext == ".webp" and tmp.stat().st_size >= src.stat().st_size:
            tmp.unlink()
            shutil.copy2(src, dst)
        else:
            tmp.rename(dst)
        return dst
    else:
        if tmp.exists():
            tmp.unlink()
        fallback = dst_dir / src.name
        shutil.copy2(src, fallback)
        return fallback


def parse_echo_note_body(pdir: Path, is_xhs: bool, meta: dict) -> str:
    note_md_path = pdir / "note.md"
    note_md = note_md_path.read_text(encoding="utf-8", errors="ignore") if note_md_path.exists() else ""

    if is_xhs:
        # Prefer clean meta["text"], fallback to ## Text section in note.md
        text = str(meta.get("text") or "").strip()
        if not text and note_md:
            m = re.search(r"## Text\s*\n+(.*?)(?:\n+## Images\b|\Z)", note_md, re.S)
            if m:
                text = m.group(1).strip()
        return text

    # For WeChat / Web / Bilibili: strip Echo's top "# Title" + "- Key: Val" header block
    lines = note_md.splitlines()
    i = 0
    if i < len(lines) and lines[i].startswith("# "):
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    while i < len(lines) and re.match(r"^- (Author|Source|Note ID|URL|Saved|Images|Video|Published):", lines[i]):
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    body = "\n".join(lines[i:]).strip()
    # Strip trailing standalone "## Images" if Echo appended duplicates? Keep inline images intact.
    return body or str(meta.get("text") or "").strip()


def process_one_post(post: dict, ai_meta: dict) -> dict:
    pdir = Path(post["dir"])
    meta = json.loads((pdir / "meta.json").read_text(encoding="utf-8", errors="ignore"))
    is_xhs = post["is_xhs"]
    note_id = post["note_id"]

    out_clip_dir = CLIP_XHS if is_xhs else CLIP_OTHERS
    att_base = ATT_XHS if is_xhs else ATT_OTHERS
    att_rel_prefix = f"Attachments/{'xhs' if is_xhs else 'others'}/{note_id}"
    att_dir = att_base / note_id

    # 1. Process images
    img_dir = pdir / "images"
    orig_imgs = sorted(
        [f for f in img_dir.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS],
        key=lambda x: x.name,
    ) if img_dir.exists() else []

    img_name_map = {}  # "images/01.png" -> "Attachments/xhs/<id>/01.webp"
    saved_img_rels = []
    orig_img_bytes = 0
    new_img_bytes = 0

    for img in orig_imgs:
        orig_img_bytes += img.stat().st_size
        dst = compress_image(img, att_dir)
        new_img_bytes += dst.stat().st_size
        rel_path = f"{att_rel_prefix}/{dst.name}"
        img_name_map[f"images/{img.name}"] = rel_path
        img_name_map[img.name] = rel_path
        saved_img_rels.append(rel_path)

    # 2. Process videos
    vids = sorted(
        [f for f in pdir.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXTS],
        key=lambda x: x.name,
    )
    saved_vid_rels = []
    vid_bytes = 0
    for v in vids:
        att_dir.mkdir(parents=True, exist_ok=True)
        dst_v = att_dir / v.name
        if not dst_v.exists() or dst_v.stat().st_size != v.stat().st_size:
            shutil.copy2(v, dst_v)
        vid_bytes += dst_v.stat().st_size
        saved_vid_rels.append(f"{att_rel_prefix}/{dst_v.name}")

    # 3. Compose metadata
    ai = ai_meta.get(note_id, {})
    display_title = (ai.get("title") or post["title"] or "无标题").strip()
    full_title = (post["title"] or display_title).strip()
    category = (ai.get("category") or "其他").strip()
    summary = (ai.get("summary") or "").strip()
    priority = int(ai.get("priority") or 6)
    author = post["author"] or "未知作者"
    published = post["published"]
    saved = post["saved"]
    url = post["url"]
    source = post["source"]
    has_video = len(saved_vid_rels) > 0
    cover = saved_img_rels[0] if saved_img_rels else ""

    # 4. Build body
    body = parse_echo_note_body(pdir, is_xhs, meta)

    if is_xhs:
        media_blocks = []
        if saved_vid_rels:
            for vr in saved_vid_rels:
                media_blocks.append(f"![[{vr}]]")
            # For video posts with >1 image (beyond single video poster), also include images
            if len(saved_img_rels) > 1:
                media_blocks.append(" ".join(f"![[{ir}]]" for ir in saved_img_rels))
        elif saved_img_rels:
            media_blocks.append(" ".join(f"![[{ir}]]" for ir in saved_img_rels))

        parts = []
        if body:
            parts.append(body)
        if media_blocks:
            parts.append("\n\n".join(media_blocks))
        final_body = "\n\n".join(parts)
    else:
        # Replace inline ![](images/xx.png) with ![[Attachments/others/<id>/xx.webp]]
        used_imgs = set()

        def repl_inline(m):
            ref = m.group(1).strip()
            if ref in img_name_map:
                used_imgs.add(img_name_map[ref])
                return f"![[{img_name_map[ref]}]]"
            base_name = Path(ref).name
            if base_name in img_name_map:
                used_imgs.add(img_name_map[base_name])
                return f"![[{img_name_map[base_name]}]]"
            return m.group(0)

        final_body = re.sub(r'!\[[^\]]*\]\(([^)]+)\)', repl_inline, body)
        # Append any videos or unreferenced images
        extra = []
        for vr in saved_vid_rels:
            extra.append(f"![[{vr}]]")
        unreferenced = [ir for ir in saved_img_rels if ir not in used_imgs]
        if unreferenced:
            extra.append(" ".join(f"![[{ir}]]" for ir in unreferenced))
        if extra:
            final_body = (final_body + "\n\n" + "\n\n".join(extra)).strip()

    # 5. Assemble Markdown
    tags = [f"clipping/{source}"]
    if category:
        tags.append(category.replace("/", "-").replace(" ", ""))

    fm_lines = [
        "---",
        f"title: {yaml_escape(full_title)}",
        f"source: {source}",
        f"author: {yaml_escape(author)}",
        f"note_id: {yaml_escape(note_id)}",
        f"url: {yaml_escape(url)}",
        f"published: {published}",
        f"saved: {saved}",
        f"category: {yaml_escape(category)}",
        f"summary: {yaml_escape(summary)}",
        f"priority: {priority}",
        "status: unread",
        f"has_video: {'true' if has_video else 'false'}",
        f"cover: {yaml_escape(cover)}",
        "cssclasses:",
        "  - x-clipping",
    ] + (["  - xhs-grid"] if is_xhs else []) + [
        "tags:",
    ] + [f"  - {t}" for t in tags] + ["---"]

    link_part = f" · [查看原帖]({url})" if url else ""
    header = f"# {full_title}\n\n> **作者**：{author} · **发布**：{published}{link_part}<br>**AI 摘要**：{summary}"

    md_content = "\n".join(fm_lines) + "\n\n" + header + "\n\n" + final_body + "\n"

    # 6. Write file
    out_clip_dir.mkdir(parents=True, exist_ok=True)
    safe_title = sanitize_filename(display_title)
    fname = f"{published} - {safe_title}.md"
    out_path = out_clip_dir / fname
    if out_path.exists():
        # Check if same note_id; if different, disambiguate
        existing = out_path.read_text(encoding="utf-8", errors="ignore")
        if f'note_id: "{note_id}"' not in existing:
            out_path = out_clip_dir / f"{published} - {safe_title} ({note_id[-5:]}).md"

    out_path.write_text(md_content, encoding="utf-8")

    return {
        "note_id": note_id,
        "source": source,
        "out_path": str(out_path),
        "orig_img_bytes": orig_img_bytes,
        "new_img_bytes": new_img_bytes,
        "vid_bytes": vid_bytes,
        "img_count": len(saved_img_rels),
        "vid_count": len(saved_vid_rels),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dirs", nargs="*", help="Only process specific Echo directory names")
    parser.add_argument("--export", help="Export posts metadata JSON for AI tagging")
    parser.add_argument("--apply", action="store_true", help="Apply migration")
    parser.add_argument("--meta-json", help="Path to AI tagging JSON keyed by note_id")
    args = parser.parse_args()

    posts = discover_posts(args.dirs)
    print(f"Discovered {len(posts)} posts.", flush=True)

    if args.export:
        Path(args.export).write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Exported to {args.export}", flush=True)
        return

    if args.apply:
        ai_meta = {}
        if args.meta_json and Path(args.meta_json).exists():
            ai_meta = json.loads(Path(args.meta_json).read_text(encoding="utf-8"))

        t0 = time.time()
        results = []
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(process_one_post, p, ai_meta) for p in posts]
            for fut in as_completed(futs):
                results.append(fut.result())

        orig_img = sum(r["orig_img_bytes"] for r in results)
        new_img = sum(r["new_img_bytes"] for r in results)
        vid_b = sum(r["vid_bytes"] for r in results)
        print(f"\nDone {len(results)} posts in {time.time()-t0:.1f}s:")
        print(f"  Images: {orig_img/1048576:.1f} MB -> {new_img/1048576:.1f} MB")
        print(f"  Videos: {vid_b/1048576:.1f} MB")
        for r in results[:10]:
            print(f"  -> [{r['source']}] {r['out_path']} ({r['img_count']} imgs, {r['vid_count']} vids)")


if __name__ == "__main__":
    main()
