"""Check authored Japanese words and final SVG paint in two offline browsers.

Word expectations below are written independently of the implementation and
Intl.Segmenter. Source text, manual breaks, graph meaning, paper fit and actual
font sizes remain acceptance conditions even when a different wrap scores well.
"""

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re

from inspect_routing_readability import (
    ROOT, browser_session, check_row, digest, documents as routing_documents,
    clean_consumer, measure, write_json,
)


FOLDER = ROOT / 'fixtures/japanese-wrap-cases'
TERMS = (
    '原本', '入力', '検証', '担当', '照会', '請求', '準備', '結果', '照合',
    '通知', '受領', '確認', '監査', '記録', '受付', '注文', '保存', '応答',
    '作成', '呼出', '配信', '処理', '内容', '承認', '場合', '追加', '調査',
    '必要', '更新', '履歴',
)


def paragraphs(text):
    return re.sub(r'<br\s*/?\s*>', '\n', text, flags=re.I).replace('\r\n', '\n').replace('\r', '\n').split('\n')


def chain(labels):
    return [(f'n{i}', f'n{i+1}', '') for i in range(len(labels)-1)]


def documents():
    metadata = {row['id']: row for row in json.loads((FOLDER/'manifest.json').read_text())['cases']}
    numbered = ['01 受領', '02 原本確認', '03 入力検証', '04 担当照会', '05 請求準備', '06 請求',
                '07 結果照合', '08 通知準備', '09 通知', '10 受領確認', '11 監査記録', '12 完了']
    mixed = ['01 注文APIで受付', '02 入力JSONを検証', '03 OrderServiceで照会', '04 注文記録を保存',
             '05 HTTP応答を作成', '06 通知APIを呼出', '07 結果JSONを照合', '08 監査記録を保存']
    explicit = ['01 原<br/>本確認', '02 入力<br/><br/>検証', '03 Order<br/>Service', '04 受領確認']
    framed = ['01 原本確認', '02 入力検証', '03 受領確認', '04 通知準備', '05 結果照合', '06 監査記録']
    definitions = [(f'wrap-numbered-{direction.lower()}', direction, numbered, chain(numbered), {}, {})
                   for direction in ('LR', 'RL', 'TB', 'BT')]
    definitions.extend([
        ('wrap-mixed-api', 'LR', mixed, chain(mixed), {}, {}),
        ('wrap-explicit-lines', 'TB', explicit, chain(explicit), {}, {}),
        ('wrap-framed-headings', 'TB', framed,
         [('n0', 'n1', ''), ('n1', 'n2', ''), ('n3', 'n4', ''), ('n4', 'n5', ''), ('n2', 'n3', '')],
         {f'n{i}': 'intake' if i < 3 else 'notice' for i in range(6)},
         {'intake': '受領記録と担当者への通知内容を確認する受付処理', 'notice': '配信結果と監査記録を照合する通知処理'}),
        ('wrap-condition-captions', 'LR',
         {'request': '注文記録を照合', 'check': '受領内容を確認', 'accept': '請求準備へ進む', 'inspect': '調査結果を記録'},
         [('request', 'check', ''), ('check', 'accept', '担当者の承認記録を照合できる場合'),
          ('check', 'inspect', '追加の原本確認と再調査が必要な場合'), ('inspect', 'request', '受領内容と更新履歴を再確認する')], {}, {}),
    ])
    rows = []
    for id_, direction, labels, edges, parents, groups in definitions:
        labels = labels if isinstance(labels, dict) else {f'n{i}': label for i, label in enumerate(labels)}
        rows.append({**metadata[id_], 'direction': direction, 'path': f'fixtures/japanese-wrap-cases/{id_}.mmd',
                     'authoredLabels': labels, 'nodeLabels': {key: ''.join(paragraphs(value)) for key, value in labels.items()},
                     'nodeShapes': {key: 'diamond' if key == 'check' else 'rect' for key in labels},
                     'parents': parents, 'groupLabels': groups, 'heavy': {},
                     'anchors': [''.join(paragraphs(value)) for value in [*labels.values(), *groups.values(), *[e[2] for e in edges if e[2]]]],
                     'edges': [[a, b, 'none', 'arrow_point', label] for a, b, label in edges],
                     'edgeStrokes': ['dotted' if id_ == 'wrap-condition-captions' and a == 'inspect' else 'normal' for a, _, _ in edges],
                     'routing': {'straightEdges': [], 'returnExits': [], 'requireFold': id_.startswith('wrap-numbered-')},
                     'allowPaperOverflow': []})
    original = deepcopy(next(row for row in routing_documents() if row['id'] == 'route-fold-lr'))
    original['authoredLabels'] = original['nodeLabels']
    original['groupLabels'] = {}
    rows.append(original)
    return rows


