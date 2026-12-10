"""Summarize measurements without upgrading an experimental failure to acceptance."""
from hashlib import sha256
from pathlib import Path
import json
W=Path(__file__).resolve().parent;ROOT=Path('/tmp/zugumi-er-20261210')
base=json.loads((W/'initial/results.json').read_text());ink=json.loads((W/'initial/ink-boundary-and-clearance.json').read_text());ports=json.loads((W/'side-port-results.json').read_text())
assert all(sha256((ROOT/name).read_bytes()).hexdigest()==value for name,value in base['sourceSHA256'].items())
rows={}
for key,row in base['cases'].items():
 inputrow=base['inputs'][row['inputKey']];boundary=ink['cases'][key]['comparison'];clearance=ink['cases'][key]['clearance']
 rows[key]=dict(bodyPt=row['bodyPt'],physical=row['physical'],rawPrototypePassed=row['passed'],rawFailedChecks=[k for k,v in row['checks'].items() if not v],
  actualMinimumTextPt=min(t['fontPt'] for t in row['textFloors']),minimumGlyphGutterPt=min(row['padding']['minimumClearancePt'].values()),
  minimumHeadingGutterPt=min(row['padding']['minimumTitleClearancePt'].values()),minimumRecordWidths=row['minima'],
  tables=row['tables'],centerAdvancesPt=row['centerAdvancesPt'],bandOrder=row['plan']['order'],gapPt=row['plan']['gap']*.75*row['scale'],
  boundaryDiagnosticPassed=boundary['passed'],maximumMarkerLocalClipDelta=boundary['maxMaskClipDelta'],
  boundaryDifferences=[part for part in boundary['parts'] if part['differenceSamples']],clearance=clearance,
  sourcePortMeasurement=ports['cases'][key]['comparison'],sourceIdentity=row['identity'],savedGeometryReopened=row['checks']['reopenedPhysicalGeometry'],
  savedMarkerPaintReopened=row['checks']['reopenedPaint'],sourceSHA256=row['sourceSHA256'],
  inputFile='initial/'+inputrow['svgFile'],inputSHA256=inputrow['svgSHA256'],svgFile='initial/'+row['svgFile'],svgSHA256=row['svgSHA256'],
  pngFile='initial/'+row['pngFile'],pngSHA256=row['pngSHA256'])
result=dict(kind='four-band-continuation-exploration-summary',productionPolicyChanged=False,completeAcceptance=False,
 sourceCommit='2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b',runtimeCoreSHA256=base['coreSHA256'],runtimeModuleSHA256=base['moduleSHA256'],
 sourceFile='fixtures/rc33-er-cases/four-table-unbroken-control.mmd',sourceSHA256=base['inputs']['chromium-9']['sourceSHA256'],
 inputSource=base['inputs']['chromium-9']['request']['source'],runtimeSourcesUnchanged=True,
 initialReceiptSHA256=sha256((W/'initial/results.json').read_bytes()).hexdigest(),
 boundaryReceiptSHA256=sha256((W/'initial/ink-boundary-and-clearance.json').read_bytes()).hexdigest(),
 sidePortReceiptSHA256=sha256((W/'side-port-results.json').read_bytes()).hexdigest(),cases=rows,
 negativeControls={k:dict(correctlyRejected=v['correctlyRejected'],mutation=v['mutation'],svgFile=v['svgFile'],svgSHA256=v['svgSHA256'],
  maximumGapDelta=v['portComparison']['maximumGapDelta'],maskComparisonPassed=v['maskComparison']['passed']) for k,v in ports['negativeControls'].items()},
 scopeNotes=['The original Chromium 9 pt strict ink failure remains a failure.',
 'Boundary-aware observations explain rounding; they do not change any production or accepted receipt rule.',
 '11 and 12 pt overflow bounds apply only to this fixed placement and band policy.',
 'The manuscript and indivisible word differ from the three-table example; table-count comparisons are not valid.'])
precision=W/'precision/results.json'
if precision.exists():
 d=json.loads(precision.read_text())
 result['coordinateConstruction']=dict(receiptSHA256=sha256(precision.read_bytes()).hexdigest(),threeTableAdapterGuard=d['threeTableAdapterGuard'],cases={})
 for k,v in d['cases'].items():
  if 'error' in v:
   result['coordinateConstruction']['cases'][k]=dict(passed=False,error=v['error'],throughWidthExtra=v['throughWidthExtra'])
   continue
  ledger_width=next(table['width'] for table in v['tables'] if table['name']=='LEDGER')
  baseline_width=next(table['width'] for table in d['cases']['measured-ports']['tables'] if table['name']=='LEDGER')
  applied=abs((ledger_width-baseline_width)-v['throughWidthExtra'])<1e-9
  result['coordinateConstruction']['cases'][k]=dict(passed=v['passed'],requestedWidthPhaseApplied=applied,actualWidthExtra=ledger_width-baseline_width,
   experimentOutcome='measured-port raw ink restored' if v['throughWidthExtra']==0 else 'width request clamped by existing 160-unit shaper cap; phase not exercised',failedChecks=[name for name,ok in v['checks'].items() if not ok],
   exactRawInk=v['checks']['exactOwnMarkerInk'],exactRawSampleSets=v['checks']['exactRawVisibleAndMaskedSampleSets'],
   maximumMarkerLocalClipDelta=v['boundaryComparison']['maxMaskClipDelta'],sourcePortMaximumDelta=v['portComparison']['maximumGapDelta'],
   throughWidthExtra=v['throughWidthExtra'],physical=v['physical'],svgFile='precision/'+v['svgFile'],svgSHA256=v['svgSHA256'],
   pngFile='precision/'+v['pngFile'],pngSHA256=v['pngSHA256'])
else:result['coordinateConstruction']=dict(status='Prepared; browser execution pending the production focus gate',offlineFile='float32-construction.json')
(W/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
