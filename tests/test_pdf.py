import pytest


def _pdf():
    pytest.importorskip("reportlab")
    pytest.importorskip("matplotlib")
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    from flightlog import pdf

    return pdf, PdfReader


def test_build_pdf_minimal_log(tmp_path):
    from conftest import make_log

    from flightlog.core.pipeline import analyse_parsed

    pdf, PdfReader = _pdf()
    a = analyse_parsed(make_log(span_s=0.0))
    a["notes"] = "Investigator note: synthetic fixture."
    out = tmp_path / "report.pdf"
    pdf.build_pdf(a, str(out))
    raw = out.read_bytes()
    assert raw[:5] == b"%PDF-"
    r = PdfReader(str(out))
    text = "\n".join((p.extract_text() or "") for p in r.pages)
    assert "VERDICT" in text
    assert "Scorecard & fixes" in text
    assert "Analyst notes" in text
    assert "Data quality & coverage" in text
    assert "Appendix & method" in text
    assert "page 1 of" in text


def test_charts_render_and_timeline():
    pdf, _ = _pdf()
    from flightlog.pdf import charts

    img = charts.chart(
        [{"line": {"t": [0, 1, 2], "v": [1, 2, 3]}, "name": "a"}],
        markers=[{"t": 1, "kind": "takeoff"}],
        thresholds=[{"y": 2, "label": "limit"}],
    )
    assert img is not None
    assert charts.chart([{"line": {"t": [], "v": []}}]) is None
    tl = charts.timeline(
        {
            "segments": {
                "armed_windows": [{"start_s": 0, "end_s": 10}],
                "airborne": [{"start_s": 1, "end_s": 5, "outcome": "fell"}],
            }
        }
    )
    assert tl is not None
    assert charts.timeline({}) is None
    assert pdf is not None


@pytest.mark.slow
def test_build_pdf_real_log(tmp_path, parsed_logs):
    from flightlog.core.pipeline import analyse_parsed

    pdf, PdfReader = _pdf()
    a = analyse_parsed(parsed_logs("00000003.BIN"))
    out = tmp_path / "00000003_report.pdf"
    pdf.build_pdf(a, str(out))
    r = PdfReader(str(out))
    assert len(r.pages) >= 10
    text = "\n".join((p.extract_text() or "") for p in r.pages)
    assert "VERDICT" in text and "FAIL" in text
    assert "Group scores" in text and "Recommended fixes" in text
    assert "GPS / navigation" in text and "Power & safety net" in text
    assert "Top record types" in text
    assert "All checks (" in text
    assert "Aircraft fell" in text or "GPS receiver" in text or "battery safety" in text


def test_pdf_embeds_bundled_ofl_fonts(tmp_path):
    from conftest import make_log

    from flightlog.core.pipeline import analyse_parsed

    pdf, PdfReader = _pdf()
    a = analyse_parsed(make_log(span_s=0.0))
    out = tmp_path / "fonts.pdf"
    pdf.build_pdf(a, str(out))
    r = PdfReader(str(out))
    seen = {}
    for page in r.pages[:2]:
        res = page.get("/Resources") or {}
        for f in (res.get("/Font") or {}).values():
            fo = f.get_object()
            base = str(fo.get("/BaseFont") or "").split("+")[-1]
            fd = fo.get("/FontDescriptor")
            seen[base] = bool(fd and fd.get_object().get("/FontFile2"))
    assert seen.get("FiraSans-Regular") is True
    assert seen.get("FiraSans-Bold") is True
    assert seen.get("IBMPlexMono-Regular") is True
