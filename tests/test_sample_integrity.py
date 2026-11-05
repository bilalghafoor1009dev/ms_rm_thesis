"""The fixed research sample is reproducible and intact. These tests never write to data/."""
import copy
import json

import pytest

from conftest import ROOT, make_question
from cor.audit import check_sample, sha256_file
from cor.data import draw_samples

TYPES = ["a", "b", "c"]
EXPECTED_SAMPLE_SHA256 = "ea4203d2be9854ba6940ec0a9bc2ccffe6db7fe73993a4d264e6a6fa41038d78"


@pytest.fixture(scope="module")
def synth():
    data = [make_question(qid=f"{t}{k}", qtype=t, n_sessions=2) for t in TYPES for k in range(8)]
    return data, draw_samples(data, per_type=3, pilot_size=4, seed=7)


def test_draw_samples_is_deterministic_and_balanced(synth):
    data, s = synth
    assert s == draw_samples(data, 3, 4, 7)
    assert s != draw_samples(data, 3, 4, 8)
    assert len(s["main"]) == 9 and len(s["pilot"]) == 4 and not set(s["main"]) & set(s["pilot"])


def test_check_sample_passes_on_untouched_sample(synth):
    data, s = synth
    assert all(ok for _, ok, _ in check_sample(data, s, 3, 4, 7))


@pytest.mark.parametrize("tamper", ["swap", "overlap", "reorder", "seed"])
def test_check_sample_detects_tampering(synth, tamper):
    data, s = synth
    t = copy.deepcopy(s)
    if tamper == "swap":
        t["main"][0] = next(q["question_id"] for q in data if q["question_id"] not in s["main"] + s["pilot"])
    elif tamper == "overlap":
        t["pilot"][0] = t["main"][0]
    elif tamper == "reorder":
        t["main"] = list(reversed(t["main"]))
    else:
        t["seed"] = 8
    assert not all(ok for _, ok, _ in check_sample(data, t, 3, 4, 7))


def test_committed_sample_file_is_unchanged():
    assert sha256_file(ROOT / "data" / "sample_ids.json") == EXPECTED_SAMPLE_SHA256, (
        "data/sample_ids.json differs from the fixed research sample - changes need explicit approval")


@pytest.mark.data
def test_committed_sample_reproduces_from_seed(cfg, dataset):
    samples = json.loads((ROOT / cfg["sample_file"]).read_text())
    res = check_sample(dataset, samples, cfg["sample"]["per_type"], cfg["sample"]["pilot_size"], cfg["seed"])
    failed = [(c, d) for c, ok, d in res if not ok]
    assert not failed, failed
