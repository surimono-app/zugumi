"""Decompose saved branch widths without rendering a new public condition."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlparse

BASE = Path('/workspace/scratch/014e45bff3af')
SNAPSHOT = BASE / 'er-work/source'
PRIOR = Path('/workspace/scratch/3d05207f6543/cycle2/results/acceptance-rc40-v2')
sys.path[:0] = [str(SNAPSHOT / 'scripts'), str(SNAPSHOT / 'tests')]
from browser_env import browser_session, clean_consumer
from inspect_er_four_table_fit import PADDING

records = {}
for engine in ('chromium', 'webkit'):
    with browser_session(engine=engine, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=BASE / 'er-work/dist', with_beautiful=False) as page:
            probe = BASE / 'analysis/measure-er-minima.js'
            local = Path(unquote(urlparse(page.url).path)).parent / probe.name
            local.write_bytes(probe.read_bytes())
            page.add_script_tag(url=local.as_uri())
            for family, count in (('er-plain-branch-width', 3), ('er-rank-width', 4)):
                folder = PRIOR / family / engine
                receipt = folder / f'{family}-{engine}.json'
                data = json.loads(receipt.read_text())
                pair = data['cases']['long-word-A5-fixed-8']
                svg = folder / pair['after']['svgFile']
                assert sha256(svg.read_bytes()).hexdigest() == pair['after']['svgSHA256']
                for floor in (9, 8):
                    row = page.evaluate('measureErMinima', dict(drawing=svg.read_text(), source=pair['source'], count=count,
                                                               placementScale=floor/9))
                    assert abs(row['actualPaintBodyPt'] - floor) < .01
                    gutters = page.evaluate(PADDING)
                    row['measuredGutters'] = {key:gutters[key] for key in
                        ('complete','minimumClearancePt','minimumTitleClearancePt')}
                    assert gutters['complete']
                    row['minimumProbeGuttersPass'] = (min(gutters['minimumClearancePt'].values()) >= 1.98
                                                     and min(gutters['minimumTitleClearancePt'].values()) >= 1.98)
                    row.update(inputSVG=str(svg), inputSVGSHA256=sha256(svg.read_bytes()).hexdigest(),
                               inputReceipt=str(receipt), inputReceiptSHA256=sha256(receipt.read_bytes()).hexdigest(),
                               sourceFile=pair['sourceFile'], environment=environment)
                    records[f'{family}-{engine}-body-{floor}'] = row
        assert network == []
result = dict(kind='exploratory-er-width-decomposition', completeAcceptance=False,
              probeSHA256=sha256((BASE / 'analysis/measure-er-minima.ts').read_bytes()).hexdigest(),
              compiledProbeSHA256=sha256((BASE / 'analysis/measure-er-minima.js').read_bytes()).hexdigest(),
              driverSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
              gutterMeasurementSHA256=sha256(PADDING.encode()).hexdigest(),
              sourceSHA256={str(path.relative_to(SNAPSHOT)):sha256(path.read_bytes()).hexdigest()
                            for path in (SNAPSHOT / 'src').rglob('*.ts')},
              cases=records)
output = BASE / 'analysis/er-width-minima.json'
output.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({key: dict(**row['physical'], measuredBodyPt=row['actualPaintBodyPt'],
                           minimumProbeGuttersPass=row['minimumProbeGuttersPass'], gutters=row['measuredGutters'])
                  for key,row in records.items()}, indent=2))
