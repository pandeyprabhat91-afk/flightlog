import http.client
import json
import os
import threading
import time

from flightlog import history, server


def _analysis(aid="0123456789abcdef"):
    return {
        "id": aid,
        "file": {
            "name": "x.BIN",
            "size": 10,
            "analysed_at": "2026-12-18T00:00:00Z",
            "source_path": "x",
        },
        "headline": {"verdict": "CAUTION", "title": "t", "summary": "s"},
    }


def _serve():
    srv = server.make_server(token="tok123", port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_server_auth_static_and_api(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", "/")
        r = c.getresponse()
        r.read()
        assert r.status == 403
        c.request("GET", "/?t=tok123")
        r = c.getresponse()
        r.read()
        assert r.status == 302
        ck = r.getheader("Set-Cookie") or ""
        assert "fl_session=tok123" in ck
        cookie = ck.split(";")[0]

        c.request("GET", "/", headers={"Cookie": cookie})
        r = c.getresponse()
        body = r.read()
        assert r.status == 200 and b'<div id="app">' in body

        c.request("GET", "/static/app.js", headers={"Cookie": cookie})
        r = c.getresponse()
        assert r.status == 200 and b"FlightLog SPA" in r.read()

        c.request("GET", "/api/health")
        r = c.getresponse()
        r.read()
        assert r.status == 401
        c.request("GET", "/api/health", headers={"Cookie": cookie})
        r = c.getresponse()
        j = json.loads(r.read())
        assert r.status == 200 and j["status"] == "ok"

        a = _analysis()
        history.add(a)
        c.request("GET", "/api/history", headers={"Cookie": cookie})
        r = c.getresponse()
        j = json.loads(r.read())
        assert r.status == 200 and j[0]["id"] == a["id"]
        c.request("GET", f"/api/analysis/{a['id']}", headers={"Cookie": cookie})
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read())["id"] == a["id"]
        c.request("DELETE", f"/api/analysis/{a['id']}", headers={"Cookie": cookie})
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read())["deleted"] is True
    finally:
        srv.shutdown()
        srv.server_close()


def test_upload_invalid_file_reports_job_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        hdrs = {
            "Cookie": "fl_session=tok123",
            "X-Filename": "bad.BIN",
            "Content-Type": "application/octet-stream",
        }
        c.request("POST", "/api/upload", body=b"this is not a dataflash log", headers=hdrs)
        r = c.getresponse()
        j = json.loads(r.read())
        assert r.status == 202 and "job_id" in j
        jid = j["job_id"]
        st = {}
        for _ in range(200):
            c.request("GET", f"/api/jobs/{jid}", headers={"Cookie": "fl_session=tok123"})
            r = c.getresponse()
            st = json.loads(r.read())
            if st.get("done"):
                break
            time.sleep(0.05)
        assert st.get("done") is True
        assert st.get("error") and "DataFlash" in st["error"]
        assert not list((tmp_path / "tmp").glob("*.bin"))
    finally:
        srv.shutdown()
        srv.server_close()


