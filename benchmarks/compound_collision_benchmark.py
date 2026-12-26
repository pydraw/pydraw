#!/usr/bin/env python3
"""Compare group overlap queries with an exhaustive loop on two grids."""

import argparse
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydraw import CompoundObject, Rectangle, Screen  # noqa: E402
from pydraw.backends.recording import RecordingRuntime  # noqa: E402
from pydraw.runtime import install_runtime  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--side', type=int, default=8, help='rows and columns in each grid')
    parser.add_argument('--repeats', type=int, default=25)
    args = parser.parse_args()
    if args.side < 2 or args.repeats < 1:
        parser.error('side must be at least 2 and repeats must be positive')

    install_runtime(RecordingRuntime())
    screen = Screen()

    def grid(offset):
        return [Rectangle(screen, 10 * x + offset, 10 * y, 3, 3)
                for y in range(args.side) for x in range(args.side)]

    a, b = grid(0), grid(5)
    left, right = CompoundObject(*a), CompoundObject(*b)

    def exhaustive():
        return any(first.overlaps(second) for first in a for second in b)

    def indexed():
        return left.overlaps(right)

    def measure(query, expected, rebuild=False):
        samples = []
        for _ in range(args.repeats):
            if rebuild:
                # Drop both trees outside the timed region. The query builds
                # them lazily, with the same cached shape bounds as the loop.
                left.update()
                right.update()
            start = perf_counter_ns()
            result = query()
            samples.append(perf_counter_ns() - start)
            if result != expected:
                raise AssertionError(f'{query.__name__} returned {result}, expected {expected}')
        return median(samples) / 1000

    def scenario(expected):
        # Prime shape bounds and both trees before comparing steady-state costs.
        exhaustive()
        indexed()
        return {
            'exhaustive_us': measure(exhaustive, expected),
            'build_and_query_us': measure(indexed, expected, rebuild=True),
            'cached_query_us': measure(indexed, expected),
        }

    results = {'children_per_group': len(a), 'repeats': args.repeats}
    results['interleaved_gaps'] = scenario(False)
    b[-1].move(-2, 0)
    results['last_pair_touches'] = scenario(True)
    right.move(-2, 0)
    results['first_pair_touches'] = scenario(True)
    right.move(10 * args.side, 0)
    results['separated'] = scenario(False)
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
