"""Compare the self-message contract in all built-in and external themes.

Proof mode keeps strict theme requirements. Protected requests preserve the
complete drawing or the same refusal; automatic layout may move only self text.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_message_themes import RENDER, THEMES

BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
SOURCE_PATH = 'fixtures/sequence-self-cases/seq-self-active-short.mmd'
EXTERNAL_THEME_PATH = 'fixtures/themes/shiokaze.json'
HELPERS = ('scripts/browser_env.py', 'tests/inspect_sequence_message_themes.py',
           'tests/inspect_sequence_height_controls.py', 'src/native-theme.ts',
           'src/native-sequence-self-clearance.ts', 'src/native-sequence-message-clearance.ts',
           'src/native-sequence-height.ts', 'src/standard-diagram.ts')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def requests():
    return [dict(id=f'{theme}-{paper}-{fit}-' + ('default-padding' if padding is None else 'padding-8'),
                 theme=theme, paper=paper, fit=fit, paddingPt=padding)
            for theme in THEMES for paper in ('A4', 'A5')
            for fit in ('auto', 'fixed') for padding in (None, 8)]


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    figures = args.output / 'theme-svg' / args.browser
    figures.mkdir(parents=True, exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASE_CORE
    core = digest(args.dist / 'zugumi.js')
    source = (ROOT / SOURCE_PATH).read_text()
    external = json.loads((ROOT / EXTERNAL_THEME_PATH).read_text())
    corpus = requests()
    records, errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            for theme in THEMES:
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for spec in [item for item in corpus if item['theme'] == theme]:
                        row = page.evaluate(RENDER, dict(**spec, source=source, external=external))
                        pair = records.setdefault(spec['id'], dict(specification=spec))
                        pair[phase] = row
                        if row['ok']:
                            path = figures / f'{spec["id"]}-{phase}.svg'
                            path.write_text(row.pop('svg'))
                            row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(path))
        assert not errors and not network
    assert digest(args.dist / 'zugumi.js') == core
    path = args.output / f'self-themes-{args.browser}.json'
    write_json(path, dict(kind='sequence-self-theme-contract', release=json.loads((ROOT / 'package.json').read_text())['version'],
        coreSHA256=core, beforeSHA256=BASE_CORE, baselineRelease='0.1.0-rc.26',
        environment=environment, strictEnvironment=True, generatorSHA256=digest(Path(__file__)),
        helperSHA256={name: digest(ROOT / name) for name in HELPERS},
        measurementSHA256=sha256(RENDER.encode()).hexdigest(), sourceFile=SOURCE_PATH,
        sourceSHA256=digest(ROOT / SOURCE_PATH), externalThemeFile=EXTERNAL_THEME_PATH,
        externalThemeSHA256=digest(ROOT / EXTERNAL_THEME_PATH), cases=records,
        pageErrors=errors, externalRequests=network))
    from verify_sequence_self import validate_self_themes
    result = validate_self_themes(path, core)
    print(args.browser, 'self themes PASS', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc27/self-controls')
    run(parser.parse_args())
