"""Measure the six RC24 sequence layout targets using the established timer.

Run serially after functional browser captures. Each build gets one first-call
sample and three warm samples per manuscript; latency ratios are observations.
Both this fixed inventory and the shared measurement implementation are hashed.
"""
import argparse
from pathlib import Path

from benchmark_typography import run as benchmark
from browser_env import ROOT

CASES = (
    ('sequence', 'sequence-clearance-cases', 'seq-clearance-critical-both-six'),
    ('sequence', 'sequence-clearance-cases', 'seq-clearance-critical-long-six'),
    ('sequence', 'sequence-clearance-cases', 'seq-clearance-authored-active-six'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-unbroken-control'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-authored-blank'),
)


def run(args):
    benchmark(args, case_specs=CASES, producer_path=Path(__file__))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--corpus-root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, choices=(4,), default=4,
                        help='Exactly four calls per build and manuscript: one first call plus three warm calls')
    run(parser.parse_args())
