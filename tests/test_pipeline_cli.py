import json

import pytest

from flightlog import cli
from flightlog.core.narrative import what_happened


def test_what_happened_text():
    a = {
        "flights": [
            {"n": 1, "duration_s": 56.0, "peak_agl_m": 620.0, "outcome": "fell", "kind": "flight"}
        ],
        "metrics": {
            "fall": {"height_m": 598, "duration_s": 56, "mean_vs": 12.2},
            "battery": {"volt_start": 58.9, "volt_min": 21.4},
        },
    }
    t = what_happened(a)
    assert "Flight 1" in t and "598" in t and "58.9" in t


@pytest.mark.slow
def test_cli_analyse_end_to_end(corpus_dir, tmp_path):
    out = tmp_path / "a.json"
    rc = cli.main(["analyse", str(corpus_dir / "00000003.BIN"), "-o", str(out)])
    assert rc == 0
    a = json.loads(out.read_text())
    assert a["schema"] == 1 and len(a["id"]) == 16
    assert a["identity"]["profile"] == "copter"
    assert a["flights"] and a["events"]
    assert len(a["checks"]) > 20 and a["scorecard"] and a["fixes"]
    assert a["headline"]["verdict"] == "FAIL"
    assert a["narrative"]["what_happened"]
    assert "NaN" not in out.read_text()
    assert cli.main(["analyse", str(tmp_path / "missing.bin")]) == 1


@pytest.mark.slow
def test_cli_report_writes_pdf(corpus_dir, tmp_path):
    pytest.importorskip("reportlab")
    pytest.importorskip("matplotlib")
    out = tmp_path / "r.pdf"
    rc = cli.main(["report", str(corpus_dir / "00000003.BIN"), "-o", str(out)])
    assert rc == 0
    assert out.read_bytes()[:5] == b"%PDF-"
    assert cli.main(["report", str(tmp_path / "missing.bin"), "-o", str(out)]) == 1
