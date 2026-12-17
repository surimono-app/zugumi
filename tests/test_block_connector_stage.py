"""Exercise the complete family reader using one fictional two-node diagram."""
import base64
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import block_connector_receipts as gate

ENGINE = "chromium"
NAME = gate.FAMILY+"-"+ENGINE
OLD, NEW, MODULE = "1"*64,"2"*64,"3"*64
SOURCE = 'block-beta\n  columns 2\n  a["A"] b["B"]\n  a --> b\n'


def diagram(target):
    width = target+15
    nodes = ''.join(f'<g class="node" transform="translate({x}, 5)">'
                    '<rect class="basic" x="0" y="0" width="10" height="16"/>'
                    f'<text>{label}</text></g>' for x,label in [(5,"A"),(target,"B")])
    points = [{"x":x,"y":13} for x in (15,(15+target)/2,target)]
    encoded = base64.b64encode(json.dumps(points).encode()).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width*.75}pt" height="19.5pt" '
            f'viewBox="0 0 {width} 26" font-size="12px"><defs><marker id="head" orient="auto" '
            'markerUnits="userSpaceOnUse" viewBox="0 0 10 10" markerWidth="8" markerHeight="8" '
            'refX="5" refY="5"><path d="M0 0 L10 5 L0 10 Z"/></marker></defs>'
            f'{nodes}<path d="M15,13L{target-4},13" data-id="zg-test-1-1-a-b" data-edge="true" '
            f'data-points="{encoded}" marker-end="url(#head)"/></svg>')


def layers(target):
    size = ((target+15)*4,104)
    blank = Image.new("RGB",size,"white")
    def solid(method, coordinates):
        img = blank.copy()
        getattr(ImageDraw.Draw(img),method)(coordinates,fill="black")
        return img
    a = solid("rectangle",(20,20,59,83))
    b = solid("rectangle",(target*4,20,target*4+39,83))
    y,tip = 52,target*4
    shaft = solid("rectangle",(60,y-2,tip-16,y+1))
    head = solid("polygon",[(tip-32,y-16),(tip,y),(tip-32,y+16)])
    without = ImageChops.darker(a,b)
    original = ImageChops.darker(without,ImageChops.darker(shaft,head))
    return dict(background=blank,without=without,original=original,shaft=shaft,marker=head,
                start=a,end=b,third=blank)


def make_side(directory, identifier, paper, side, *, control=False):
    target = 23 if side=="before" or control else 35
    w = target+15
    prefix = f"controls/{identifier}/{side}" if control else f"{identifier}/{paper}/{side}"
    folder = directory / prefix
    folder.mkdir(parents=True)
    svg = folder/"diagram.svg"
    svg.write_text(diagram(target))
    mm = gate.PAPERS[paper]
    row = dict(id=identifier,side=side,paper=paper,engine=ENGINE,source=SOURCE,
               version=gate.BASELINE_VERSION if side=="before" else gate.VERSION,
               coreSHA256=OLD if side=="before" else NEW,
               settings={"paperFit":"fixed"} if control else {},svgSHA256=gate.digest(svg),
               svg=f"{NAME}/{prefix}/diagram.svg",paperPt=[n*72/25.4 for n in mm],
               plannedScale=1,totalScale=1,widthPt=w*.75,heightPt=19.5,minPt=9,fits=True,diagnostics=[])
    if control:
        return row
    box = [0,0,w*4,104]
    row.update(dpr=4,raw={key:dict(shape=[x,5,10,16],text=[x+2,7,4,8])
                          for key,x in [("a",5),("b",target)]},
               edges=[dict(start="a",end="b",svgSHA256=row["svgSHA256"],dpr=4,
                           cropDevicePx=box,sizeDevicePx=box[2:])])
    (folder/"a-b").mkdir()
    paint = layers(target)
    for key,image in dict(full=paint["original"],**paint).items():
        edge = None if key=="full" else ["a","b"]
        path = folder/("original-4x.png" if key=="full" else f"a-b/{key}.png")
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("blockWitness",json.dumps(gate.binding(row,key,box,edge)))
        image.save(path,pnginfo=metadata)
    return row


class StageTests(unittest.TestCase):
    def test_family_reader_rejects_rehashed_mutations(self):
        # The test supplies its own tiny expected inventory and pins. Every
        # validation function and file read runs through the real stage reader.
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder).resolve()
            path = root/"source.mmd"
            path.write_text(SOURCE)
            checksum = gate.digest(path)
            cases = {"queue-blocks":(path.name,checksum,{"a":"A","b":"B"},[("a","b")])}
            reasons = {f"queue-blocks/{p}":{"a-b":["shaftAtLeast6CssPx"]} for p in gate.PAPERS}
            with patch.multiple(gate,ROOT=root,CASES=cases,BASELINE_CORE=OLD,
                                BASELINE_FAILURES={e:reasons for e in ["chromium","webkit"]}), \
                 patch.object(gate,"conditions",return_value={"fixed":(SOURCE,{"paperFit":"fixed"})}):
                directory = root/NAME
                rows = [dict(id="queue-blocks",paper=p,sourcePath=path.name,sourceSHA256=checksum,
                             **{s:make_side(directory,"queue-blocks",p,s) for s in ("before","after")})
                        for p in gate.PAPERS]
                control = dict(id="fixed", **{s:make_side(directory,"fixed","A5",s,control=True)
                                              for s in ("before","after")})
                record = dict(cases=rows,controls=[control],browser={"engine":ENGINE},version=gate.VERSION,
                              baselineVersion=gate.BASELINE_VERSION,coreSHA256=NEW,
                              baselineCoreSHA256=OLD,moduleSHA256=MODULE)
                stage = SimpleNamespace(name=NAME,artifact=f"{NAME}/{NAME}.json",baseline="previous")
                artifact = root/stage.artifact
                identities = {"dist/zugumi.js":NEW,"dist/index.js":MODULE,"baseline-previous/zugumi.js":OLD}

                def reread():
                    record["files"] = {p.relative_to(directory).as_posix():gate.digest(p)
                                       for p in directory.rglob("*") if p.is_file() and p != artifact}
                    artifact.write_text(json.dumps(record))
                    gate.read_stage(stage,root,identities,dict(coreSHA256=OLD,version=gate.BASELINE_VERSION),
                                    gate.VERSION,{})

                reread()
                a4 = directory/"queue-blocks/A4/after/original-4x.png"
                a5 = directory/"queue-blocks/A5/after/original-4x.png"
                first, second = a4.read_bytes(), a5.read_bytes()
                a4.write_bytes(second)
                a5.write_bytes(first)
                with self.assertRaisesRegex(ValueError,"PNG condition"):
                    reread()
                a4.write_bytes(first)
                a5.write_bytes(second)

                third = directory/"queue-blocks/A4/after/a-b/third.png"
                pristine = third.read_bytes()
                with Image.open(third) as img:
                    mutated = img.copy()
                    metadata = PngImagePlugin.PngInfo()
                    metadata.add_text("blockWitness",img.info["blockWitness"])
                mutated.putpixel((3,3),(0,0,0))
                mutated.save(third,pnginfo=metadata)
                with self.assertRaisesRegex(ValueError,"Third-node paint differs"):
                    reread()
                third.write_bytes(pristine)

                record["controls"].clear()
                with self.assertRaisesRegex(ValueError,"Case or control count"):
                    reread()
