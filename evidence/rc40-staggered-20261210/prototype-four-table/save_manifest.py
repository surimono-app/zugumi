"""Select a small reproducible research set, separate from release packages."""
from pathlib import Path
from hashlib import sha256
import gzip,json
W=Path(__file__).resolve().parent
roles={}
def add(role,paths):
 for name in paths:roles[name]=role
add('design-and-summary',['NEXT-IMPLEMENTATION.md','summary.json','float32-construction.json'])
add('original-input-svg',[f'initial/{engine}-{floor}-input.svg' for engine in ['chromium','webkit'] for floor in [9,10]])
add('candidate-svg',[f'initial/{engine}-{floor}-ordinary.svg' for engine in ['chromium','webkit'] for floor in [9,10]])
add('inspected-representative-image',['initial/chromium-10-ordinary.png','initial/webkit-9-ordinary.png'])
add('reproduction-source',['four-staggered.ts','four-staggered.js','run_exploration.py','geometry-audit.js','paint-audit.js',
 'paint-boundary-audit.js','analyze_ink.py','port-audit.js','verify_ports.py','float32_construction.py','build_summary.py','save_manifest.py','LICENSE'])
ports=json.loads((W/'side-port-results.json').read_text())
add('negative-port-mutation-svg',[row['svgFile'] for row in ports['negativeControls'].values()])
raw=['initial/results.json','initial/ink-boundary-and-clearance.json','side-port-results.json']
if (W/'precision/results.json').exists():
 raw.append('precision/results.json')
 add('coordinate-construction-source',['four-staggered-precision.ts','four-staggered-precision.js','run_precision.py','three-table-guard-probe.js'])
 add('coordinate-construction-svg',['precision/measured-ports.svg'])
 add('coordinate-construction-image',['precision/measured-ports.png'])
for name in raw:
 p=W/name;compressed=W/(name+'.gz');compressed.write_bytes(gzip.compress(p.read_bytes(),mtime=0));roles[name+'.gz']='complete-compressed-observations'
rows=[]
for name,role in roles.items():
 p=W/name
 if not p.exists() and role in ['coordinate-construction-svg','coordinate-construction-image']:
  continue
 r=dict(path=name,role=role,bytes=p.stat().st_size,sha256=sha256(p.read_bytes()).hexdigest())
 if name.endswith('.json.gz'):
  uncompressed=p.read_bytes();r['uncompressedSHA256']=sha256(gzip.decompress(uncompressed)).hexdigest();r['restorePath']=name[:-3]
 rows.append(r)
result=dict(kind='selected-experimental-handoff-files',releasePackage=False,productionPolicyChanged=False,
 totalBytes=sum(row['bytes'] for row in rows),files=rows,
 note='Compressed JSON preserves all raw observations. Decompress to restorePath before running observers that read those files. The original strict failure remains present.')
(W/'save-manifest.json').write_text(json.dumps(result,indent=2)+'\n')
print(len(rows),result['totalBytes'])
