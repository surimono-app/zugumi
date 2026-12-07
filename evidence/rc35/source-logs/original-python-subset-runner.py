"""Run an explicit current-source subset without claiming full historical acceptance."""
import json, os, re, sys, time, unittest
from hashlib import sha256
from pathlib import Path
base=Path('/workspace/scratch/d277936a2e07')
root=base/'python-source-check-rc35-ef314ee'
os.chdir(root)
sys.path.insert(0,str(root/'tests'))
sys.path.insert(0,str(root/'scripts'))
log=(base/'python-source-check-rc35-full-2.log').read_text()
classes=set(re.findall(r'^ERROR: setUpClass \(([^)]+)\)',log,re.M))
methods=set(re.findall(r'^ERROR: (?!setUpClass)[^\n]+ \(([^)]+)\)',log,re.M))
historical_successes={
 'test_rc20_verification.ReleaseEvidenceTests.test_er_hypothetical_width_rejects_changed_formula_inputs_and_totals',
 'test_systems_catalog.DevelopmentManuscripts.test_each_printed_condition_has_its_actual_artwork_and_measurement',
 'test_systems_catalog.DevelopmentManuscripts.test_explicit_manuscript_folds_survive_both_paper_sizes',
 'test_systems_catalog.DevelopmentManuscripts.test_standalone_svg_resolves_its_markers_and_japanese_glyphs',
}
methods.update(historical_successes)
def flattened(suite):
 for item in suite:
  if isinstance(item,unittest.TestSuite):yield from flattened(item)
  else:yield item
all_tests=list(flattened(unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_*.py')))
selected=[]; excluded=[]
for test in all_tests:
 identity=test.id()
 if identity in methods or any(identity.startswith(name+'.') for name in classes):
  excluded.append({'id':identity,'reason':'Uses original historical browser/PDF evidence outside the self-contained source fixtures', 'fullRunState':'passed after exact fixture recovery' if identity in historical_successes else 'blocked by an unavailable historical input or its class setup'})
 else:selected.append(test)
provenance=json.loads((base/'python-source-check-rc35-provenance.json').read_text())
historical={str((root/row['path']).resolve()) for row in provenance['recoveredHistoricalFixtures']}
reads=set()
def audit(event,args):
 if event=='open' and args and isinstance(args[0],(str,bytes)):
  value=os.path.abspath(os.fsdecode(args[0]))
  if value in historical:reads.add(value)
sys.addaudithook(audit)
started=time.monotonic()
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(selected))
record={'kind':'rc35-isolated-current-source-python-subset','sourceCommit':provenance['sourceCommit'],
 'command':'python /workspace/scratch/d277936a2e07/run_rc35_python_source_subset.py',
 'sourceDirectory':str(root),'selectionBasis':'docs/development.md permits individual self-contained tests; historical classes/methods are explicitly excluded and enumerated here',
 'discoveredTests':len(all_tests),'selectedTests':len(selected),'testsRun':result.testsRun,
 'passed':result.wasSuccessful(),'failures':[test.id() for test,_ in result.failures],
 'errors':[test.id() for test,_ in result.errors],'skipped':[(test.id(),reason) for test,reason in result.skipped],
 'excludedHistoricalTests':excluded,'selectedTestIds':[test.id() for test in selected],
 'historicalFixtureReads':sorted(reads),'seconds':time.monotonic()-started,
 'environment':{'python':sys.version,'bunExecutable':str(base/'toolchain/node_modules/.bin/bun'),
 'ZUGUMI_CHROMIUM':os.environ.get('ZUGUMI_CHROMIUM'),'LD_LIBRARY_PATH':os.environ.get('LD_LIBRARY_PATH')},
 'runnerSHA256':sha256(Path(__file__).read_bytes()).hexdigest(),
 'originalFullHistoryRecovered':False,'completeHistoricalSuitePassed':False,
 'physicalPrinterChecked':False,'macOSWKWebViewChecked':False}
(base/'python-source-check-rc35-subset.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps({key:record[key] for key in ('passed','discoveredTests','selectedTests','testsRun','failures','errors','skipped','historicalFixtureReads')}))
sys.exit(not result.wasSuccessful())
