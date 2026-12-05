"""Compare state identifier typography and immutable author controls with RC18."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_native_orientation import MEASURE
from inspect_state_refinements import STATE_EXTRA

LABELS = r'''() => {
 const svg=document.querySelector('svg');
 const norm=s=>s.replace(/\s+/gu,'');
 const labelRows=[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>({
  text:norm(t.textContent||''),
  rows:[...t.querySelectorAll('tspan.row')].map(r=>r.textContent.trim()),
  fill:getComputedStyle(t).fill
 })).filter(t=>t.text);
 const paint=[...svg.querySelectorAll('g.node,g.cluster')].map(g=>({
  label:norm([...g.querySelectorAll('text')].filter(t=>t.closest('g.node,g.cluster')===g).map(t=>t.textContent).join('')),
  classes:[...g.classList].filter(c=>!c.startsWith('statediagram-state')).sort(),
  shapes:[...g.querySelectorAll('rect,path,polygon,circle,ellipse')].filter(n=>n.closest('g.node,g.cluster')===g&& !n.classList.contains('label-container')).map(n=>({tag:n.tagName,fill:getComputedStyle(n).fill,stroke:getComputedStyle(n).stroke})).sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)))
 })).sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
 return {labelRows,paint};
}'''


def manuscripts():
    folder = ROOT / 'fixtures/state-typography-cases'
    rows = [{**case, 'source': (folder / (case['id'] + '.mmd')).read_text()}
            for case in json.loads((folder / 'manifest.json').read_text())['cases']]
    source = (ROOT / 'fixtures/state-refinement-cases/state-compact-identifiers.mmd').read_text()
    rows.insert(0, {'id': 'state-compact-identifiers-auto', 'source': source,
                    'anchors': ['AuthenticationService', 'TokenValidator']})
    return rows


def split_identifiers(row, anchors):
    """Known Latin fixture words may break only at natural identifier boundaries."""
    splits = []
    for anchor in anchors:
        if not anchor.isascii() or not anchor.isalnum():
            continue
        label = next((label for label in row['labelRows'] if label['text'] == anchor), None)
        assert label, ('missing-visible-identifier', anchor, row['labelRows'])
        cursor = 0
        for part in label['rows'][:-1]:
            cursor += len(''.join(part.split()))
            before, after = anchor[cursor-1:cursor], anchor[cursor:cursor+1]
            following = anchor[cursor+1:cursor+2]
            boundary = (before.islower() and after.isupper()) or (before.isupper() and after.isupper() and following.islower()) or before.isdigit() != after.isdigit()
            if not boundary:
                splits.append({'label': anchor, 'at': cursor, 'rows': label['rows']})
    return splits


def inspect_pair(before, after, key, *, fixed=False, orientation='auto'):
    assert after['ok'] and after['sourcePreserved'] and not after['broken'], (key, 'source-svg')
    for field in ('text', 'edges', 'paint'):
        assert before[field] == after[field], (key, field, before[field], after[field])
    assert not before['fits'] or after['fits'], (key, 'fit-regression')
    for field in ('outsideLabels', 'overlappingLabels', 'overfullLabels'):
        assert after['native'][field] <= before['native'][field], (key, field)
    old_splits = {(s['label'], s['at']) for s in before['splitIdentifiers']}
    new_splits = {(s['label'], s['at']) for s in after['splitIdentifiers']}
    # Resolving a word split may cost at most 0.1 pt; all other changes must
    # retain the actual font size, and no accepted result may fall below 8 pt.
    allowance = .1 if new_splits < old_splits else .01
    assert after['minPaintPt'] >= max(8 - .01, before['minPaintPt'] - allowance), (key, 'actual-font-floor', before['minPaintPt'], after['minPaintPt'])
    assert after['native']['considered'] <= (1 if fixed else 5), (key, 'candidate-budget')
    if fixed:
        assert after['geometry'] == before['geometry'], (key, 'fixed-geometry')
        assert after['labelRows'] == before['labelRows'], (key, 'fixed-label-rows')
    elif orientation == 'preserve':
        assert after['native']['selectedDirection'] == after['native']['sourceDirection'], (key, 'source-direction')
    assert new_splits <= old_splits, (key, 'new-word-split', old_splits, new_splits)


def run(a):
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / 'svg').mkdir(exist_ok=True)
    corpus = manuscripts()
    records, fixed, errors = {}, {}, []
    with browser_session(engine=a.browser, strict=True) as (ctx, env, network):
        for phase, dist in [('before', a.previous_dist), ('after', a.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for case in corpus:
                    orientation = 'preserve' if case['id'].endswith(('-bt', '-tb', '-rl', '-nested')) else 'auto'
                    for paper, fit in [('A4', 'auto'), ('A5', 'auto'), ('A5', 'fixed')]:
                        key = case['id'] + '-' + paper
                        row = page.evaluate(MEASURE, dict(source=case['source'], paper=paper, fit=fit, orientation=orientation))
                        assert row['ok'], (key, phase, fit, row)
                        row.update(page.evaluate(STATE_EXTRA))
                        row.update(page.evaluate(LABELS))
                        # The authored fixture intentionally splits some anchors;
                        # its exact rows are checked separately below.
                        row['splitIdentifiers'] = split_identifiers(row, [] if case['id'].endswith('-explicit') else case['anchors'])
                        svg = row.pop('svg')
                        stem = '-'.join((key, fit, phase, a.browser))
                        path = a.output / 'svg' / (stem + '.svg')
                        path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(), svgFile='svg/' + path.name, svgSHA256=sha256(svg.encode()).hexdigest())
                        collection = fixed if fit == 'fixed' else records
                        collection.setdefault(key, {})[phase] = row
                        if phase == 'after':
                            inspect_pair(collection[key]['before'], row, key, fixed=fit == 'fixed', orientation=orientation)
                            if case['id'].endswith('-explicit'):
                                labels = {label['text']: label['rows'] for label in row['labelRows']}
                                for label, expected in {'AuthenticationService': ['Authentication', 'Service'], 'TokenValidator': ['Token', 'Validator'], 'AuditHistoryRecorder': ['AuditHistory', 'Recorder'], 'tokenreceived': ['token', 'received'], 'tokenverified': ['token', 'verified']}.items():
                                    assert labels[label] == expected, (key, label, 'authored-line-breaks', labels[label])
                        if a.artwork and paper == 'A5' and fit == 'auto':
                            page.locator('svg').screenshot(path=a.output / (stem + '.png'))
        assert not errors and not network, (errors, network)
    for case_id in ('state-compact-identifiers-auto', 'state-identifier-auto'):
        target = records[case_id + '-A5']['after']
        assert target['fits'] and target['minPaintPt'] >= 9 - .01 and not target['splitIdentifiers'], (case_id, 'regression-target')
        assert next(label for label in target['labelRows'] if label['text'] == 'AuthenticationService')['rows'] == ['AuthenticationService']
    unresolved = {key: pair['after']['splitIdentifiers'] for key, pair in records.items() if pair['after']['splitIdentifiers']}
    result = {'environment': env, 'coreSHA256': sha256((a.dist / 'zugumi.js').read_bytes()).hexdigest(), 'beforeSHA256': sha256((a.previous_dist / 'zugumi.js').read_bytes()).hexdigest(), 'cases': records, 'fixed': fixed, 'unresolvedIdentifiers': unresolved, 'externalRequests': network, 'pageErrors': errors}
    write_json(a.output / ('state-typography-' + a.browser + '.json'), result)
    if a.require_clean:
        assert not unresolved, unresolved
    print(json.dumps({'browser': a.browser, 'cases': len(records), 'fixed': len(fixed), 'remainingStandardIdentifiers': list(unresolved)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc19/state')
    parser.add_argument('--artwork', action='store_true')
    parser.add_argument('--require-clean', action='store_true')
    run(parser.parse_args())
