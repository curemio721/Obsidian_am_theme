#!/usr/bin/env python3
"""
Safely compress Obsidian Vault images to WebP (max 2048px), move originals to
an external backup folder, update all Markdown references, and verify 0 new broken links.
"""
import os
import re
import json
import time
import shutil
import urllib.parse
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict

VAULT = Path("/Users/shen/Library/Mobile Documents/iCloud~md~obsidian/Documents/markdown")
BACKUP_ROOT = Path("/Users/shen/Movies/obsidian_img_backup")
TARGET_EXTS = {".png", ".jpg", ".jpeg", ".heic", ".bmp", ".tif", ".tiff"}
WORKERS = 6


def fmt_size(b: int) -> str:
    if b >= 1024**3:
        return f"{b / (1024**3):.2f} GB"
    return f"{b / (1024**2):.1f} MB"


def collect_photo_referenced_names() -> set:
    """Collect image basenames referenced in 摄影/ folder for higher quality (q=85)."""
    names = set()
    photo_dir = VAULT / "摄影"
    if not photo_dir.exists():
        return names
    for md in photo_dir.rglob("*.md"):
        txt = md.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r'!\[\[([^\]|#]+)', txt):
            names.add(Path(m.strip()).name)
        for m in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', txt):
            raw = urllib.parse.unquote(m.strip().split(" ")[0])
            names.add(Path(raw).name)
    return names


def build_conversion_plan(photo_names: set):
    """Build list of (src_path, dst_path, quality) avoiding any filename collisions."""
    all_imgs = []
    existing_paths = set()
    by_dir_stem = defaultdict(list)

    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            fp = Path(root) / f
            existing_paths.add(fp)
            if fp.suffix.lower() in TARGET_EXTS:
                all_imgs.append(fp)
                by_dir_stem[(fp.parent, fp.stem)].append(fp)

    plan = []
    reserved = set(existing_paths)

    for fp in sorted(all_imgs):
        siblings = by_dir_stem[(fp.parent, fp.stem)]
        candidate = fp.with_suffix(".webp")
        if candidate in reserved or len(siblings) > 1:
            # Avoid overwriting existing .webp or colliding with same-stem sibling
            ext_tag = fp.suffix.lower().lstrip(".")
            candidate = fp.with_name(f"{fp.stem}_{ext_tag}.webp")
            idx = 1
            while candidate in reserved:
                candidate = fp.with_name(f"{fp.stem}_{ext_tag}_{idx}.webp")
                idx += 1
        reserved.add(candidate)
        q = 85 if (fp.name in photo_names or "摄影" in str(fp)) else 82
        plan.append((fp, candidate, q))

    return plan


