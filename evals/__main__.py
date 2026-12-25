"""Run only the disposable local test application (model disabled unless --live)."""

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
    parser.add_argument("--live", action="store_true", help="Enable live Gemini calls locally")
    parser.add_argument(
        "--free-tier", action="store_true", help="Mark billed provider cost as $0 (free tier)"
    )
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds to wait between cases")
    args = parser.parse_args()
    if not 0.0 <= args.delay <= 30.0:
        parser.error("--delay must be between 0 and 30 seconds")
    if not os.getenv("CATALOGUE_DIR") or not os.getenv("TWIGGY_REVIEW"):
        parser.error("Set CATALOGUE_DIR and TWIGGY_REVIEW to the original local inputs")
    load(Path(os.environ["CATALOGUE_DIR"]), Path(os.environ["TWIGGY_REVIEW"]))
    env = dict(
        os.environ,
        TWIGGY_SUITE=args.suite,
        TWIGGY_LIMIT=str(args.limit),
        TWIGGY_REPEATS=str(args.repeats),
        TWIGGY_EVAL_DELAY=str(args.delay),
        GENIE_LIVE="false",
    )
    if args.live:
        model = os.getenv("GENIE_GOOGLE_MODEL", "").strip()
        key = os.getenv("GENIE_GOOGLE_KEY", "").strip()
        if not model or not key:
            parser.error("Set GENIE_GOOGLE_MODEL and GENIE_GOOGLE_KEY before using --live")
        env.update(
            TWIGGY_EVAL_LIVE="1",
            TWIGGY_EVAL_FREE_TIER="1" if args.free_tier else "0",
            TWIGGY_EVAL_MODEL=model,
            TWIGGY_EVAL_KEY=key,
        )
    else:
        env.pop("TWIGGY_EVAL_LIVE", None)
        env.pop("TWIGGY_EVAL_FREE_TIER", None)
        env.pop("TWIGGY_EVAL_MODEL", None)
        env.pop("TWIGGY_EVAL_KEY", None)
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
