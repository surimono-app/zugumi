"""Run source gates for one clean RC41 commit; this is not release acceptance."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, output = args.source.resolve(), args.output.resolve()
    assert output != root and root not in output.parents and not output.exists()
    def git(*argv):
        return subprocess.check_output(['git', *argv], cwd=root, text=True).strip()
    assert git('rev-parse', 'HEAD') == args.commit and not git('status', '--porcelain')
    tree = git('rev-parse', 'HEAD^{tree}')
    shipping = {p.name: {'bytes': p.stat().st_size, 'sha256': digest(p)} for p in (root/'dist').glob('*.js')}
    assert set(shipping) == {'zugumi.js','index.js','beautiful-1.1.3.js','surimono-bridge.js'}
    output.mkdir(parents=True)
    receipt = dict(kind='zugumi-rc41-exchange1-source-gates', sourceCommit=args.commit,
        sourceTree=tree, version='0.1.0-rc.41', startedAtUTC=datetime.now(timezone.utc).isoformat(),
        passed=False, completeReleaseAcceptance=False, steps=[], shippingBefore=shipping,
        driverSHA256=digest(Path(__file__)))
    target = output/'source-gates.json'
    def save():
        target.write_text(json.dumps(receipt, indent=2)+'\n')
    def run(name, command):
        log=output/(name+'.log')
        start=datetime.now(timezone.utc).isoformat()
        with log.open('x') as stream:
            result=subprocess.run(command,cwd=root,stdout=stream,stderr=subprocess.STDOUT)
        entry=dict(name=name,command=command,startedAtUTC=start,
            finishedAtUTC=datetime.now(timezone.utc).isoformat(),exitCode=result.returncode,
            log=log.name,logSHA256=digest(log),passed=result.returncode==0)
        receipt['steps'].append(entry);save()
        assert result.returncode==0, name
        assert git('rev-parse','HEAD')==args.commit and git('rev-parse','HEAD^{tree}')==tree and not git('status','--porcelain'), name+' changed source'
        print('PASS',name,flush=True)
    save()
    try:
        for name, command in (
            ('lint',['bun','run','lint']),('typecheck',['bun','run','typecheck']),
            ('bun-tests',['bun','run','test']),('build',['bun','run','build']),
            ('bundle-audit',[sys.executable,'-B','tests/inspect_bundle.py'])):
            run(name,command)
        selection=output/'python-selection.json'
        run('python-selection',[sys.executable,'-B','scripts/check_python_source.py','--source',str(root),'--write-selection',str(selection)])
        run('python-source',[sys.executable,'-B','scripts/check_python_source.py','--source',str(root),
            '--selection',str(selection),'--output',str(output/'python-source-checks.json')])
        python=json.loads((output/'python-source-checks.json').read_text())
        selected=json.loads(selection.read_text())
        bun=(output/'bun-tests.log').read_text()
        receipt['counts']=dict(bunTests=int(re.search(r'(\d+) pass',bun)[1]),
            bunAssertions=int(re.search(r'(\d+) expect\(\) calls',bun)[1]),
            pythonSelected=selected['selectedTests'],pythonDiscovered=selected['discoveredTests'],
            pythonHistoricalExclusions=len(selected['excludedHistoricalTests']))
        assert receipt['counts']['pythonHistoricalExclusions']==47
        after={p.name:{'bytes':p.stat().st_size,'sha256':digest(p)} for p in (root/'dist').glob('*.js')}
        assert after==shipping
        receipt.update(passed=True,shippingAfter=after,sourceUnchanged=True,
            finishedAtUTC=datetime.now(timezone.utc).isoformat(),
            pythonSelectionSHA256=digest(selection),pythonReceiptSHA256=digest(output/'python-source-checks.json'))
        save()
    except BaseException as error:
        receipt.update(error=str(error),finishedAtUTC=datetime.now(timezone.utc).isoformat());save();raise
    print(json.dumps({'passed':receipt['passed'],'sourceCommit':args.commit,'counts':receipt['counts']}),flush=True)


if __name__=='__main__':
    main()