def test_server_cookie_exact_match_and_security_headers(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", "/api/health", headers={"Cookie": "xfl_session=tok123"})
        r = c.getresponse()
        r.read()
        assert r.status == 401
        c.request("GET", "/api/health", headers={"Cookie": "a=1; fl_session=tok123; b=2"})
        r = c.getresponse()
        r.read()
        assert r.status == 200
        assert r.getheader("X-Frame-Options") == "DENY"
        assert "default-src 'self'" in (r.getheader("Content-Security-Policy") or "")
        assert r.version == 11  # HTTP/1.1
    finally:
        srv.shutdown()
        srv.server_close()


def test_upload_too_large_is_rejected_413(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        headers = {
            "Cookie": "fl_session=tok123",
            "X-Filename": "big.bin",
            "Content-Length": str(3 * 1024**3),
        }
        c.putrequest("POST", "/api/upload")
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders()
        r = c.getresponse()
        j = json.loads(r.read())
        assert r.status == 413 and "too large" in j["error"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_analysis_pdf_route(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("reportlab")
    pytest.importorskip("matplotlib")
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    try:
        a = _analysis()
        history.add(a)
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.request("GET", f"/api/analysis/{a['id']}/pdf")
        r = c.getresponse()
        r.read()
        assert r.status == 401
        c.request("GET", f"/api/analysis/{a['id']}/pdf", headers={"Cookie": "fl_session=tok123"})
        r = c.getresponse()
        body = r.read()
        assert r.status == 200
        assert body[:5] == b"%PDF-"
        assert r.getheader("Content-Type") == "application/pdf"
        disp = r.getheader("Content-Disposition") or ""
        assert "attachment" in disp and "x_flight_report.pdf" in disp
        c.request("GET", "/api/analysis/nope/pdf", headers={"Cookie": "fl_session=tok123"})
        r = c.getresponse()
        r.read()
        assert r.status == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_session_token_persists_private(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path / "home1"))
    tok = server.session_token()
    assert len(tok) == 32 and all(c in "0123456789abcdef" for c in tok)
    path = tmp_path / "home1" / "session.token"
    assert path.read_text().strip() == tok
    if os.name == "posix":
        assert (path.stat().st_mode & 0o777) == 0o600
    assert server.session_token() == tok
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path / "home2"))
    assert server.session_token() != tok


def test_make_server_defaults_to_persistent_token(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = server.make_server(port=0)
    try:
        assert srv.token == server.session_token()
    finally:
        srv.server_close()


def test_notes_compare_exports_and_bundle(tmp_path, monkeypatch):
    import io
    import zipfile

    import pytest

    pytest.importorskip("reportlab")
    pytest.importorskip("matplotlib")
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    srv = _serve()
    port = srv.server_address[1]
    a = _analysis()
    b = _analysis(aid="fedcba9876543210")
    history.add(a)
    history.add(b)
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        hdr = {"Cookie": "fl_session=tok123"}
        c.request("GET", f"/api/analysis/{a['id']}/notes", headers=hdr)
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read())["notes"] == ""
        body = json.dumps({"notes": "Impact at T+42; inspect motor 3."}).encode()
        c.request(
            "PUT",
            f"/api/analysis/{a['id']}/notes",
            body=body,
            headers={**hdr, "Content-Type": "application/json"},
        )
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read())["notes"].startswith("Impact")
        c.request("GET", f"/api/analysis/{a['id']}", headers=hdr)
        r = c.getresponse()
        assert json.loads(r.read())["notes"].startswith("Impact")
        c.request("GET", f"/api/compare/{a['id']}/{b['id']}", headers=hdr)
        r = c.getresponse()
        cmp = json.loads(r.read())
        assert r.status == 200 and "measurements" in cmp and "summary" in cmp
        for fmt, ctype in (("kml", "kml"), ("gpx", "gpx"), ("geojson", "json"), ("csv", "csv")):
            c.request("GET", f"/api/analysis/{a['id']}/export/{fmt}", headers=hdr)
            r = c.getresponse()
            data = r.read()
            assert r.status == 200 and ctype in (r.getheader("Content-Type") or "")
            assert len(data) > 10
        c.request("GET", f"/api/analysis/{a['id']}/html", headers=hdr)
        r = c.getresponse()
        html = r.read().decode()
        assert r.status == 200 and "text/html" in (r.getheader("Content-Type") or "")
        assert "overall verdict" in html and "Checks" in html
        assert "http://" not in html and "https://" not in html
        c.request("GET", f"/api/analysis/{a['id']}/bundle", headers=hdr)
        r = c.getresponse()
        raw = r.read()
        assert r.status == 200 and r.getheader("Content-Type") == "application/zip"
        zf = zipfile.ZipFile(io.BytesIO(raw))
        names = set(zf.namelist())
        for need in (
            "manifest.json",
            "analysis.json",
            "report.pdf",
            "notes.txt",
            "track.kml",
            "track.gpx",
            "track.geojson",
            "series.csv",
            "SHA256SUMS",
        ):
            assert need in names
        manifest = json.loads(zf.read("manifest.json"))
        assert (
            manifest["source"]["sha256"] == a["file"]["sha256"] if "sha256" in a["file"] else True
        )
        assert manifest["engine"] == server.__version__
        c.request("GET", f"/api/analysis/{a['id']}/export/nope", headers=hdr)
        r = c.getresponse()
        r.read()
        assert r.status == 404
    finally:
        srv.shutdown()
        srv.server_close()
