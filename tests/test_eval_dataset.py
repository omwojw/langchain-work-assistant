import json
from pathlib import Path

from eval.retrieval_eval import load_dataset

ROOT = Path(__file__).resolve().parent.parent


def test_every_evidence_exists_in_its_source_document():
    rows = load_dataset()  # 내부에서 evidence 가 문서에 있는지 assert
    assert len(rows) >= 40


def test_ids_unique_and_fields_present():
    rows = [json.loads(l) for l in (ROOT / "eval" / "dataset.jsonl").read_text().splitlines() if l]
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert {"question", "source", "evidence", "answer", "type"} <= r.keys()
