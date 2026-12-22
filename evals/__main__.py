"""Run only the disposable, model-disabled test application."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .cases import load


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["local"], default="local")
    parser.add_argument("--suite", choices=["supplied", "supplemental", "all"], default="supplied")
    parser.add_argument("--limit", type=int, choices=range(1, 41), default=40)
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    if not os.getenv("CATALOGUE_DIR") or not os.getenv("TWIGGY_REVIEW"):
        parser.error("Set CATALOGUE_DIR and TWIGGY_REVIEW to the original local inputs")
    load(Path(os.environ["CATALOGUE_DIR"]), Path(os.environ["TWIGGY_REVIEW"]))
    env = dict(
        os.environ,
        TWIGGY_SUITE=args.suite,
        TWIGGY_LIMIT=str(args.limit),
        TWIGGY_REPEATS=str(args.repeats),
        GENIE_LIVE="false",
    )
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--integration",
            "-q",
            "-s",
            "-W",
            "error",
            "--tb=short",
            "tests/python/phase6_local.py",
        ],
        env=env,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