def convert_one(item):
    src, dst, quality = item
    orig_size = src.stat().st_size
    tmp_out = dst.with_name(dst.name + ".tmp.webp")

    try:
        res = subprocess.run(
            [
                "magick", str(src),
                "-auto-orient",
                "-resize", "2048x2048>",
                "-quality", str(quality),
                str(tmp_out),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=60,
        )
        if res.returncode != 0 or not tmp_out.exists():
            if tmp_out.exists():
                tmp_out.unlink()
            return ("error", src, dst, orig_size, orig_size, res.stderr.strip()[:200])

        new_size = tmp_out.stat().st_size
        # Only replace if at least 5% smaller (and > 0 bytes)
        if new_size == 0 or new_size >= orig_size * 0.95:
            tmp_out.unlink()
            return ("skipped_larger", src, dst, orig_size, orig_size, "")

        # Commit: move tmp -> dst, move src -> backup
        rel = src.relative_to(VAULT)
        backup_dst = BACKUP_ROOT / rel
        backup_dst.parent.mkdir(parents=True, exist_ok=True)
        tmp_out.rename(dst)
        shutil.move(str(src), str(backup_dst))
        return ("converted", src, dst, orig_size, new_size, "")
    except Exception as e:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except Exception:
                pass
        return ("error", src, dst, orig_size, orig_size, str(e))


def update_markdown_links(converted_records):
    """
    Update references across all .md files in VAULT.
    Handles:
      - ![[old.png]] / ![[path/old.png|300]] / [[old.png]]
      - ![](path/old.png) / ![](path/old%20name.png)
      - frontmatter cover: "path/old.png"
    """
    # Build lookup maps:
    # 1. rel_path (posix) -> new_rel_path (posix)
    # 2. basename -> new_basename (only if unambiguous; if ambiguous, rel_path handles it)
    rel_map = {}
    base_map_candidates = defaultdict(set)
    for rec in converted_records:
        old_rel = rec["old_rel"]
        new_rel = rec["new_rel"]
        rel_map[old_rel] = new_rel
        base_map_candidates[Path(old_rel).name].add(Path(new_rel).name)

    base_map = {k: next(iter(v)) for k, v in base_map_candidates.items() if len(v) == 1}

    def resolve_target(raw_target: str):
        t = raw_target.strip()
        if not t or t.startswith(("http://", "https://", "file://", "data:")):
            return None
        # Exact relative path match
        if t in rel_map:
            return rel_map[t]
        # URL-decoded relative path match
        unq = urllib.parse.unquote(t)
        if unq in rel_map:
            # Preserve URL encoding if original had %20 etc.
            new_r = rel_map[unq]
            return urllib.parse.quote(new_r, safe="/:@!$&'()*+,;=-._~") if "%" in t else new_r
        # Basename match (for Obsidian shortest-path wikilinks like ![[foo.png]])
        name = Path(unq).name
        if name in base_map:
            new_name = base_map[name]
            if "/" in unq:
                prefix = unq.rsplit("/", 1)[0] + "/"
                new_full = prefix + new_name
                return urllib.parse.quote(new_full, safe="/:@!$&'()*+,;=-._~") if "%" in t else new_full
            return urllib.parse.quote(new_name, safe="/:@!$&'()*+,;=-._~") if "%" in t else new_name
        return None

    # Regexes
    wiki_re = re.compile(r'(!?\[\[)([^\]|#]+)((?:[#|][^\]]*)?\]\])')
    md_img_re = re.compile(r'(!\[[^\]]*\]\()([^)\s]+)([^)]*\))')
    cover_re = re.compile(r'^(cover:\s*["\']?)([^"\'\n]+)(["\']?\s*)$', re.MULTILINE)

    md_updated = 0
    links_updated = 0

    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if not f.endswith(".md"):
                continue
            fp = Path(root) / f
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            orig = txt
            local_changes = 0

            def repl_wiki(m):
                nonlocal local_changes
                new_t = resolve_target(m.group(2))
                if new_t and new_t != m.group(2):
                    local_changes += 1
                    return f"{m.group(1)}{new_t}{m.group(3)}"
                return m.group(0)

            def repl_md(m):
                nonlocal local_changes
                new_t = resolve_target(m.group(2))
                if new_t and new_t != m.group(2):
                    local_changes += 1
                    return f"{m.group(1)}{new_t}{m.group(3)}"
                return m.group(0)

            def repl_cover(m):
                nonlocal local_changes
                val = m.group(2)
                # Handle cover: "[[foo.png]]" separately via wiki_re; here handle plain path
                if val.startswith("[["):
                    return m.group(0)
                new_t = resolve_target(val)
                if new_t and new_t != val:
                    local_changes += 1
                    return f"{m.group(1)}{new_t}{m.group(3)}"
                return m.group(0)

            txt = wiki_re.sub(repl_wiki, txt)
            txt = md_img_re.sub(repl_md, txt)
            txt = cover_re.sub(repl_cover, txt)

            if txt != orig:
                fp.write_text(txt, encoding="utf-8")
                md_updated += 1
                links_updated += local_changes

    return md_updated, links_updated


def audit_broken_image_links(converted_records):
    """Check if any .md still references an old converted image filename/path."""
    old_names = {Path(r["old_rel"]).name for r in converted_records}
    old_rels = {r["old_rel"] for r in converted_records}

    # Also build current existing image map
    existing_rels = set()
    existing_names = set()
    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            fp = Path(root) / f
            rel = fp.relative_to(VAULT).as_posix()
            existing_rels.add(rel)
            existing_names.add(f)

    stale_refs = []
    wiki_re = re.compile(r'!\[\[([^\]|#]+)')
    md_img_re = re.compile(r'!\[[^\]]*\]\(([^)\s]+)')

    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if not f.endswith(".md"):
                continue
            fp = Path(root) / f
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            for ref in wiki_re.findall(txt) + md_img_re.findall(txt):
                r = urllib.parse.unquote(ref.strip())
                if r.startswith(("http://", "https://", "file://", "data:")):
                    continue
                if r in old_rels or (Path(r).name in old_names and Path(r).name not in existing_names):
                    stale_refs.append((fp.relative_to(VAULT).as_posix(), r))

    return stale_refs


def main():
    t0 = time.time()
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)

    photo_names = collect_photo_referenced_names()
    plan = build_conversion_plan(photo_names)
    print(f"Planned images: {len(plan)} (photo q=85 refs: {len(photo_names)})", flush=True)

    converted = []
    skipped = 0
    errors = []
    total_before = 0
    total_after = 0

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(convert_one, item) for item in plan]
        done_cnt = 0
        for fut in as_completed(futs):
            status, src, dst, osz, nsz, err = fut.result()
            done_cnt += 1
            total_before += osz
            total_after += nsz
            if status == "converted":
                converted.append({
                    "old_rel": src.relative_to(VAULT).as_posix(),
                    "new_rel": dst.relative_to(VAULT).as_posix(),
                    "old_size": osz,
                    "new_size": nsz,
                })
            elif status == "skipped_larger":
                skipped += 1
            else:
                errors.append((str(src), err))
            if done_cnt % 500 == 0 or done_cnt == len(plan):
                elapsed = time.time() - t0
                print(
                    f"  Progress: {done_cnt}/{len(plan)} | converted: {len(converted)} | "
                    f"skipped: {skipped} | errors: {len(errors)} | "
                    f"{fmt_size(total_before)} -> {fmt_size(total_after)} ({elapsed:.1f}s)",
                    flush=True,
                )

    # Save manifest for rollback
    manifest_path = BACKUP_ROOT / "migration_manifest.json"
    manifest_path.write_text(json.dumps(converted, ensure_ascii=False, indent=2), encoding="utf-8")

    t1 = time.time()
    md_updated, links_updated = update_markdown_links(converted)
    stale_refs = audit_broken_image_links(converted)
    t2 = time.time()

    saved = total_before - total_after
    print("\n=== SUMMARY ===", flush=True)
    print(f"Total scanned: {len(plan)}", flush=True)
    print(f"Converted to WebP: {len(converted)}", flush=True)
    print(f"Skipped (already optimal): {skipped}", flush=True)
    print(f"Errors: {len(errors)}", flush=True)
    print(f"Size before: {fmt_size(total_before)}", flush=True)
    print(f"Size after:  {fmt_size(total_after)}", flush=True)
    print(f"Space saved: {fmt_size(saved)} ({saved / total_before * 100 if total_before else 0:.1f}%)", flush=True)
    print(f"Markdown files updated: {md_updated} ({links_updated} links)", flush=True)
    print(f"Stale/broken refs introduced: {len(stale_refs)}", flush=True)
    print(f"Elapsed: convert {t1 - t0:.1f}s, links+audit {t2 - t1:.1f}s, total {t2 - t0:.1f}s", flush=True)
    if errors:
        print("Sample errors:", errors[:5], flush=True)
    if stale_refs:
        print("Sample stale refs:", stale_refs[:10], flush=True)


if __name__ == "__main__":
    main()
