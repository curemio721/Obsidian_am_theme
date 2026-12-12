#!/usr/bin/env python3
"""
One-click ingestion into ~/Knowledge/raw/ + obsidian-rag incremental indexing.
Supports:
  1. Auto-converting any new or updated PDFs inside ~/Knowledge/raw/ into page-anchored Markdown.
  2. Downloading YouTube video or playlist transcripts via yt-dlp into timestamped Markdown.
  3. Triggering obsidian-rag incremental vector + FTS5 indexing and printing a clear receipt.

Usage:
  python3 raw_ingest.py [--topic <subdir>] [--yt <url1> <url2> ...] [--force-pdf] [--no-index]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RAW_ROOT = Path.home() / "Knowledge" / "raw"
RAG_DIR = Path("/Users/shen/Projects/Obsidian_am_theme/obsidian-rag-mcp")
MANIFEST_PATH = RAW_ROOT / ".ingest_manifest.json"


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"pdfs": {}, "youtube": {}}


def save_manifest(m: dict) -> None:
    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def slugify(name: str, max_len: int = 60) -> str:
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", name).strip("-").lower()
    return s[:max_len] or "doc"


def convert_new_pdfs(manifest: dict, force: bool = False) -> list[dict]:
    import pymupdf

    converted = []
    pdfs = sorted(RAW_ROOT.rglob("*.pdf"))
    for pdf in pdfs:
        if any(part.startswith(".") for part in pdf.parts):
            continue
        rel = pdf.relative_to(RAW_ROOT).as_posix()
        st = pdf.stat()
        prev = manifest["pdfs"].get(rel)
        if not force and prev and prev.get("mtime_ns") == st.st_mtime_ns and prev.get("size") == st.st_size:
            out_md = RAW_ROOT / prev["md_rel"]
            if out_md.exists():
                continue

        # Put parsed markdown beside PDF (or under parsed/ if PDF is at root)
        parent = pdf.parent if pdf.parent != RAW_ROOT else (RAW_ROOT / "parsed-pdfs")
        parent.mkdir(parents=True, exist_ok=True)
        out_md = parent / f"pdf-{slugify(pdf.stem)}.md"

        doc = pymupdf.open(pdf)
        topic = parent.name
        lines = [
            "---",
            f'title: "{pdf.stem}"',
            "source: pdf",
            f"topic: {topic}",
            f'original_pdf: "{pdf}"',
            f"pages: {len(doc)}",
            "---",
            "",
            f"# {pdf.stem}",
            "",
            f"> **Source PDF**: `{pdf.name}` ({len(doc)} pages)",
            "",
        ]
        total_chars = 0
        for i, page in enumerate(doc, 1):
            txt = page.get_text("text").strip()
            if not txt:
                continue
            total_chars += len(txt)
            lines.append(f"## Page {i}")
            lines.append("")
            lines.append(txt)
            lines.append("")

        out_md.write_text("\n".join(lines), encoding="utf-8")
        md_rel = out_md.relative_to(RAW_ROOT).as_posix()
        manifest["pdfs"][rel] = {
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "pages": len(doc),
            "chars": total_chars,
            "md_rel": md_rel,
        }
        converted.append({"pdf": rel, "pages": len(doc), "chars": total_chars, "md": md_rel})
        print(f"  [PDF] {pdf.name} -> {md_rel} ({len(doc)} pages, {total_chars:,} chars)")
    return converted


def parse_vtt_to_sections(vtt_path: Path, interval_sec: int = 180) -> list[tuple[str, int, str]]:
    text = vtt_path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\s*\n", text)
    entries = []
    for b in blocks:
        lines = [l.strip() for l in b.splitlines() if l.strip()]
        ts_idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if ts_idx is None:
            continue
        ts = lines[ts_idx].split("-->")[0].strip()
        m = re.match(r"(?:(\d+):)?(\d+):(\d+)", ts)
        if not m:
            continue
        sec = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        body = re.sub(r"<[^>]+>", "", " ".join(lines[ts_idx + 1 :]))
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            entries.append((sec, body))

    # Deduplicate consecutive identical rolling lines
    dedup = []
    for sec, txt in entries:
        if dedup and dedup[-1][1] == txt:
            continue
        dedup.append((sec, txt))

    paras = []
    cur_start = None
    cur_words = []
    for sec, txt in dedup:
        if cur_start is None:
            cur_start = sec
        if sec - cur_start >= interval_sec and cur_words:
            h, r = divmod(cur_start, 3600)
            mn, s = divmod(r, 60)
            stamp = f"{h}:{mn:02d}:{s:02d}" if h else f"{mn:02d}:{s:02d}"
            paras.append((stamp, cur_start, " ".join(cur_words)))
            cur_start = sec
            cur_words = []
        cur_words.append(txt)
    if cur_words and cur_start is not None:
        h, r = divmod(cur_start, 3600)
        mn, s = divmod(r, 60)
        stamp = f"{h}:{mn:02d}:{s:02d}" if h else f"{mn:02d}:{s:02d}"
        paras.append((stamp, cur_start, " ".join(cur_words)))
    return paras


def ingest_youtube(urls: list[str], topic: str, manifest: dict) -> list[dict]:
    if not urls:
        return []
    out_dir = RAW_ROOT / topic
    yt_tmp = out_dir / "youtube_raw"
    yt_tmp.mkdir(parents=True, exist_ok=True)
    added = []

    for url in urls:
        print(f"  [YT] Fetching transcripts for: {url}")
        cmd = [
            "yt-dlp",
            "--skip-download",
            "--write-sub",
            "--write-auto-sub",
            "--sub-lang",
            "en,en-US,en-orig,zh-Hans,zh-CN,zh",
            "--sub-format",
            "vtt/srt/best",
            "--write-info-json",
            "-o",
            str(yt_tmp / "%(id)s.%(ext)s"),
            url,
        ]
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for info_file in sorted(yt_tmp.glob("*.info.json")):
        vid = info_file.name.removesuffix(".info.json")
        if vid in manifest["youtube"]:
            out_md = RAW_ROOT / manifest["youtube"][vid]["md_rel"]
            if out_md.exists():
                continue
        info = json.loads(info_file.read_text(encoding="utf-8"))
        title = info.get("title", vid)
        dur = info.get("duration", 0) or 0
        page_url = info.get("webpage_url", f"https://www.youtube.com/watch?v={vid}")
        upload_date = info.get("upload_date", "")
        if len(upload_date) == 8:
            upload_date = f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:8]}"

        # Prefer manual en-US / en / zh captions over auto
        vtt = None
        for suf in (".en-US.vtt", ".en.vtt", ".en-orig.vtt", ".zh-Hans.vtt", ".zh-CN.vtt", ".zh.vtt"):
            cand = yt_tmp / f"{vid}{suf}"
            if cand.exists():
                vtt = cand
                break
        if not vtt:
            print(f"  [WARN] No subtitle found for {vid} ({title})")
            continue

        paras = parse_vtt_to_sections(vtt)
        out_md = out_dir / f"yt-{slugify(title)}-{vid[:6]}.md"
        lines = [
            "---",
            f'title: "{title}"',
            "source: youtube",
            f"topic: {topic}",
            f'url: "{page_url}"',
            f"published: {upload_date}",
            f"duration_min: {round(dur / 60, 1)}",
            "---",
            "",
            f"# {title}",
            "",
            f"> **Source**: YouTube ({round(dur / 60, 1)} min) · [Watch]({page_url})",
            "",
        ]
        for stamp, sec, txt in paras:
            lines.append(f"## [{stamp}]({page_url}&t={sec}s)")
            lines.append("")
            lines.append(txt)
            lines.append("")
        out_md.write_text("\n".join(lines), encoding="utf-8")
        md_rel = out_md.relative_to(RAW_ROOT).as_posix()
        chars = sum(len(t) for _, _, t in paras)
        manifest["youtube"][vid] = {
            "title": title,
            "duration_min": round(dur / 60, 1),
            "chars": chars,
            "md_rel": md_rel,
        }
        added.append({"vid": vid, "title": title, "duration_min": round(dur / 60, 1), "md": md_rel})
        print(f"  [YT] {title} -> {md_rel} ({round(dur/60,1)} min, {chars:,} chars)")
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest PDFs and YouTube transcripts into ~/Knowledge/raw/ & obsidian-rag")
    parser.add_argument("--topic", type=str, default="general", help="Subfolder under ~/Knowledge/raw/ for YouTube transcripts")
    parser.add_argument("--yt", nargs="*", default=[], help="YouTube video or playlist URLs")
    parser.add_argument("--force-pdf", action="store_true", help="Re-parse all PDFs even if unchanged")
    parser.add_argument("--no-index", action="store_true", help="Skip obsidian-rag indexing step")
    args = parser.parse_args()

    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()

    print("=== Step 1: Scanning & Converting New PDFs ===")
    new_pdfs = convert_new_pdfs(manifest, force=args.force_pdf)
    if not new_pdfs:
        print("  (No new or modified PDFs found.)")

    new_yts = []
    if args.yt:
        print("=== Step 2: Fetching YouTube Transcripts ===")
        new_yts = ingest_youtube(args.yt, args.topic, manifest)

    save_manifest(manifest)

    if not args.no_index:
        print("=== Step 3: Incremental Indexing into obsidian-rag ===")
        sys.path.insert(0, str(RAG_DIR))
        from rag_engine import ObsidianRAG

        rag = ObsidianRAG()
        res = rag.sync(force=False)
        print(
            f"  [RAG] backend={res.get('backend', 'local')} | model={res.get('model')} | "
            f"added={res['added']}, updated={res['updated']}, deleted={res['deleted']}, "
            f"new_chunks={res['new_chunks_embedded']} ({res['elapsed_sec']}s)"
        )
        print(f"  [TOTAL] {res['total_docs']} docs / {res['total_chunks']} chunks indexed.")

    print(
        f"\n[RECEIPT] New PDFs: {len(new_pdfs)} ({sum(p['pages'] for p in new_pdfs)} pages) | "
        f"New YouTube: {len(new_yts)} ({round(sum(y['duration_min'] for y in new_yts), 1)} min)"
    )


if __name__ == "__main__":
    main()
