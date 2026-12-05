"""Audit opt-in native orientation on branched graphs, including painted routes."""
import argparse, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_native_orientation import MEASURE as BASE

MEASURE = 'async args=>{const base=await ('+BASE+''')(args);
 if(!base.ok)return base;
 const svg=document.querySelector('svg');
 const nodes=[...svg.querySelectorAll('g.node')].map((n,i)=>{
  const shapes=[...n.querySelectorAll(':scope > .label-container,:scope > rect,:scope > circle,:scope > ellipse,:scope > polygon,:scope > path')];
  const rects=shapes.map(s=>s.getBoundingClientRect()).sort((a,b)=>b.width*b.height-a.width*a.height);
  const b=rects[0]||n.getBoundingClientRect();
  return {id:i,name:(n.textContent||('anonymous-'+i)).replace(/\\s+/gu,''),x:b.x,y:b.y,width:b.width,height:b.height};
 }).filter(n=>n.width>0&&n.height>0);
 const distance=(p,b)=>Math.hypot(Math.max(b.x-p.x,0,p.x-b.x-b.width),Math.max(b.y-p.y,0,p.y-b.y-b.height));
 const endpoint=p=>nodes.map(n=>({id:n.id,d:distance(p,n)})).sort((a,b)=>a.d-b.d)[0];
 const edges=[...svg.querySelectorAll('path[data-edge="true"]')].map((p,i)=>{
  const m=p.getScreenCTM(),total=p.getTotalLength(),count=Math.min(256,Math.max(1,Math.ceil(total/4)));
  const points=Array.from({length:count+1},(_,k)=>p.getPointAtLength(total*k/count).matrixTransform(m));
  const a=endpoint(points[0]),b=endpoint(points.at(-1));
  return {id:p.getAttribute('data-id')||String(i),points,ends:[a,b].filter(e=>e&&e.d<36).map(e=>e.id)};
 });
 const intersects=(a,b,c,d)=>{
  if(Math.max(a.x,b.x)+.1<Math.min(c.x,d.x)||Math.max(c.x,d.x)+.1<Math.min(a.x,b.x)||Math.max(a.y,b.y)+.1<Math.min(c.y,d.y)||Math.max(c.y,d.y)+.1<Math.min(a.y,b.y))return false;
  const rx=b.x-a.x,ry=b.y-a.y,sx=d.x-c.x,sy=d.y-c.y,den=rx*sy-ry*sx;
  if(Math.abs(den)<.0001)return false;
  const t=((c.x-a.x)*sy-(c.y-a.y)*sx)/den,u=((c.x-a.x)*ry-(c.y-a.y)*rx)/den;
  return t>=-.00001&&t<=1.00001&&u>=-.00001&&u<=1.00001;
 };
 if(!intersects({x:0,y:0},{x:4,y:4},{x:4,y:0},{x:0,y:4})||!intersects({x:0,y:0},{x:2,y:2},{x:2,y:0},{x:2,y:4})||intersects({x:0,y:0},{x:4,y:0},{x:0,y:1},{x:4,y:1}))throw Error('route audit calibration');
 const inside=(p,n)=>p.x>n.x+3&&p.x<n.x+n.width-3&&p.y>n.y+3&&p.y<n.y+n.height-3;
 const crossingPairs=[],nodeTraversals=[];
 for(let i=0;i<edges.length;i++){
  const a=edges[i];
  for(const n of nodes)if(!a.ends.includes(n.id)&&a.points.some(p=>inside(p,n)))nodeTraversals.push({edge:a.id,node:n.name});
  for(let j=i+1;j<edges.length;j++){
   const b=edges[j];if(a.ends.some(e=>b.ends.includes(e)))continue;
   let cross=false;
   for(let x=1;x<a.points.length&&!cross;x++)for(let y=1;y<b.points.length;y++)if(intersects(a.points[x-1],a.points[x],b.points[y-1],b.points[y])){cross=true;break;}
   if(cross)crossingPairs.push([a.id,b.id]);
  }
 }
 return {...base,routes:{nodeCount:nodes.length,edgeCount:edges.length,crossingPairs,nodeTraversals,
  endpoints:edges.map(e=>({id:e.id,nodes:e.ends.map(id=>nodes.find(n=>n.id===id).name).sort()})).sort((a,b)=>a.id.localeCompare(b.id))}};
}'''