def line_ends(lines):
    offset = 0
    ends = []
    for line in lines[:-1]:
        offset += len(line)
        ends.append(offset)
    return ends


def label_audit(raw, lines):
    authored = paragraphs(raw)
    text = ''.join(authored)
    soft_ends = Counter(line_ends(lines)) - Counter(line_ends(authored))
    missing_hard = Counter(line_ends(authored)) - Counter(line_ends(lines))
    spans = [(match.start(), match.end(), match.group())
             for term in TERMS for match in re.finditer(re.escape(term), text)]
    spans += [(match.start(), match.end(), match.group())
              for match in re.finditer(r'[A-Za-z0-9_]+(?:[/.:-][A-Za-z0-9_]+)*', text)]
    splits = [{'offset': cut, 'words': sorted({term for start, end, term in spans if start < cut < end})}
              for cut in sorted(soft_ends) if any(start < cut < end for start, end, _ in spans)]
    return {'sourceMatches': ''.join(lines) == text, 'hardBreaksPreserved': not missing_hard,
            'authored': raw, 'lines': lines, 'protectedSplits': splits}


def wrapping_audit(row, spec):
    if not row['ok']:
        return {'labels': {}, 'protectedSplits': None}
    layout = row['layout']
    labels = {f'node:{node["id"]}': label_audit(spec['authoredLabels'][node['id']], node['label']['lines'])
              for node in layout['nodes']}
    labels.update({f'group:{group["id"]}': label_audit(spec['groupLabels'][group['id']], group['label']['lines'])
                   for group in layout['groups']})
    labels.update({f'edge:{i}': label_audit(spec['edges'][i][4], edge['label']['lines'])
                   for i, edge in enumerate(layout['edges']) if edge.get('label')})
    return {'labels': labels, 'protectedSplits': sum(len(label['protectedSplits']) for label in labels.values())}


def validate(row, spec):
    failures = check_row(row, spec, expect_improvement=False)
    if not row['ok']:
        return failures
    if row.get('fitMode') == 'auto':
        if row['wrappingAudit']['protectedSplits']:
            failures.append('automatic protected word splits remain')
        if row['svgAudit']['typeByRole'].get('node', 0) < 8.99:
            failures.append('automatic node type below 9 pt')
    for key, label in row['wrappingAudit']['labels'].items():
        if not label['sourceMatches']:
            failures.append('authored text changed: '+key)
        if not label['hardBreaksPreserved']:
            failures.append('authored hard break changed: '+key)
    return failures


def compare(before, after, mode):
    failures = []
    if not before['ok'] or not after['ok']:
        return failures
    if before['fits'] and not after['fits']:
        failures.append('previously fitting source now overflows')
    if after['wrappingAudit']['protectedSplits'] > before['wrappingAudit']['protectedSplits']:
        failures.append('protected word splits increased')
    for role, size in before['svgAudit']['typeByRole'].items():
        if after['svgAudit']['typeByRole'].get(role, 0) + .01 < size:
            failures.append('physical text shrank: '+role)
    if before['svgAudit']['text'] != after['svgAudit']['text']:
        failures.append('displayed text changed')
    if before['svgAudit']['nodePaint'] != after['svgAudit']['nodePaint']:
        failures.append('authored node paint changed')
    if after['crossings'] > before['crossings']:
        failures.append('crossings increased')
    if mode == 'fixed':
        for key, label in before['wrappingAudit']['labels'].items():
            if label['lines'] != after['wrappingAudit']['labels'][key]['lines']:
                failures.append('fixed line breaks changed: '+key)
    return failures


