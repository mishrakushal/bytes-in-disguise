"""cds encode | decode | roundtrip | list"""

import argparse
import sys
import tempfile
from pathlib import Path

from cds.frame import DecodeError
from cds.registry import METHODS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cds", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("encode", "decode"):
        cmd = sub.add_parser(name)
        cmd.add_argument("method", choices=METHODS)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("target", type=Path)
    trip = sub.add_parser("roundtrip")
    trip.add_argument("source", type=Path)
    trip.add_argument("methods", nargs="*", help="default: all methods")
    sub.add_parser("list")
    args = parser.parse_args(argv)

    if args.command == "list":
        for m in METHODS.values():
            print(f"{m.name:18}{m.medium:12}{m.title}{' (plain sight)' * m.plain_sight}")
        return 0
    if args.command == "roundtrip":
        data = args.source.read_bytes()
        failed = 0
        if unknown := set(args.methods) - set(METHODS):
            parser.error(f"unknown methods: {', '.join(sorted(unknown))}")
        for name in args.methods or METHODS:
            with tempfile.TemporaryDirectory() as tmp:
                carrier = Path(tmp) / f"carrier{METHODS[name].ext}"
                try:
                    METHODS[name].encode(data, carrier)
                    ok = METHODS[name].decode(carrier) == data
                except Exception as exc:  # report it and go on with the next method
                    ok = False
                    print(f"  {type(exc).__name__}: {exc}", file=sys.stderr)
            print(f"{'ok  ' if ok else 'FAIL'} {name}")
            failed += not ok
        return min(failed, 1)
    if args.target.exists():
        parser.error(f"{args.target} already exists")
    method = METHODS[args.method]
    if args.command == "encode":
        method.encode(args.source.read_bytes(), args.target)
        return 0
    try:
        args.target.write_bytes(method.decode(args.source))
    except DecodeError as exc:
        print(f"cannot decode: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
