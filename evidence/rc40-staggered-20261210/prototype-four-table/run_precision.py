"""Two short Chromium-only trials; preserve the original strict ink comparison."""
from pathlib import Path
from hashlib import sha256
import json,sys
from urllib.parse import unquote,urlparse
ROOT=Path('/tmp/zugumi-er-20261210');WORK=Path('/tmp/zugumi-four-staggered-exploration-20261210')
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests'),str(WORK)]
from browser_env import browser_session,clean_consumer
from inspect_er_four_table_fit import PADDING,BRANCH_ROUTES
from inspect_er_paper_fit import TABLES,actual_floor,cell_issues,semantic_tables,same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import TEXT_FLOORS
from run_exploration import marker_identity,exact_own_ink
from analyze_ink import compare_parts,clearance
from verify_ports import compare_ports
AUDIT=(WORK/'geometry-audit.js').read_text();PAINT=(WORK/'paint-audit.js').read_text()
BOUNDARY=(WORK/'paint-boundary-audit.js').read_text();PORTS=(WORK/'port-audit.js').read_text()

def digest(p):return sha256(p.read_bytes()).hexdigest()
def run():
 out=WORK/'precision';out.mkdir(exist_ok=False)
 data=json.loads((WORK/'initial/results.json').read_text());inp=data['inputs']['chromium-9']
 drawing=(WORK/'initial'/inp['svgFile']).read_text();source=inp['request']['source'];rows={}
 with browser_session(engine='chromium',strict=True) as(context,env,network):
  with clean_consumer(context,dist=ROOT/'dist',with_beautiful=False) as page:
   for name in ['four-staggered-precision.js','three-table-guard-probe.js']:
    p=WORK/name;local=Path(unquote(urlparse(page.url).path)).parent/name;local.write_bytes(p.read_bytes());page.add_script_tag(url=local.as_uri())
   original_visibility=page.evaluate(PROBE,drawing);original_tables=page.evaluate(TABLES);original_paint=page.evaluate(PAINT,drawing)
   original_boundary=page.evaluate(BOUNDARY,drawing);original_ports=page.evaluate(PORTS,drawing)
   guard=page.evaluate('''({drawing,source})=>{document.body.innerHTML=drawing;const svg=document.querySelector('svg'),serialize=()=>new XMLSerializer().serializeToString(svg),before=serialize();const accepted=ZugumiErStaggeredBranchProbe(svg,Zugumi.paperPreset('A5'),source);return {accepted,unchanged:before===serialize(),before,after:serialize()}}''',dict(drawing=drawing,source=source))
   guard['beforeSHA256']=sha256(guard.pop('before').encode()).hexdigest();guard['afterSHA256']=sha256(guard.pop('after').encode()).hexdigest()
   assert not guard['accepted'] and guard['unchanged']
   for name,extra in [('measured-ports',0),('measured-ports-width-phase',3.0517578125e-5)]:
    try:
     row=page.evaluate('prototypeFourStaggeredPrecision',dict(drawing=drawing,source=source,bodyPt=9,preservePaintedThroughPorts=True,throughWidthExtra=extra))
    except Exception as error:
     rows[name]=dict(passed=False,error=str(error),checks={'rendered':False},throughWidthExtra=extra)
     print(json.dumps(dict(case=name,passed=False,error=str(error))),flush=True)
     continue
    svg=row.pop('svg');row.pop('original');path=out/(name+'.svg');path.write_text(svg)
    row['tablesObservation']=page.evaluate(TABLES);row['padding']=page.evaluate(PADDING);row['branchRoutes']=page.evaluate(BRANCH_ROUTES)
    row['geometry']=page.evaluate(AUDIT);row['textFloors']=page.evaluate(TEXT_FLOORS);row['visibility']=page.evaluate(PROBE,svg)
    row['paintAudit']=page.evaluate(PAINT,svg);row['boundaryAudit']=page.evaluate(BOUNDARY,svg);row['ports']=page.evaluate(PORTS,svg)
    row['boundaryComparison']=compare_parts(original_boundary,row['boundaryAudit']);row['portComparison']=compare_ports(original_ports,row['ports']);row['clearance']=clearance(row)
    rawsets=lambda audit:[(p['edge'],p['side'],p['part'],p['visibleSamples'],p['ownOccludedSamples']) for p in audit['parts']]
    checks=dict(sourceIdentity=row['identity'],sourceOwnership=semantic_tables(original_tables)==semantic_tables(row['tablesObservation']),
     markerIdentityAndPaint=same_geometry(marker_identity(original_visibility),marker_identity(row['visibility'])),
     exactOwnMarkerInk=exact_own_ink(original_paint)==exact_own_ink(row['paintAudit']),exactRawVisibleAndMaskedSampleSets=rawsets(original_boundary)==rawsets(row['boundaryAudit']),
     actualBodyFloor=abs(actual_floor(row['tablesObservation'])-9)<.01,paperFit=row['fits'],cellGeometry=not cell_issues(row['tablesObservation']),
     gutters=row['padding']['complete'] and min(row['padding']['minimumClearancePt'].values())>=1.98 and min(row['padding']['minimumTitleClearancePt'].values())>=1.98,
     routes=not row['branchRoutes']['crossings'] and row['branchRoutes']['horizontalTangents'] and not row['geometry']['traversals'] and not row['geometry']['tableContacts'],
     captionVisibility=not row['visibility']['captionConflicts'] and not row['visibility']['unknown'] and row['visibility']['labelsMapped'],
     visibleMarkerInk=all(row['paintAudit'][field]==0 for field in ['visibleTextContacts','visibleOtherRouteContacts','visibleOtherMarkerContacts','outsideViewBox']),
     sourceSidePorts=row['portComparison']['passed'],allInkClearance=row['clearance']['allAtLeast2Pt'])
    with context.new_page() as saved:
     saved.goto(path.as_uri());saved.evaluate('document.fonts.ready')
     row['reopenedGeometry']=saved.evaluate(AUDIT);row['reopenedPadding']=saved.evaluate(PADDING)
     checks['reopenedGeometry']=same_geometry(row['geometry'],row['reopenedGeometry']) and same_geometry(row['padding'],row['reopenedPadding'])
     image=out/(name+'.png');saved.locator('svg').screenshot(path=str(image))
    row.update(checks=checks,passed=all(checks.values()),svgFile=path.name,svgSHA256=digest(path),pngFile=image.name,pngSHA256=digest(image))
    rows[name]=row
    print(json.dumps(dict(case=name,passed=row['passed'],failures=[k for k,v in checks.items() if not v],physical=row['physical'],
     exactRawInk=checks['exactOwnMarkerInk'],exactRawSampleSets=checks['exactRawVisibleAndMaskedSampleSets'],
     maxMaskClipDelta=row['boundaryComparison']['maxMaskClipDelta'],sidePortMaximumDelta=row['portComparison']['maximumGapDelta'])),flush=True)
  assert not network
 receipt=dict(kind='experimental-four-band-coordinate-construction',completeAcceptance=False,productionPolicyChanged=False,
  sourceCommit='2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b',coreSHA256=digest(ROOT/'dist/zugumi.js'),
  inputFile='initial/'+inp['svgFile'],inputSHA256=inp['svgSHA256'],sourceFile=inp['sourceFile'],sourceSHA256=inp['sourceSHA256'],
  probeSHA256=digest(WORK/'four-staggered-precision.ts'),compiledProbeSHA256=digest(WORK/'four-staggered-precision.js'),
  guardProbeSHA256=digest(WORK/'three-table-guard-probe.js'),driverSHA256=digest(Path(__file__)),environment=env,
  originalPaint=original_paint,originalBoundary=original_boundary,originalPorts=original_ports,threeTableAdapterGuard=guard,cases=rows)
 (out/'results.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':run()
