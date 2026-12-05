"""Measure the RC26 sequence targets and preservation controls using the established timer.

Run serially after functional browser captures. Each build gets one first-call
sample and three warm samples per manuscript; latency ratios are observations.
Both this fixed inventory and the shared measurement implementation are hashed.
"""
import argparse
from pathlib import Path

from benchmark_typography import run as benchmark
from browser_env import ROOT

CASES = (
    ('sequence', 'sequence-message-cases', 'seq-message-middle-active'),
    ('sequence', 'sequence-message-cases', 'seq-message-crossing-return'),
    ('sequence', 'sequence-message-cases', 'seq-message-tight-control'),
    ('sequence', 'sequence-lane-cases', 'seq-lane-japanese-control'),
    ('sequence', 'sequence-height-cases', 'seq-height-par-branches'),
    ('sequence', 'sequence-height-cases', 'seq-height-authored-blank'),
    ('sequence', 'sequence-height-cases', 'seq-height-self-message'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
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
