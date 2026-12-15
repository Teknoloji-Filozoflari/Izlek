"""Refresh the award snapshot from Wikidata (CC0).

The app does the same with Settings → Awards → Update awards. Run it from the
project root with a network connection to refresh the bundled file:

    python scripts/build_awards_snapshot.py
    python scripts/build_awards_snapshot.py --since 1990 --output /tmp/awards.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from izlek.services.awards import BUNDLED_PATH  # noqa: E402
from izlek.services.awards_wikidata import (  # noqa: E402,F401
    Sparql,
    build_snapshot,
    fetch_snapshot,
    guess_group,
    guess_media,
    run_sparql,
    short_name,
    write_snapshot,
)


def main(
    argv: list[str] | None = None,
    sparql: Sparql = run_sparql,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=BUNDLED_PATH)
    parser.add_argument("--base", type=Path, default=BUNDLED_PATH)
    parser.add_argument("--since", type=int, default=0, help="İlk yıl (ör. 1990)")
    args = parser.parse_args(argv)

    base = json.loads(args.base.read_text(encoding="utf-8"))
    snapshot, missing = fetch_snapshot(
        base,
        sparql,
        since=args.since,
        progress=lambda step, total: print(f"[{step}/{total}] …"),
        sleep=sleep,
    )
    for title in missing:
        print(f"! Wikidata'da bulunamadı: {title}", file=sys.stderr)
    counts: dict[str, int] = {}
    for record in snapshot["records"]:
        counts[record["award"]] = counts.get(record["award"], 0) + 1
    for award in snapshot["awards"]:
        print(f"  {award['id']}: {counts.get(award['id'], 0)} kayıt")
    write_snapshot(snapshot, args.output)
    print(f"Yazıldı: {args.output} ({len(snapshot['records'])} kayıt)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
