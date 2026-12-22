"""The merge rules every İzlek client shares."""

import json
from pathlib import Path

import pytest

from izlek.sync.merge import DEFAULTS, Merged, merge

CASES = json.loads(
    (Path(__file__).parents[1] / "sync-spec/merge.json").read_text(encoding="utf-8")
)


def _filled(kind, value):
    if value is None or kind not in DEFAULTS:
        return value
    return {**DEFAULTS[kind], **value}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_shared_merge_examples(case):
    kind = case["kind"]
    merged = merge(kind, *(_filled(kind, case[k]) for k in ("base", "mine", "theirs")))

    assert merged == Merged(_filled(kind, case["value"]), tuple(case["conflicts"]))


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        merge("mystery", None, {}, {})
