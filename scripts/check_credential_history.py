"""Offline Google API key-shape guard for reachable Git history. Never print matches."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys

GOOGLE_KEY = re.compile(rb"AIza[0-9A-Za-z_-]{35}")


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def scan(root: Path) -> tuple[int, int]:
    if git(root, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("shallow repository: history audit incomplete")
    objects = git(root, "rev-list", "--objects", "--all", "HEAD", "--no-object-names").splitlines()
    unique = sorted(set(objects))
    metadata = git(root, "cat-file", "--batch-check=%(objectname) %(objecttype)", data=b"\n".join(unique) + b"\n")
    scanned = flagged = 0
    for row in metadata.splitlines():
        parts = row.split()
        if len(parts) != 2 or parts[1] == b"missing":
            raise ValueError("Git object missing: history audit incomplete")
        if parts[1] != b"blob":
            continue
        content = git(root, "cat-file", "blob", parts[0].decode("ascii"))
        scanned += 1
        flagged += bool(GOOGLE_KEY.search(content))
    return scanned, flagged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        scanned, flagged = scan(args.repo)
    except (OSError, ValueError, subprocess.CalledProcessError):
        print("History scan incomplete; inspect Git availability and clone completeness.", file=sys.stderr)
        return 2
    print(f"Unique blobs scanned: {scanned}; flagged blobs: {flagged}")
    return 1 if flagged else 0


if __name__ == "__main__":
    raise SystemExit(main())
