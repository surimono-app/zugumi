"""Observe a nonproduction four-band continuation on fresh public SVG inputs."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import unquote,urlparse

ROOT=Path('/tmp/zugumi-er-20261210')
WORK=Path('/tmp/zugumi-four-staggered-exploration-20261210')
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests')]
from browser_env import browser_session,clean_consumer
from inspect_er_cell_padding import MEASURE
from inspect_er_four_table_fit import PADDING,BRANCH_ROUTES
from inspect_er_paper_fit import TABLES,actual_floor,cell_issues,semantic_tables,same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import TEXT_FLOORS
AUDIT=(WORK/'geometry-audit.js').read_text();PAINT=(WORK/'paint-audit.js').read_text()
TARGET='fixtures/rc33-er-cases/four-table-unbroken-control.mmd'

def digest(p):return sha256(p.read_bytes()).hexdigest()
def marker_identity(row):
 return [{k:m[k] for k in ('edgeId','side','markerClass','definition','units','refX','refY','angle')}|
  {'paints':[p['paint'] for p in m['parts']]} for m in row['markers']]

def exact_own_ink(row):
 return [(p['edge'],p['side'],p['part'],p['samples'],p['visible'],p['occludedByNode'],p['occludedByOtherShape']) for p in row['parts']]

def run():
 out=WORK/'initial';out.mkdir(exist_ok=True)
 source=(ROOT/TARGET).read_text();rows={};inputs={};errors=[]
 for engine in ['chromium','webkit']:
  with browser_session(engine=engine,strict=True) as(context,env,network):
   with clean_consumer(context,dist=ROOT/'dist',with_beautiful=False) as page:
    page.on('pageerror',lambda err:errors.append(str(err)))
    local=Path(unquote(urlparse(page.url).path)).parent/'four-staggered.js';local.write_bytes((WORK/'four-staggered.js').read_bytes())
    page.add_script_tag(url=local.as_uri())
    for body in [9,10,11,12]:
     request=dict(source=source,paper='A5',fit='fixed' if body==9 else 'auto',orientation='preserve',minFontSizePt=body)
     public=page.evaluate(MEASURE,request);drawing=public.pop('svg')
     assert public['ok'] and public['sourcePreserved']
     input_path=out/f'{engine}-{body}-input.svg';input_path.write_text(drawing)
     original_visibility=page.evaluate(PROBE,drawing);original_tables=page.evaluate(TABLES);original_paint=page.evaluate(PAINT,drawing)
     inputs[f'{engine}-{body}']=dict(request=request,public=public,sourceFile=TARGET,sourceSHA256=sha256(source.encode()).hexdigest(),
      svgFile=input_path.name,svgSHA256=digest(input_path),tables=original_tables,visibility=original_visibility,paintAudit=original_paint)
     for profile,changes in [('ordinary',{})]:
      key=f'{engine}-{body}-{profile}'
      row=page.evaluate('prototypeFourStaggered',dict(drawing=drawing,source=source,bodyPt=body,**changes))
      original=row.pop('original');svg=row.pop('svg')
      path=out/f'{key}.svg';path.write_text(svg)
      normalized=out/f'{key}-normalized-input.svg';normalized.write_text(original)
      row.update(inputKey=f'{engine}-{body}',environment=env,sourceFile=TARGET,sourceSHA256=sha256(source.encode()).hexdigest())
      row['tablesObservation']=page.evaluate(TABLES);row['padding']=page.evaluate(PADDING)
      row['textFloors']=page.evaluate(TEXT_FLOORS);row['branchRoutes']=page.evaluate(BRANCH_ROUTES)
      row['geometry']=page.evaluate(AUDIT);row['visibility']=page.evaluate(PROBE,svg);row['paintAudit']=page.evaluate(PAINT,svg)
      checks=dict(sourceIdentity=row['identity'],sourceOwnership=semantic_tables(original_tables)==semantic_tables(row['tablesObservation']),
       markerIdentityAndPaint=same_geometry(marker_identity(original_visibility),marker_identity(row['visibility'])),
       exactOwnMarkerInk=exact_own_ink(original_paint)==exact_own_ink(row['paintAudit']),
       actualBodyFloor=abs(actual_floor(row['tablesObservation'])-body)<.01,
       completePhysicalGutters=row['padding']['complete'] and min(row['padding']['minimumClearancePt'].values())>=1.98 and min(row['padding']['minimumTitleClearancePt'].values())>=1.98,
       cellOwnershipAndSeparation=not cell_issues(row['tablesObservation']),horizontalTangents=row['branchRoutes']['horizontalTangents'],
       routeCrossings=not row['branchRoutes']['crossings'],routeNodeContacts=not row['geometry']['traversals'],tableContacts=not row['geometry']['tableContacts'],
       visibility=not row['visibility']['unknown'] and row['visibility']['idsUnique'] and row['visibility']['labelsMapped'] and not row['visibility']['captionConflicts'] and row['visibility']['markerInkTextContacts']==0 and row['visibility']['opaqueOccludedInkSamples']==0,
       paperFit=row['fits'])
      for field in ['visibleTextContacts','visibleOtherRouteContacts','visibleOtherMarkerContacts','outsideViewBox']:
       checks[field]=row['paintAudit'][field]==0
      t={table['name']:table for table in row['geometry']['nodes']};cx=lambda name:(t[name]['left']+t[name]['right'])/2
      checks['centerLR']=cx('ACCOUNT')<min(cx('LEDGER'),cx('ARCHIVE')) and cx('REVIEW')>max(cx('LEDGER'),cx('ARCHIVE'))
      checks['leafOrder']=t['LEDGER']['bottom']<t['ARCHIVE']['top']
      order=row['plan']['order'];checks['disjointVerticalBands']=all(t[a]['bottom']<t[b]['top'] for a,b in zip(order,order[1:]))
      tables={table['name']:table for table in row['tablesObservation']['tables']}
      checks['wholeLongIdentifier']=tables['ACCOUNT']['rows'][1]['cells'][1]['lines']==['organizationidentifierwithoutanylegalwordboundary']
      row['centerAdvancesPt']={a+'->'+b:(cx(b)-cx(a))*.75*row['scale'] for a,b in [('ACCOUNT','LEDGER'),('ACCOUNT','ARCHIVE'),('LEDGER','REVIEW'),('ARCHIVE','REVIEW')]}
      with context.new_page() as saved:
       saved.goto(path.resolve().as_uri());saved.evaluate('document.fonts.ready')
       row['reopenedPadding']=saved.evaluate(PADDING);row['reopenedGeometry']=saved.evaluate(AUDIT);row['reopenedTables']=saved.evaluate(TABLES)
       row['reopenedTextFloors']=saved.evaluate(TEXT_FLOORS)
       checks['reopenedPhysicalGeometry']=all(same_geometry(row[a],row[b]) for a,b in [('padding','reopenedPadding'),('geometry','reopenedGeometry'),('tablesObservation','reopenedTables'),('textFloors','reopenedTextFloors')])
       image=out/f'{key}.png';saved.locator('svg').screenshot(path=str(image))
       reopened=saved.locator('svg').evaluate('(svg)=>new XMLSerializer().serializeToString(svg)')
      row['reopenedPaintAudit']=page.evaluate(PAINT,reopened)
      checks['reopenedPaint']=same_geometry(row['paintAudit'],row['reopenedPaintAudit'])
      row.update(checks=checks,passed=all(checks.values()),svgFile=path.name,svgSHA256=digest(path),normalizedInputFile=normalized.name,normalizedInputSHA256=digest(normalized),pngFile=image.name,pngSHA256=digest(image))
      rows[key]=row
      print(json.dumps({'case':key,'passed':row['passed'],'failures':[k for k,v in checks.items() if not v],
       'physical':row['physical'],'gutters':row['padding']['minimumClearancePt'],'centerAdvancesPt':row['centerAdvancesPt'],
       'contacts':row['geometry']['traversals'],'crossings':row['branchRoutes']['crossings'],'captionConflicts':row['visibility']['captionConflicts']},ensure_ascii=False),flush=True)
   assert not network
 result=dict(kind='experimental-four-band-continuation',completeAcceptance=False,productionPolicyChanged=False,
  coreSHA256=digest(ROOT/'dist/zugumi.js'),moduleSHA256=digest(ROOT/'dist/index.js'),sourceSHA256={str(p.relative_to(ROOT)):digest(p) for p in (ROOT/'src').rglob('*.ts')},
  probeSHA256=digest(WORK/'four-staggered.ts'),compiledProbeSHA256=digest(WORK/'four-staggered.js'),driverSHA256=digest(Path(__file__)),
  geometryAuditSHA256=digest(WORK/'geometry-audit.js'),paintAuditSHA256=digest(WORK/'paint-audit.js'),inputs=inputs,cases=rows,pageErrors=errors)
 (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
 assert not errors

if __name__=='__main__':run()
