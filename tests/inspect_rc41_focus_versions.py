"""Read both fresh inherited staggered matrices against the frozen source.

This explicit-input integration check exercises the RC41 version argument in
the complete inherited SVG reader and proves that its RC40 default refuses the
same RC41 receipt. It does not render browsers or authorize release acceptance.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from er_staggered_branch_receipts import BASELINE_CORE, BASELINE_MODULE, validate_staggered_branch_stage
from package_oss_handoff import safe_name
from reproduce_rc34 import Stage


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--previous-dist', type=Path, required=True, help='Exact accepted RC39 shipping directory')
    parser.add_argument('--receipt', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    require(len(args.receipt) == 2, 'Supply one fresh receipt for each engine')
    require(not args.output.exists(), 'Independent inherited readback output already exists')
    identities = {file.relative_to(args.source).as_posix(): sha256(file.read_bytes()).hexdigest()
                  for file in (args.source / 'src').rglob('*.ts')}
    for name, expected in (('zugumi.js', BASELINE_CORE), ('index.js', BASELINE_MODULE)):
        digest = sha256((args.previous_dist / name).read_bytes()).hexdigest()
        require(digest == expected, 'Accepted RC39 baseline differs: ' + name)
        identities['baseline-previous/' + name] = digest
        identities['dist/' + name] = sha256((args.source / 'dist' / name).read_bytes()).hexdigest()
    rows, engines = [], set()
    for path in args.receipt:
        require(path.is_file() and not path.is_symlink(), 'Inherited receipt must be a regular file')
        raw = path.read_bytes()
        data = json.loads(raw)
        engine = data.get('browser', {}).get('engine')
        require(engine in ('chromium', 'webkit') and engine not in engines, 'Inherited engine is missing or repeated')
        engines.add(engine)
        current = dict(identities)
        for name in data.get('inputSHA256', {}):
            safe_name(name)
            source = args.source / name
            require(source.is_file() and not source.is_symlink(), 'Inherited source input is not a regular file')
            current[name] = sha256(source.read_bytes()).hexdigest()
        stage = Stage('er-staggered-branch-' + engine, (), path.name, 'previous')
        cases, roots = validate_staggered_branch_stage(stage, path.parent, current, expected_version='0.1.0-rc.41')
        require(len(cases) == len(roots) == 18 and len(data['directControls']) == 38,
                'Inherited staggered execution is incomplete')
        try:
            validate_staggered_branch_stage(stage, path.parent, current)
        except ValueError as error:
            require(str(error) == stage.name + ': Staggered ER execution did not complete',
                    'The RC40 default failed for a reason other than candidate version')
        else:
            raise ValueError('The inherited RC40 default accepted an RC41 receipt')
        rows.append(dict(engine=engine, conditions=len(cases), directControls=len(data['directControls']),
            sourceReceiptSHA256=sha256(raw).hexdigest(), explicitRC41Passed=True, defaultRC40Rejected=True,
            inputInventorySHA256=sha256(json.dumps(data['inputSHA256'], sort_keys=True,
                                                 separators=(',', ':')).encode()).hexdigest()))
    require(engines == {'chromium', 'webkit'}, 'Both fresh inherited browser matrices are required')
    summary = dict(kind='rc41-inherited-staggered-independent-readback', version='0.1.0-rc.41', passed=True,
        engines=rows, conditions=sum(row['conditions'] for row in rows),
        directControls=sum(row['directControls'] for row in rows), coreSHA256=identities['dist/zugumi.js'],
        moduleSHA256=identities['dist/index.js'], completeReleaseAcceptance=False,
        scriptSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        readerSHA256=sha256((args.source / 'scripts/er_staggered_branch_receipts.py').read_bytes()).hexdigest())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
