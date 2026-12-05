"""Print the RC27 measured manuscripts at physical size, retaining diagnosis pages."""
import argparse
from pathlib import Path
from browser_env import ROOT
from make_sequence_self_reader import manuscripts
from print_readability_cases import build

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, default=ROOT/'evidence/rc27/cases/current-chromium.json')
    parser.add_argument('--output', type=Path, default=ROOT/'evidence/rc27')
    parser.add_argument('--dist', type=Path, default=ROOT/'dist')
    args=parser.parse_args()
    build(args.record, args.output, args.dist, manifest=manuscripts(), title='自己返信と矢頭の読みやすさ', exact_page_size=True)
