"""Measure identifier word breaks and preserve class semantics on both browsers."""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_class_reflow import MEASURE, flatten_styles

WORDS = r'''() => {
 const rows = [...document.querySelectorAll('g.node text')].map(text => {
  const lines = [...text.children].map(span => span.textContent ?? '');
  const whole = text.textContent ?? '';
  let offset = 0, brokenWords = 0;
  for (const line of lines.slice(0, -1)) {
   offset += line.length;
   const before = whole[offset - 1] ?? '', after = whole[offset] ?? '', next = whole[offset + 1] ?? '';
   const wordBoundary = /[a-z0-9]/u.test(before) && /[A-Z]/u.test(after)
     || /[A-Z]/u.test(before) && /[A-Z]/u.test(after) && /[a-z]/u.test(next);
   if (/[A-Za-z0-9]/u.test(before) && /[A-Za-z0-9]/u.test(after) && !wordBoundary) brokenWords++;
  }
  return {owner:text.closest('g.node')?.querySelector('.label-group')?.textContent,
   text:whole,lines,brokenWords};
 });
 return {rows,brokenWords:rows.reduce((sum, row) => sum + row.brokenWords, 0)};
}'''


def sources():
    names = ['class-readable-accounting', 'class-readable-http', 'class-readable-snake',
             'class-readable-widths', 'class-readable-mixed', 'class-readable-unsplit-token']
    return {name: (ROOT / 'fixtures/readability-cases' / f'{name}.mmd').read_text() for name in names}


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    core = hashlib.sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    previous = hashlib.sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    records = {}
    errors = []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for version, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for name, source in sources().items():
                    for paper in ['A4', 'A5']:
                        row = page.evaluate(MEASURE, dict(source=source, paper=paper, fixed=False))
                        svg = row.pop('svg')
                        row.pop('originalSvg')
                        row['wordBreaks'] = page.evaluate(WORDS)
                        row['sourceSHA256'] = hashlib.sha256(source.encode()).hexdigest()
                        pair = records.setdefault(f'{name}-{paper}', {})
                        pair[version] = row
                        if version != 'after':
                            continue
                        before = pair['before']
                        assert row['sourcePreserved'] and row['text'] == before['text'] and row['rawText'] == before['rawText'], (name, paper, 'text')
                        assert row['edges'] == before['edges'] and row['cardinality'] == before['cardinality'], (name, paper, 'relations')
                        assert flatten_styles(row) == flatten_styles(before, True), (name, paper, 'styles')
                        assert not row['nodeOverlaps'] and not any(node['intrusion'] for node in row['nodes']), (name, paper, 'compartments')
                        assert row['native']['overlappingLabels'] == 0 and row['native']['outsideLabels'] == 0, (name, paper, 'labels')
                        assert row['native']['considered'] <= 3, (name, paper, 'candidate bound')
                        if before['fits']:
                            assert row['fits'], (name, paper, 'fit regression')
                            assert row['native']['smallestTextPt'] >= before['native']['smallestTextPt'] - 0.01, (name, paper, 'font regression')
                        if name == 'class-readable-accounting' and paper == 'A5':
                            assert row['fits'] and row['native']['smallestTextPt'] >= 8.25 - 0.01
                            names = [text for text in row['wordBreaks']['rows'] if text['text'] in ['AccountingEntry', 'AdjustmentRecord']]
                            assert len(names) == 2 and all(text['brokenWords'] == 0 for text in names), names
                            assert row['wordBreaks']['brokenWords'] < before['wordBreaks']['brokenWords'], 'known split was not repaired'
                        if paper == 'A5':
                            (args.output / f'{name}-{args.browser}.svg').write_text(svg)
                            page.locator('svg').screenshot(path=str(args.output / f'{name}-{args.browser}.png'))
                fixed_source = sources()['class-readable-accounting']
                fixed = page.evaluate(MEASURE, dict(source=fixed_source, paper='A5', fixed=True))
                fixed.pop('svg'); fixed.pop('originalSvg')
                pair = records.setdefault('fixed-accounting-A5', {})
                pair[version] = fixed
                if version == 'after':
                    assert fixed['text'] == pair['before']['text'] and fixed['edges'] == pair['before']['edges']
                    assert not any(node['modified'] for node in fixed['nodes'])
        assert not network and not errors
        assert core == hashlib.sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
        assert previous == hashlib.sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
        write_json(args.output / f'class-words-{args.browser}.json', {
            'browser': environment[args.browser], 'environment': environment, 'coreSHA256': core, 'previousSHA256': previous,
            'cases': records, 'externalRequests': network, 'pageErrors': errors,
            'wordMetricScope': 'Breaks inside ASCII letters/digits excluding camel-case and acronym boundaries. Whole-word-only layout is not guaranteed for an indivisible token wider than its available column.'
        })
    print(args.browser, len(records), 'class identifier cases passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', default='chromium', choices=['chromium', 'webkit'])
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc15/class')
    run(parser.parse_args())
