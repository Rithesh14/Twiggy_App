"""Combine verified backend sources with an allowlisted frontend in a portable ZIP."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from apps.api.web import web_files
from scripts.build_api import ROOT, build


def release(web: Path, output: Path) -> str:
    assets = web_files(web)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "release.zip"
        build(staged)
        with ZipFile(staged, "a") as archive:
            for name, data in sorted(assets.items()):
                entry = ZipInfo("apps/web/dist/" + name)
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        digest = sha256(staged.read_bytes()).hexdigest()
        staged.replace(output)
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=ROOT / "apps/web/dist")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/twiggy-release.zip")
    args = parser.parse_args()
    print("Release ZIP SHA-256", release(args.web, args.output))
