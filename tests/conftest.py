import os
import pathlib

import pytest

from flightlog.core.model import ParsedLog


def make_log(columns=None, events=None, params=None, **kw):
    base = dict(
        path="x",
        name="x.BIN",
        size=0,
        sha256="0" * 64,
        records=1,
        span_s=100.0,
        params=params or {},
        counts={},
        columns=columns or {},
        events=events or [],
        identity=dict(
            firmware="ArduCopter V4.7.2",
            board="CubeOrangePlus",
            frame="HEXA/X",
            profile="copter",
            vehicle="ArduCopter",
        ),
        utc_start=None,
        utc_end=None,
        utc_source=None,
        boot_banners=1,
        timer_resets=0,
    )
    base.update(kw)
    return ParsedLog(**base)


@pytest.fixture(scope="session")
def corpus_dir():
    default = pathlib.Path(__file__).resolve().parents[2]
    return pathlib.Path(os.environ.get("FLIGHTLOG_CORPUS", default))


def _src_key() -> str:
    import hashlib

    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "flightlog"
    h = hashlib.sha256()
    for f in sorted(root.rglob("*.py")):
        st = f.stat()
        h.update(str(f.relative_to(root)).encode())
        h.update(str(st.st_size).encode())
        h.update(str(st.st_mtime_ns).encode())
    return h.hexdigest()[:10]


@pytest.fixture(scope="session")
def parsed_logs(corpus_dir):
    import pickle

    from flightlog.core.parse import parse_log

    cache_dir = (
        pathlib.Path(__file__).resolve().parents[1] / ".pytest_cache" / "parsed" / _src_key()
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = {}

    def get(name):
        if name not in cache:
            pk = cache_dir / (name.replace(" ", "_") + ".pkl")
            if pk.exists():
                with open(pk, "rb") as fh:
                    cache[name] = pickle.load(fh)
            else:
                cache[name] = parse_log(str(corpus_dir / name))
                with open(pk, "wb") as fh:
                    pickle.dump(cache[name], fh, protocol=pickle.HIGHEST_PROTOCOL)
        return cache[name]

    return get
