#!/usr/bin/env python3
"""Extract assets/x-game/ from a Ren'Py Android APK and optimize WebP-backed .jpg files for iPhone."""

from __future__ import annotations

import argparse
import concurrent.futures
import io
import os
import time
import zipfile
from pathlib import Path

from PIL import Image

APK_PREFIX = "assets/x-game/"

_WORKER_ZIP: zipfile.ZipFile | None = None
_WORKER_QUALITY: int = 78


def _init_worker(apk_path: str, quality: int) -> None:
    global _WORKER_ZIP, _WORKER_QUALITY
    _WORKER_ZIP = zipfile.ZipFile(apk_path, "r")
    _WORKER_QUALITY = quality


def strip_x_prefix(rel_path: str) -> str:
    parts = [p[2:] if p.startswith("x-") else p for p in rel_path.split("/")]
    return "/".join(parts)


def _optimize_jpg_task(task: tuple[str, str]) -> tuple[int, int, str | None]:
    entry_name, out_path_str = task
    assert _WORKER_ZIP is not None
    raw = _WORKER_ZIP.read(entry_name)
    orig_len = len(raw)

    out_path = Path(out_path_str)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    final_bytes = raw
    warning: str | None = None
    try:
        with Image.open(io.BytesIO(raw)) as im:
            buf = io.BytesIO()
            im.save(buf, format="WEBP", quality=_WORKER_QUALITY, method=4)
            reencoded = buf.getvalue()
            if len(reencoded) < orig_len:
                final_bytes = reencoded
    except Exception as exc:
        warning = f"Fallback to original for {entry_name}: {exc}"

    out_path.write_bytes(final_bytes)
    return orig_len, len(final_bytes), warning


def extract_and_optimize(apk_path: Path, out_dir: Path, quality: int, workers: int) -> None:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)

    jpg_tasks: list[tuple[str, str]] = []
    other_count = 0
    other_bytes = 0
    skipped_cache = 0

    with zipfile.ZipFile(apk_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith(APK_PREFIX):
                continue

            rel_raw = info.filename[len(APK_PREFIX):]
            if not rel_raw:
                continue

            rel_clean = strip_x_prefix(rel_raw)
            if rel_clean.startswith("cache/"):
                skipped_cache += 1
                continue

            dest = out_dir / Path(rel_clean)
            if rel_clean.lower().endswith(".jpg"):
                jpg_tasks.append((info.filename, str(dest)))
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = zf.read(info.filename)
                dest.write_bytes(data)
                other_count += 1
                other_bytes += len(data)

    print(
        f"Extracted {other_count} non-jpg files ({other_bytes / (1024 * 1024):.1f} MB), "
        f"skipped {skipped_cache} cache files."
    )
    print(f"Optimizing {len(jpg_tasks)} .jpg (WebP) files with quality={quality}, workers={workers}...")

    jpg_orig_total = 0
    jpg_new_total = 0
    warnings: list[str] = []

    with concurrent.futures.ProcessPoolExecutor(
        max_workers=workers,
        initializer=_init_worker,
        initargs=(str(apk_path), quality),
    ) as pool:
        for idx, (orig_len, new_len, warn) in enumerate(
            pool.map(_optimize_jpg_task, jpg_tasks, chunksize=64), start=1
        ):
            jpg_orig_total += orig_len
            jpg_new_total += new_len
            if warn:
                warnings.append(warn)
            if idx % 2000 == 0 or idx == len(jpg_tasks):
                print(
                    f"  [{idx}/{len(jpg_tasks)}] "
                    f"{jpg_orig_total / (1024 * 1024):.1f} MB -> {jpg_new_total / (1024 * 1024):.1f} MB"
                )

    for w in warnings[:20]:
        print("WARNING:", w)
    if len(warnings) > 20:
        print(f"... and {len(warnings) - 20} more warnings")

    total_final_mb = (other_bytes + jpg_new_total) / (1024 * 1024)
    elapsed = time.time() - t0
    print(
        f"Done in {elapsed:.1f}s. "
        f".jpg: {jpg_orig_total / (1024 * 1024):.1f} MB -> {jpg_new_total / (1024 * 1024):.1f} MB. "
        f"Total game/ size: {total_final_mb:.1f} MB."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and optimize Ren'Py APK game/ assets for iOS.")
    parser.add_argument("--apk", required=True, type=Path, help="Path to source .apk")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output game/ directory")
    parser.add_argument("--quality", type=int, default=78, help="WebP quality (default: 78)")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 4, help="Parallel worker count")
    args = parser.parse_args()

    extract_and_optimize(args.apk, args.out_dir, args.quality, args.workers)


if __name__ == "__main__":
    main()