def sources():
    result = {}
    result['class-diamond'] = '''classDiagram
direction LR
class ApplicationCoordinator
class AuthorizationService
class InventoryService
class DecisionRepository
class ReservationRepository
class EventPublisher
ApplicationCoordinator --> AuthorizationService : authorizes
ApplicationCoordinator --> InventoryService : reserves
AuthorizationService --> DecisionRepository : writes
InventoryService --> ReservationRepository : stores
DecisionRepository --> EventPublisher : publishes
ReservationRepository --> EventPublisher : publishes
'''
    result['class-ports'] = '''classDiagram
direction LR
class CheckoutController
class BillingJob
class PaymentApplication
class PaymentGateway {
 <<interface>>
 +authorize(amount) Result
}
class PurchaseRepository {
 <<interface>>
 +findByIdentifier(reference) Purchase
}
class StripePaymentAdapter
class SqlPurchaseAdapter
CheckoutController --> PaymentApplication
BillingJob --> PaymentApplication
PaymentApplication ..> PaymentGateway
PaymentApplication ..> PurchaseRepository
PaymentGateway <|.. StripePaymentAdapter
PurchaseRepository <|.. SqlPurchaseAdapter
'''
    result['class-fanouts'] = '''classDiagram
direction RL
class RequestDispatcher
class RequestValidator
class RequestNormalizer
class RequestEnricher
class CachedPolicyRepository
class RemoteIdentityGateway
RequestDispatcher --> RequestValidator
RequestDispatcher --> RequestNormalizer
RequestDispatcher --> RequestEnricher
RequestValidator --> CachedPolicyRepository
RequestNormalizer --> RemoteIdentityGateway
RequestEnricher --> CachedPolicyRepository
RequestEnricher --> RemoteIdentityGateway
'''
    result['er-commerce'] = '''erDiagram
direction LR
CUSTOMER ||--o{ PURCHASE : places
CUSTOMER ||--o{ ADDRESS : registers
PURCHASE ||--|{ PURCHASE_LINE : contains
PURCHASE ||--o{ PAYMENT : receives
PRODUCT ||--o{ PURCHASE_LINE : references
SUPPLIER ||--o{ PRODUCT : supplies
CUSTOMER { string customerIdentifier PK }
PURCHASE { string purchaseIdentifier PK }
PURCHASE_LINE { string purchaseLineIdentifier PK }
ADDRESS { string shippingAddressIdentifier PK }
PAYMENT { string paymentTransactionIdentifier PK }
PRODUCT { string productCatalogIdentifier PK }
SUPPLIER { string supplierOrganizationIdentifier PK }
'''
    result['er-linktable'] = '''erDiagram
direction LR
PERSON ||--o{ PROJECT_MEMBERSHIP : participates
PROJECT ||--o{ PROJECT_MEMBERSHIP : includes
ORGANIZATION ||--o{ PERSON : employs
ORGANIZATION ||--o{ PROJECT : manages
ROLE ||--o{ PROJECT_MEMBERSHIP : defines
PERSON { string personAccountIdentifier PK }
PROJECT { string projectReferenceIdentifier PK }
PROJECT_MEMBERSHIP { string projectMembershipIdentifier PK }
ORGANIZATION { string organizationIdentifier PK }
ROLE { string permissionRoleIdentifier PK }
'''
    for name in ('state-review-lr-preserve','state-inventory-rl-preserve','state-nested-orientation'):
        result[name]=(ROOT/'fixtures/paper-cases'/f'{name}.mmd').read_text()
    return result

def run(a):
    a.output.mkdir(parents=True,exist_ok=True)
    core_hash=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest()
    records={}
    with browser_session(engine=a.browser,strict=True) as (ctx,env,network):
        with clean_consumer(ctx,dist=a.dist,with_beautiful=False) as page:
            page.set_viewport_size({'width':1400,'height':1000})
            for name,source in sources().items():
                records[name]={}
                for policy in ('preserve','auto'):
                    row=page.evaluate(MEASURE,dict(source=source,paper='A5',orientation=policy))
                    assert row['ok'],(name,policy,row)
                    svg=row.pop('svg');records[name][policy]=row
                    (a.output/f'{name}-{policy}-{a.browser}.svg').write_text(svg)
                    page.locator('svg').screenshot(path=str(a.output/f'{name}-{policy}-{a.browser}.png'))
                before,after=records[name]['preserve'],records[name]['auto']
                assert before['text']==after['text'],(name,'text')
                assert before['edges']==after['edges'],(name,'relations')
                assert before['routes']['endpoints']==after['routes']['endpoints'],(name,'geometric endpoints')
                assert after['sourcePreserved'] and not after['broken'],(name,'source/marker')
                records[name]['crossingDelta']=len(after['routes']['crossingPairs'])-len(before['routes']['crossingPairs'])
                records[name]['traversalDelta']=len(after['routes']['nodeTraversals'])-len(before['routes']['nodeTraversals'])
                assert records[name]['crossingDelta']<=0 and records[name]['traversalDelta']<=0,(name,'route interference increased')
                print(name,after['native'].get('selectedDirection'),records[name]['crossingDelta'],records[name]['traversalDelta'],flush=True)
        assert not network
        assert core_hash==hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(), 'core changed during the audit'
        write_json(a.output/f'orientation-routes-{a.browser}.json',{'browser':env[a.browser],'environment':env,'coreSHA256':core_hash,'cases':records,'externalRequests':network})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/routes');run(p.parse_args())
