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
    sub.add_parser("version")
    args = ap.parse_args(argv)
    if args.cmd == "version":
        print(__version__)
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
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
