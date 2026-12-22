"""Development check for one or more methods. It never uses the official seed.

uv run python -m bench.dev card_decks pixel_grid --seeds 3
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor

from bench import measure, spec
from cds.registry import METHODS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("methods", nargs="+", choices=METHODS)
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--sizes", type=int, nargs="+", default=list(spec.SIZES.values()))
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    problems = 0
    with ProcessPoolExecutor(args.workers) as pool:
        for name in args.methods:
            print(f"== {name}")
            jobs = {
                (test, size): [
                    pool.submit(measure.survival, name, test, size, f"dev-{s}")
                    for s in range(args.seeds)
                ]
                for test in spec.TESTS[METHODS[name].medium]
                for size in args.sizes
            }
            clean = [
                pool.submit(measure.eligibility, name, kind, size, "dev-0")
                for size in args.sizes
                for kind in spec.KINDS
            ]
            for job in clean:
                row = job.result()
                problems += row["status"] != "pass"
                if row["kind"] == "random" or row["status"] != "pass":
                    ratio = row["carrier_bytes"] / row["size"]
                    print(f"  {row['size']:>7} {row['kind']:7}{row['status']:8}ratio {ratio:.2f}")
            for (test, size), futures in jobs.items():
                rows = [f.result() for f in futures]
                states = [r["status"] for r in rows]
                problems += bool({"wrong", "error", "harness_error"} & set(states))
                for error in {r["error"] for r in rows if "error" in r}:
                    print(f"  ! {error}")
                bad = [s for s in states if s != "pass"]
                print(
                    f"  {size:>7} {test:24}{len(states) - len(bad)}/{len(states)} {set(bad) or ''}"
                )
            for size in args.sizes:
                row = pool.submit(measure.speed, name, size, "dev-0").result()
                print(f"  {size:>7} encode {row['encode_s']:.2f}s decode {row['decode_s']:.2f}s")
    return min(problems, 1)


if __name__ == "__main__":
    sys.exit(main())
