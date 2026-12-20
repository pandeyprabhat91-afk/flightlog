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
    sub.add_parser("version")
    args = ap.parse_args(argv)
    if args.cmd == "version":
        print(__version__)
        return 0
    if args.cmd == "serve":
        from .server import serve

        return serve(port=args.port, open_browser=not args.no_open)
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
