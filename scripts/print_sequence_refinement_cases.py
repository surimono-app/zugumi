"""Print the RC26 measured manuscripts at physical size, retaining diagnosis pages."""
import argparse
from pathlib import Path
from browser_env import ROOT
from make_sequence_refinement_reader import manuscripts
from print_readability_cases import build

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, default=ROOT/'evidence/rc26/cases/current-chromium.json')
    parser.add_argument('--output', type=Path, default=ROOT/'evidence/rc26')
    parser.add_argument('--dist', type=Path, default=ROOT/'dist')
    args=parser.parse_args()
    build(args.record, args.output, args.dist, manifest=manuscripts(), title='メッセージの読みやすさと組版時間', exact_page_size=True)
