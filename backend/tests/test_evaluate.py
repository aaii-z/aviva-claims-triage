import json

from scripts.evaluate import EVAL_DIR, Prediction, macro_f1, score

CASES = [
    {"cause_code": "REAR_END", "liability": "NON_FAULT", "also_ok": []},
    {
        "cause_code": "PARKED_STATIONARY",
        "liability": "NON_FAULT",
        "also_ok": ["MALICIOUS_HIT_AND_RUN"],
    },
    {"cause_code": "REVERSING", "liability": "FAULT", "also_ok": ["SPLIT"]},
    {"cause_code": "REAR_END", "liability": "FAULT", "also_ok": []},
]


def test_macro_f1_counts_every_class_equally():
    assert macro_f1(["A", "A", "B"], ["A", "A", "B"]) == 1.0
    # B is never found: A gets F1 0.8, B gets 0, so the mean is 0.4
    assert macro_f1(["A", "A", "B"], ["A", "A", "A"]) == 0.4
    assert macro_f1(["A"], [None]) == 0.0


def test_score_strict_acceptable_and_uncertain_flag():
    preds = [
        Prediction("REAR_END", "NON_FAULT", False),  # right
        Prediction("MALICIOUS_HIT_AND_RUN", "NON_FAULT", False),  # acceptable, not strict
        Prediction("REVERSING", "SPLIT", True),  # acceptable liability, flagged anyway
        Prediction("JUNCTION_TURNING", "FAULT", True),  # wrong cause, flagged
    ]
    r = score(CASES, preds)
    assert r["cause_strict"] == 0.5
    assert r["cause_ok"] == 0.75
    assert r["liability_strict"] == 0.75
    assert r["liability_ok"] == 1.0
    assert r["both_ok"] == 0.75
    assert r["mistakes"] == {"REAR_END → JUNCTION_TURNING": 1}
    assert (r["uncertain"], r["wrong"], r["wrong_flagged"]) == (2, 1, 1)
    assert r["ok_when_not_flagged"] == 1.0


def test_rules_have_no_uncertain_columns():
    r = score(CASES[:1], [Prediction(None, None, None)])
    assert r["both_ok"] == 0 and "uncertain" not in r


def test_label_files_use_known_codes():
    from app.domain.models import CauseCode, Liability

    known = {*CauseCode, *Liability}
    for name in ["sample.json", "heldout.json"]:
        for case in json.loads((EVAL_DIR / name).read_text()):
            assert {case["cause_code"], case["liability"], *case["also_ok"]} <= known, case["id"]
