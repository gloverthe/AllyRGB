#!/usr/bin/env python3
"""Package AllyRGB into a Decky Loader installable ZIP archive."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES_TO_SHIP = [
    "plugin.json",
    "package.json",
    "main.py",
    "ally_rgb.py",
    "README.md",
    "dist/index.js",
]


def main() -> None:
    manifest = json.load(open(os.path.join(ROOT, "plugin.json"), encoding="utf-8"))
    pkg = json.load(open(os.path.join(ROOT, "package.json"), encoding="utf-8"))

    version = manifest["version"]
    assert version == pkg["version"], f"Version mismatch: {version} vs {pkg['version']}"
    assert manifest.get("api_version", 0) >= 1, "plugin.json must declare api_version >= 1"
    assert pkg.get("type") == "module", "package.json must set type='module' for Decky ESMODULE_V1"
    folder = pkg.get("decky", {}).get("folder", "AllyRGB")

    # Sanity-check frontend bundle
    bundle_path = os.path.join(ROOT, "dist", "index.js")
    bundle = open(bundle_path, encoding="utf-8").read()
    assert "export default" in bundle, "dist/index.js must have a default export"
    assert "SP_REACT" in bundle and "DFL" in bundle, "dist/index.js must use SP_REACT and DFL"
    assert f'"{manifest["name"]}"' in bundle, "dist/index.js must use exact plugin.json name"
    assert "staticClasses.Title" not in bundle, (
        "dist/index.js must not rely on unguarded staticClasses.Title (removed/fragile on Decky v4)"
    )
    for line in bundle.splitlines():
        stripped = line.lstrip()
        assert not stripped.startswith("import "), f"Unexpected import in dist/index.js: {line}"

    out_zip = os.path.join(ROOT, f"{folder}-{version}.zip")
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in sorted(FILES_TO_SHIP):
            src = os.path.join(ROOT, rel)
            assert os.path.isfile(src), f"Missing required file: {src}"
            arcname = f"{folder}/{rel}"
            info = zipfile.ZipInfo(arcname, date_time=(2026, 12, 21, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100644 << 16)
            with open(src, "rb") as f:
                zf.writestr(info, f.read())

    # Verify archive integrity
    with zipfile.ZipFile(out_zip, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt entry in zip: {bad}"
        names = zf.namelist()
        assert len(names) == len(FILES_TO_SHIP)

    sha = hashlib.sha256(open(out_zip, "rb").read()).hexdigest()
    sha_path = f"{out_zip}.sha256"
    with open(sha_path, "w", encoding="utf-8") as sf:
        sf.write(f"{sha}  {os.path.basename(out_zip)}\n")

    print(f"Built {out_zip} ({os.path.getsize(out_zip)} bytes)")
    print(f"SHA256: {sha} ({sha_path})")
    print("Contents:")
    for n in names:
        print(f"  - {n}")


if __name__ == "__main__":
    main()
