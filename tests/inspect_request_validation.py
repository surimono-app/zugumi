"""Check public request validation before provider work in the built bundle."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer


CHECK = r"""async () => {
  const source='sequenceDiagram\nparticipant Client\nparticipant Server\nClient->>Server: Valid request';
  const events=[];
  const unhandled=[];
  const recordUnhandled=event=>unhandled.push(String(event.reason));
  addEventListener('unhandledrejection',recordUnhandled);
  const provider={
    ...mermaid,
    initialize(config){events.push('initialize');return mermaid.initialize(config);},
    async parse(value){events.push('parse');return mermaid.parse(value);},
    async render(...args){events.push('render');return mermaid.render(...args);},
  };
  const controls=[];
  const reject=async (id,entry,options,code,path)=>{
    events.length=0;
    const result=await Zugumi[entry]({source,mermaid:provider,availableFonts:['Noto Sans CJK JP'],...options});
    await new Promise(resolve=>setTimeout(resolve,0));
    if(result.ok || result.svg || result.diagnostics.length!==1 ||
       result.diagnostics[0].code!==code || result.diagnostics[0].path!==path || events.length)
      throw Error(id+': '+JSON.stringify({result,events}));
    if(entry==='renderDiagram' && result.source!==source) throw Error(id+': original source changed');
    controls.push({id,entry,code,path,providerCalls:0,passed:true});
  };
  for(const [id,signal] of [['null',null],['boolean',true],['missing-methods',{aborted:false}]])
    await reject('native-signal-'+id,'renderStandardDiagram',{signal},'request.invalid','signal');
  await reject('main-signal','renderDiagram',{signal:{aborted:false}},'request.invalid','signal');
  for(const [id,minFontSizePt] of [['nan',NaN],['infinity',Infinity],['low',6.99],['high',12.01],['string','8']])
    await reject('native-floor-'+id,'renderStandardDiagram',{minFontSizePt},'request.invalid','minFontSizePt');
  for(const key of ['additionalFonts','fallbacks','allowThemeDifferences'])
    await reject('sparse-'+key,'renderDiagram',{mode:'view',[key]:Array(1)},'request.invalid',key);
  await reject('sparse-inventory','renderDiagram',{availableFonts:Array(1)},'font.inventory','availableFonts');
  const missing=Object.assign(Array(2),{0:'mermaid',description:'not an engine'});
  await reject('sparse-extra-property','renderDiagram',{mode:'view',fallbacks:missing},'request.invalid','fallbacks');
  for(const key of ['additionalFonts','fallbacks','allowThemeDifferences','availableFonts']){
    const values=['unreadable'];
    Object.defineProperty(values,0,{get(){throw Error('Host array value is unavailable');}});
    await reject('unreadable-'+key,'renderDiagram',{[key]:values},
      key==='availableFonts'?'font.inventory':'request.invalid',key);
  }
  for(const entry of ['renderDiagram','renderStandardDiagram'])
    await reject('registration-'+entry,entry,{signal:{aborted:false,
      addEventListener(){throw Error('Host listener registration failed');},removeEventListener(){}}},
      'request.invalid','signal');
  const accepted=[];
  const frame=document.createElement('iframe');
  frame.src='about:blank';
  document.body.append(frame);
  const success=async(id,entry,paper,options)=>{
    events.length=0;
    const request={source,mermaid:provider,fontFamily:'Noto Sans CJK JP',
      paper:Zugumi.paperPreset(paper),minFontSizePt:8.25,
      availableFonts:['Noto Sans CJK JP'],additionalFonts:[],fallbacks:[],allowThemeDifferences:[],...options};
    let sourceReads=0;
    Object.defineProperty(request,'source',{get(){
      if(++sourceReads>1) throw Error('The host manuscript was read again');
      return source;
    }});
    const result=await Zugumi[entry](request);
    if(sourceReads!==1) throw Error('Expected one manuscript read');
    if(!result.ok || !events.includes('render')) throw Error(id+': valid recovery failed: '+JSON.stringify(result));
    const svg=new DOMParser().parseFromString(result.svg,'image/svg+xml');
    if(svg.querySelector('parsererror') || !svg.documentElement.textContent.includes('Valid request') ||
       svg.querySelectorAll('.messageLine0,.messageLine1').length!==1)
      throw Error(id+': valid recovery changed the message');
    if(entry==='renderDiagram' && result.source!==source) throw Error(id+': original source changed');
    const row={id,entry,paper,sourceReads,providerCalls:events.length,passed:true,svg:result.svg};
    accepted.push(row);
    return row;
  };
  for(const paper of ['A4','A5']){
    for(const entry of ['renderStandardDiagram','renderDiagram']){
      const controller=paper==='A5'?new frame.contentWindow.AbortController():new AbortController();
      if(paper==='A5' && controller.signal instanceof AbortSignal) throw Error('Expected a different signal realm');
      const row=await success(entry+'-'+paper,entry,paper,{signal:controller.signal});
      row.signalRealm=paper==='A5'?'iframe':'host';
    }
  }
  frame.remove();
  const reads={},arrayOptions={};
  let copyCalls=0;
  for(const [key,first] of [['additionalFonts','Noto Sans CJK JP'],['fallbacks','mermaid'],
      ['allowThemeDifferences','groupHeader'],['availableFonts','Noto Sans CJK JP']]){
    reads[key]=0;
    const values=[first];
    Object.defineProperty(values,0,{get(){return ++reads[key]===1?first:Symbol('Changed host value');}});
    values.slice=()=>{copyCalls++;throw Error('Host copy method must not run');};
    arrayOptions[key]=values;
  }
  const snapshot=await success('snapshot-arrays-A5','renderDiagram','A5',arrayOptions);
  if(Object.values(reads).some(count=>count!==1) || copyCalls) throw Error('Array values were not captured once');
  Object.assign(snapshot,{arrayReads:reads,copyMethodCalls:copyCalls});
  for(const entry of ['renderStandardDiagram','renderDiagram']){
    let removals=0;
    const controller=new AbortController();
    const signal={get aborted(){return controller.signal.aborted;},
      addEventListener(...args){controller.signal.addEventListener(...args);},
      removeEventListener(){removals++;throw Error('Host listener cleanup failed');}};
    const row=await success('cleanup-'+entry+'-A5',entry,'A5',{signal});
    if(!removals) throw Error('Expected listener cleanup');
    row.cleanupAttempts=removals;
  }
  await new Promise(resolve=>setTimeout(resolve,10));
  removeEventListener('unhandledrejection',recordUnhandled);
  if(unhandled.length) throw Error('Unhandled listener cleanup: '+JSON.stringify(unhandled));
  return {version:Zugumi.version,source,controls,accepted,unhandledRejections:unhandled};
}"""


def inspect(browser, output, dist, strict=False):
    if output.exists():
        raise ValueError("Use a fresh output directory to preserve earlier receipts")
    output.mkdir(parents=True)
    core = dist / "zugumi.js"
    core_hash = sha256(core.read_bytes()).hexdigest()
    errors = []
    with browser_session(engine=browser, strict=strict) as (context, environment, network):
        with clean_consumer(context, dist=dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: errors.append(str(error)))
            record = page.evaluate(CHECK)
        assert not errors, errors
        assert not network, network
    assert core_hash == sha256(core.read_bytes()).hexdigest(), "The tested bundle changed"
    for control in record["accepted"]:
        svg = control.pop("svg")
        filename = control["id"] + ".svg"
        (output / filename).write_text(svg)
        control.update(svg=filename, svgSHA256=sha256(svg.encode()).hexdigest())
    receipt = {
        "kind": "request-validation",
        "passed": True,
        "coreSHA256": core_hash,
        "producerSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "environment": environment,
        "pageErrors": errors,
        "externalRequests": network,
        **record,
    }
    (output / f"request-validation-{browser}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"browser": browser, "passed": True, "rejections": len(record["controls"]),
                      "recoveryRenders": len(record["accepted"]), "coreSHA256": core_hash}))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    inspect(args.browser, args.output, args.dist, args.strict_environment)
