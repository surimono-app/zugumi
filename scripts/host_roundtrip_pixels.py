"""Compare the host's complete exported SVG with its actual strips reassembled."""

SCRIPT = r"""async ({saved,capture,region}) => {
  const ns = "http://www.w3.org/2000/svg";
  const canonical = new DOMParser().parseFromString(saved, "image/svg+xml").documentElement;
  const strips = [...document.querySelectorAll(".mermaid-block > svg")];
  const bounds = canonical.viewBox.baseVal;
  const scale = 2;
  const w = Math.ceil(bounds.width * scale), h = Math.ceil(bounds.height * scale);
  const cuts = strips.slice(1).map(s => (s.viewBox.baseVal.y - bounds.y) * h / bounds.height);
  const isSeam = Array.from({length: h}, (_, y) => cuts.some(cut => Math.abs(y+.5-cut)<2));
  function scene(parts) {
    const outer = document.createElementNS(ns, "svg");
    outer.setAttribute("width", w);
    outer.setAttribute("height", h);
    outer.setAttribute("viewBox", canonical.getAttribute("viewBox"));
    outer.setAttribute("preserveAspectRatio", "none");
    for (const part of parts) {
      const v = part.viewBox.baseVal;
      const inner = part.cloneNode(true);
      inner.removeAttribute('style');
      for(const key of ['x','y','width','height']) inner.setAttribute(key,v[key]);
      inner.setAttribute('overflow','hidden');
      outer.append(inner);
    }
    return new XMLSerializer().serializeToString(outer);
  }
  async function pixels(svg) {
    const url = URL.createObjectURL(new Blob([svg], {type:"image/svg+xml"}));
    try {
      const image = new Image(); image.src = url;
      await image.decode();
      const canvas = document.createElement("canvas");canvas.width=w;canvas.height=h;
      const ctx=canvas.getContext('2d',{willReadFrequently:true});
      ctx.fillStyle='white';ctx.fillRect(0,0,w,h);ctx.drawImage(image,0,0,w,h);
      return ctx.getImageData(0,0,w,h).data;
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  const unpruned = strips.map(strip => {
    const clone = canonical.cloneNode(true);
    clone.setAttribute("viewBox",strip.getAttribute("viewBox"));
    return clone;
  });
  const [reference,control,result]=await Promise.all([pixels(scene([canonical])),pixels(scene(unpruned)),pixels(scene(strips))]);
  const byRow = new Uint32Array(h);
  let pruneCount=0,pruneInk=0,pruneMax=0,pruneOutsideSeam=0;
  let different=0, exterior=0, seam=0, maxDelta=0, referenceInk=0, resultInk=0, darkInkChangedOutside=0;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const i=(y*w+x)*4;
    const delta=Math.max(Math.abs(reference[i]-result[i]),Math.abs(reference[i+1]-result[i+1]),Math.abs(reference[i+2]-result[i+2]));
    const pruning=Math.max(Math.abs(result[i]-control[i]),Math.abs(result[i+1]-control[i+1]),Math.abs(result[i+2]-control[i+2]));
    if(pruning){
      byRow[y]+=pruning;pruneCount++;pruneMax=Math.max(pruneMax,pruning);
      if(!isSeam[y])pruneOutsideSeam++;
      if((Math.min(result[i],result[i+1],result[i+2])<128)!==(Math.min(control[i],control[i+1],control[i+2])<128))pruneInk++;
    }
    const originalDark=Math.min(reference[i],reference[i+1],reference[i+2])<128;
    const actualDark=Math.min(result[i],result[i+1],result[i+2])<128;
    if(originalDark)referenceInk++;
    if(actualDark)resultInk++;
    if(delta){
      different++;
      if(isSeam[y])seam++;else {exterior++;if(originalDark!==actualDark)darkInkChangedOutside++;}
      maxDelta=Math.max(maxDelta,delta);
    }
  }
  let selected;
  if(capture){
    let row=0;for(let y=1;y<h;y++)if(byRow[y]>byRow[row])row=y;
    const rect=region??{x:Math.max(0,Math.floor(w/2)-94),y:Math.max(0,row-22),width:Math.min(188,w),height:46};
    function crop(bytes){
      const c=document.createElement("canvas");c.width=rect.width;c.height=rect.height;
      const ctx=c.getContext("2d");
      ctx.putImageData(new ImageData(bytes,w,h),-rect.x,-rect.y);
      return c.toDataURL("image/png").split(",")[1];
    }
    selected={region:rect,original:crop(reference),control:crop(control),actual:crop(result)};
  }
  return {selected,width:w,height:h,totalPixels:w*h,referenceInk,resultInk,different,exterior,seam,darkInkChangedOutside,maxDelta,pruneCount,pruneInk,pruneMax,pruneOutsideSeam};
}"""


def measure(page, saved_svg, *, capture=False, region=None):
    result = page.evaluate(
        SCRIPT, {"saved": saved_svg, "capture": capture, "region": region}
    )
    assert result["referenceInk"] > 0 and result["resultInk"] > 0, result
    return result
