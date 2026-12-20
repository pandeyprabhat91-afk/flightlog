from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .core.pipeline import analyse_file


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="flightlog", description="Forensic ArduPilot flight-log analyser"
    )
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("analyse", help="analyse a .BIN log and write the Analysis JSON")
    a.add_argument("path")
    a.add_argument("-o", "--out")
    s = sub.add_parser("serve", help="start the local web UI (default)")
    s.add_argument(
        "--port",
        type=int,
        default=None,
        help="listen port (default 8765; random if busy; 0 = random)",
    )
    s.add_argument("--no-open", action="store_true")
    r = sub.add_parser("report", help="analyse a .BIN log and write a PDF report")
    r.add_argument("path")
    r.add_argument("-o", "--out")
    c = sub.add_parser("compare", help="compare two analysis JSON files or two .BIN logs")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--json", action="store_true", help="print the comparison as JSON")
    sub.add_parser("version")
    args = ap.parse_args(argv)
    if args.cmd == "version":
        print(__version__)
        return 0
    if args.cmd == "serve":
        from .server import serve

        return serve(port=args.port, open_browser=not args.no_open)
    if args.cmd == "compare":
        from .core.compare import compare_analyses

        def _load(path):
            if path.lower().endswith(".json"):
                with open(path, encoding="utf-8") as fh:
                    return json.load(fh)
            return analyse_file(path)

        try:
            res = compare_analyses(_load(args.a), _load(args.b))
        except Exception as e:  # noqa: BLE001
            print(f"error: {e}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, indent=1))
            return 0
        a, b = res["a"], res["b"]
        print(f"A: {a.get('name')} — {a.get('verdict')}: {a.get('headline')}")
        print(f"B: {b.get('name')} — {b.get('verdict')}: {b.get('headline')}")
        print("Changes:")
        for m in res["measurements"]:
            if m["change"] in ("worse", "better", "changed"):
                print(f"  {m['change']:7} {m['label']}: {m['a']} -> {m['b']} ({m['delta']:+})")
        for k, v in res["summary"].items():
            print(f"  {k}: {v}")
        for p in res["parameters"]:
            print(f"  param {p['key']}: {p['a']} -> {p['b']} ({p['change']})")
        for c in res["checks"]:
            if c["change"] not in ("same",):
                print(f"  check {c['id']} [{c['title']}]: {c['a']} -> {c['b']} ({c['change']})")
        return 0
    if args.cmd == "report":
        from .pdf import build_pdf

        out = args.out or (args.path.rsplit(".", 1)[0] + "_flight_report.pdf")
        try:
            res = analyse_file(args.path)
            build_pdf(res, out)
        except Exception as e:  # noqa: BLE001
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"wrote {out}")
        return 0
    if args.cmd == "analyse":
        try:
            res = analyse_file(args.path)
        except Exception as e:  # noqa: BLE001
            print(f"error: {e}", file=sys.stderr)
            return 1
        txt = json.dumps(res, indent=1)
        if args.out:
            with open(args.out, "w") as fh:
                fh.write(txt)
            print(f"wrote {args.out}")
        else:
            print(txt)
        return 0
    from .server import serve

    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