def negative_controls():
    raw = '02 原本確認'
    return {
        'splitJapaneseWord': bool(label_audit(raw, ['02 原', '本確認'])['protectedSplits']),
        'lostCharacter': not label_audit(raw, ['02 本確認'])['sourceMatches'],
        'joinedAuthoredBreak': not label_audit('原<br/>本確認', ['原本確認'])['hardBreaksPreserved'],
        'lostAuthoredEmptyLine': not label_audit('入力<br/><br/>検証', ['入力', '検証'])['hardBreaksPreserved'],
        'splitIdentifier': bool(label_audit('注文OrderService', ['注文Order', 'Service'])['protectedSplits']),
        'authoredSplitAllowed': not label_audit('原<br/>本確認', ['原', '本確認'])['protectedSplits'],
    }


def run(args):
    specs = documents()
    if args.only:
        specs = [spec for spec in specs if spec['id'] in args.only]
        if set(args.only) != {spec['id'] for spec in specs}:
            raise ValueError('Unknown manuscript selection')
    paths = {'before': args.previous_dist, 'after': args.dist}
    hashes = {phase: digest(path/'zugumi.js') for phase, path in paths.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    cases, failures, errors = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase, path in paths.items():
            with clean_consumer(ctx, dist=path, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for spec in specs:
                    for paper in ('A4', 'A5'):
                        for mode in ('fixed', 'auto'):
                            key = f'{spec["id"]}-{paper}-{mode}'
                            row, svg = measure(page, spec, paper, {'paperFit': mode})
                            row['fitMode'] = mode
                            row['wrappingAudit'] = wrapping_audit(row, spec)
                            row['findings'] = validate(row, spec)
                            pair = cases.setdefault(key, {'spec': spec, 'paper': paper, 'mode': mode,
                                                         'sourceSHA256': digest(ROOT/spec['path'])})
                            pair[phase] = row
                            if phase == 'after':
                                failures.extend(key+': '+failure for failure in row['findings'])
                            if svg and args.artwork:
                                name = f'{key}-{phase}-{args.browser}'
                                (args.output/(name+'.svg')).write_text(svg)
                                page.locator('svg').screenshot(path=str(args.output/(name+'.png')))
                                row['svgFile'], row['pngFile'] = name+'.svg', name+'.png'
                            print(args.browser, phase, key, row['wrappingAudit']['protectedSplits'], flush=True)
        for key, pair in cases.items():
            pair['comparisonFindings'] = compare(pair['before'], pair['after'], pair['mode'])
            failures.extend(key+': '+failure for failure in pair['comparisonFindings'])
        controls = negative_controls()
        if not all(controls.values()):
            failures.append('negative control missed')
        for phase, path in paths.items():
            if digest(path/'zugumi.js') != hashes[phase]:
                raise AssertionError('bundle changed during capture')
        record = {'browser': env, 'strictEnvironment': True, 'coreSHA256': hashes['after'], 'beforeSHA256': hashes['before'],
                  'sourceSHA256': {spec['id']: digest(ROOT/spec['path']) for spec in specs},
                  'cases': cases, 'negativeControls': controls, 'externalRequests': network, 'pageErrors': errors, 'failures': failures}
        write_json(args.output/f'japanese-wrap-{args.browser}.json', record)
    print('conditions', len(cases), 'failures', failures, flush=True)
    assert not errors and not network, (errors, network)
    assert not failures, failures
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT/'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT/'evidence/rc17/japanese-wrap')
    parser.add_argument('--artwork', action='store_true')
    parser.add_argument('--only', action='append', default=[])
    run(parser.parse_args())
