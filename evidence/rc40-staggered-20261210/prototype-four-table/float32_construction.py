"""Offline Float32 representability; this is not a browser acceptance check."""
from pathlib import Path
from hashlib import sha256
import json,struct
w=Path(__file__).resolve().parent
r=json.loads((w/'side-port-results.json').read_text())['cases']['chromium-9-ordinary'];a=r['after'];b=r['before']
node=next(n for n in a['nodes'] if n['name']=='LEDGER');center=(node['left']+node['right'])/2;half=(node['right']-node['left'])/2
source={p['side']:p['gap'] for e in b['paths'] for p in e['ports'] if p['owner']=='LEDGER'}
f32=lambda x:struct.unpack('f',struct.pack('f',x))[0]
bits=struct.unpack('I',struct.pack('f',half))[0]
rows=[]
for offset in range(-4,5):
 h=struct.unpack('f',struct.pack('I',bits+offset))[0];left=center-h;right=center+h
 start=f32(right+source['start']);end=f32(left-source['end'])
 row=dict(halfWidthUlpOffset=offset,halfWidth=h,widthExtra=(h-half)*2,center=center,left=left,right=right,
  startX=start,endX=end,startGap=start-right,endGap=left-end,startGapDelta=start-right-source['start'],endGapDelta=left-end-source['end'])
 row['simultaneouslyExact']=row['startGapDelta']==row['endGapDelta']==0
 row['withinDoubleArithmeticRoundoff']=max(abs(row['startGapDelta']),abs(row['endGapDelta']))<=1e-12
 rows.append(row)
out=dict(kind='offline-float32-side-port-construction',sourceCase='chromium-9-ordinary',
 inputReceiptSHA256=sha256((w/'side-port-results.json').read_bytes()).hexdigest(),driverSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
 sourceGaps=source,nominalHalfWidth=half,nominalCenter=center,
 assumptions=['Native path coordinates round to Float32','Table transforms retain the recorded center','Bounds combine the center and local half width before comparison'],
 browserAcceptance=False,candidates=rows)
(w/'float32-construction.json').write_text(json.dumps(out,indent=2)+'\n')
