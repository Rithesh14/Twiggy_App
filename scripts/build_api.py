"""Build a reproducible, source-only backend bundle with its locked runtime inputs."""

from hashlib import sha256
from importlib import import_module
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".python-version",
    "pyproject.toml",
    "uv.lock",
    "alembic.ini",
    "docs/mcp-tools.json",
    "migrations/script.py.mako",
)


def build(target: Path) -> None:
    # Mirror the layout used by Alembic and the MCP contract loader. Never
    # package the whole workspace, which also contains private catalogue data.
    files = {ROOT / name for name in FILES}
    for folder in ("apps/api", "migrations"):
        files.update((ROOT / folder).rglob("*.py"))
    sources: dict[str, str] = import_module("migrations.versions.0001_phase4").SOURCES
    sql = {ROOT / "packages/db/drizzle" / f"{name}.sql": digest for name, digest in sources.items()}
    files.update(sql)

    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        with ZipFile(staging, "w") as archive:
            for source in sorted(files):
                name = source.relative_to(ROOT).as_posix()
                if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
                    raise ValueError(f"Unexpected package source: {name}")
                data = source.read_bytes()
                if source in sql and sha256(data).hexdigest() != sql[source]:
                    raise ValueError(f"Source migration changed: {name}")
                entry = ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    build(ROOT / "dist/twiggy-api.zip")
    print("Built dist/twiggy-api.zip")
