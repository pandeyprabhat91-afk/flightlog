from flightlog import jobs


def test_job_uses_uploaded_filename(tmp_path, monkeypatch):
    src = tmp_path / "deadbeef.bin"
    src.write_bytes(b"x")

    def fake_analyse(path, progress=None):
        assert path == str(src)
        return {"id": "0123456789abcdef", "file": {"name": "deadbeef.bin", "size": 1}}

    added = []
    monkeypatch.setattr(jobs, "analyse_file", fake_analyse)
    monkeypatch.setattr(jobs.history, "add", lambda a: added.append(a) or {})
    job = jobs.Job("j1", "Original Name.BIN")
    jobs._run(job, str(src))
    assert job.done and job.error is None
    assert added and added[0]["file"]["name"] == "Original Name.BIN"
    assert not src.exists()


def test_job_prune_keeps_recent_finished(monkeypatch):
    monkeypatch.setattr(jobs, "JOBS", {})
    done = []
    for i in range(60):
        j = jobs.Job(f"j{i}", f"n{i}")
        j.done = True
        j.finished_at = float(i)
        done.append(j)
        jobs.JOBS[j.id] = j
    jobs._prune()
    assert len(jobs.JOBS) == 50
    assert "j0" not in jobs.JOBS and "j59" in jobs.JOBS
