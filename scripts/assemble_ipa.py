#!/usr/bin/env python3
"""Inject a local Ren'Py game/ directory into an unsigned base iOS .ipa."""

from __future__ import annotations

import argparse
import os
import plistlib
import time
import zipfile
from pathlib import Path

STORED_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".webm",
    ".mp4",
    ".mp3",
    ".ogg",
    ".opus",
    ".rpyc",
    ".rpymc",
    ".zip",
}


def find_app_prefix(names: list[str]) -> str:
    for name in names:
        parts = name.split("/")
        if len(parts) >= 2 and parts[0] == "Payload" and parts[1].endswith(".app"):
            return f"Payload/{parts[1]}/"
    raise RuntimeError("Could not find Payload/<App>.app/ inside base IPA.")


def update_info_plist(raw_plist: bytes, display_name: str | None, bundle_id: str | None) -> bytes:
    fmt = plistlib.FMT_BINARY if raw_plist.startswith(b"bplist") else plistlib.FMT_XML
    data = plistlib.loads(raw_plist)
    if display_name:
        data["CFBundleDisplayName"] = display_name
        data["CFBundleName"] = display_name
    if bundle_id:
        data["CFBundleIdentifier"] = bundle_id
    return plistlib.dumps(data, fmt=fmt)


def assemble_ipa(
    base_ipa: Path,
    game_dir: Path,
    out_ipa: Path,
    display_name: str | None,
    bundle_id: str | None,
) -> None:
    t0 = time.time()
    if not base_ipa.is_file():
        raise FileNotFoundError(f"Base IPA not found: {base_ipa}")
    if not game_dir.is_dir():
        raise FileNotFoundError(f"Game directory not found: {game_dir}")

    out_ipa.parent.mkdir(parents=True, exist_ok=True)
    tmp_ipa = out_ipa.with_suffix(".ipa.tmp")

    with zipfile.ZipFile(base_ipa, "r") as src:
        names = src.namelist()
        app_prefix = find_app_prefix(names)
        base_prefix = f"{app_prefix}base/"
        game_prefix = f"{base_prefix}game/"
        info_plist_name = f"{app_prefix}Info.plist"

        if f"{base_prefix}main.py" not in names:
            raise RuntimeError(f"Expected {base_prefix}main.py inside base IPA.")
        if not any(n.startswith(f"{base_prefix}renpy/") for n in names):
            raise RuntimeError(f"Expected {base_prefix}renpy/ inside base IPA.")

        with zipfile.ZipFile(tmp_ipa, "w") as dst:
            # 1. Copy base IPA entries, preserving permissions/symlinks, excluding stub game/
            for info in src.infolist():
                if info.filename.startswith(game_prefix):
                    continue
                payload = src.read(info.filename)
                if info.filename == info_plist_name and (display_name or bundle_id):
                    payload = update_info_plist(payload, display_name, bundle_id)

                new_info = zipfile.ZipInfo(filename=info.filename, date_time=info.date_time)
                new_info.compress_type = info.compress_type
                new_info.create_system = info.create_system
                new_info.external_attr = info.external_attr
                new_info.internal_attr = info.internal_attr
                new_info.flag_bits = info.flag_bits
                dst.writestr(new_info, payload)

            # 2. Inject local game/ directory
            added_files = 0
            for root, _dirs, files in os.walk(game_dir):
                root_path = Path(root)
                for fn in files:
                    file_path = root_path / fn
                    rel_posix = file_path.relative_to(game_dir).as_posix()
                    arcname = f"{game_prefix}{rel_posix}"
                    ext = file_path.suffix.lower()
                    compress_type = zipfile.ZIP_STORED if ext in STORED_EXTS else zipfile.ZIP_DEFLATED

                    st = file_path.stat()
                    zi = zipfile.ZipInfo(
                        filename=arcname,
                        date_time=time.localtime(st.st_mtime)[:6],
                    )
                    zi.compress_type = compress_type
                    zi.create_system = 3  # Unix
                    zi.external_attr = (0o100644) << 16
                    dst.writestr(zi, file_path.read_bytes())
                    added_files += 1
                    if added_files % 4000 == 0:
                        print(f"  Packed {added_files} game files...")

    if out_ipa.exists():
        out_ipa.unlink()
    tmp_ipa.rename(out_ipa)

    # 3. Verify output IPA
    with zipfile.ZipFile(out_ipa, "r") as check:
        check_names = set(check.namelist())
        for required in (info_plist_name, f"{base_prefix}main.py", f"{game_prefix}script.rpyc"):
            if required not in check_names:
                raise RuntimeError(f"Verification failed: missing {required} in {out_ipa}")

    size_mb = out_ipa.stat().st_size / (1024 * 1024)
    print(
        f"Assembled {out_ipa} ({size_mb:.1f} MB, {added_files} game files) in {time.time() - t0:.1f}s."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Assemble a final Ren'Py iOS IPA from a base IPA and game/ dir.")
    parser.add_argument("--base-ipa", required=True, type=Path, help="Path to unsigned base .ipa")
    parser.add_argument("--game-dir", required=True, type=Path, help="Path to local game/ directory")
    parser.add_argument("--out-ipa", required=True, type=Path, help="Output .ipa path")
    parser.add_argument("--display-name", default=None, help="Optional CFBundleDisplayName / CFBundleName")
    parser.add_argument("--bundle-id", default=None, help="Optional CFBundleIdentifier")
    args = parser.parse_args()

    assemble_ipa(args.base_ipa, args.game_dir, args.out_ipa, args.display_name, args.bundle_id)


if __name__ == "__main__":
    main()
