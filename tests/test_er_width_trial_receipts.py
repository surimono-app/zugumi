"""Exercise saved-trial readback with consistent-but-false budget metadata."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from er_width_trial_receipts import marker_box, typography, validate_trial_xml, validate_width_trial_evidence
from test_er_layout_width_budget_receipts import SOURCE, REQUEST, require, specimen


NS = "{http://www.w3.org/2000/svg}"
FONT = dict(family='"Noto Sans CJK JP"', sizePx=12, weight="400", style="normal")


def attrs(element):
    return [[None, key, value] for key, value in element.attrib.items()]


def tree(element):
    children = ([dict(text=element.text)] if element.text else [])
    for child in element:
        children.append(tree(child))
        if child.tail:
            children.append(dict(text=child.tail))
    return dict(tag=element.tag.removeprefix(NS), attributes=attrs(element), children=children)


def immutable(root):
    return {name:[tree(e) for e in root.iter() if select(e)] for name,select in (
        ("styles",lambda e:e.tag==NS+"style"), ("markers",lambda e:e.tag==NS+"marker"),
        ("routes",lambda e:e.get("data-edge")=="true"),
        ("captions",lambda e:e.get("class")=="edgeLabel"))}


def paint(*, fill="none"):
    return dict(fill=fill, fillOpacity="1", stroke="rgb(48, 52, 55)", strokeWidth=1,
                strokeOpacity="1", opacity="1", linecap="butt", linejoin="miter", miterlimit=4)


def case():
    """A small complete saved trial with independently specified geometry.

    These synthetic glyph advances exercise receipt consistency. Browser
    captures separately test actual font advances and both rendering engines.
    """
    budget = specimen()
    budget["corridors"][0]["markerMinimumPt"] = 61.5 * .75
    root = ET.Element(NS+"svg", id="trial", viewBox="0 0 700 260")
    style = ET.SubElement(root, NS+"style")
    style.text = ('#trial {font-family:"Noto Sans CJK JP";font-size:12px}'
                  '#trial .marker {fill:none;stroke:rgb(48, 52, 55);stroke-width:1}')
    defs = ET.SubElement(root, NS+"defs")
    marker_values = {}
    specifications = (
        ("start", "onlyOne", 0,9,18,18,[("path",dict(d="M9,0 L9,18 M15,0 L15,18"),dict(x=9,y=0,width=6,height=18),2)]),
        ("end", "zeroOrMore",39,18,57,36,[
            ("circle",dict(cx="9",cy="18",r="6",fill="white"),dict(x=3,y=12,width=12,height=12),.5),
            ("path",dict(d="M21,18 Q39,0 57,18 Q39,36 21,18"),dict(x=21,y=9,width=36,height=18),2)]),
    )
    for side,kind,ref_x,ref_y,width,height,parts in specifications:
        marker = ET.SubElement(defs,NS+"marker",{
            "id":side,"class":"marker "+kind+" er","refX":str(ref_x),"refY":str(ref_y),
            "markerWidth":str(width),"markerHeight":str(height),"orient":"auto"})
        measured_parts=[]
        for tag_name,attributes,b,pad in parts:
            shape=ET.SubElement(marker,NS+tag_name,attributes)
            measured_parts.append(dict(tag=tag_name,attributes=attrs(shape),box=b,pad=pad,
                paint=paint(fill="rgb(255, 255, 255)" if tag_name=="circle" else "none"),
                projected=dict(left=b["x"]-pad-ref_x,top=b["y"]-pad-ref_y,
                    right=b["x"]+b["width"]+pad-ref_x,bottom=b["y"]+b["height"]+pad-ref_y)))
        marker_values[side]=dict(id=side,classes=marker.get("class").split(),attributes=attrs(marker),
            units="strokeWidth",unit=1,refX=ref_x,refY=ref_y,parts=measured_parts,
            extent=17 if side=="start" else 36.5)
    tables=[]
    positions={"A":(200,120),"B":(600,60),"C":(600,180)}
    for table in budget["tables"]:
        table["fonts"].insert(0,{**table["fonts"][0],"role":"heading"})
        name=table["name"];x,y=positions[name]
        node=ET.SubElement(root,NS+"g",{"class":"node","id":name,
            "transform":f"translate({x},{y})","data-zg-er-row-layout":"stacked"})
        width=table["minimumWidthPt"]/.75
        outer=ET.SubElement(node,NS+"g",{"class":"outer-path"})
        for _ in range(2):
            ET.SubElement(outer,NS+"path",{"d":f"M{-width/2},-40 H{width/2} V40 H{-width/2} Z",
                "fill":"none","stroke":"rgb(48, 52, 55)","stroke-width":"1"})
        fields=[("name",name)]
        fields.extend(("attribute-"+key,row[key]) for row in table["records"] for key in ("type","name","keys","comment"))
        for role,value in fields:
            label=ET.SubElement(node,NS+"g",{"class":"label "+role})
            text=ET.SubElement(label,NS+"text")
            line=ET.SubElement(text,NS+"tspan",{"class":"row"})
            ET.SubElement(line,NS+"tspan").text=value
        tables.append(dict(name=name,outer=dict(x=-width/2,y=-40,width=width,height=80),
            records=deepcopy(table["records"]),nodeAttributes=attrs(node),
            fonts=[{**FONT,"role":role} for role in ("heading","body")]))
    relationships=[];captions=[]
    for index,(target,label,start_y,end_y) in enumerate((("B","sends",100,60),("C","keeps",140,180))):
        identity=f"id_entity-A-0_entity-{target}-{index+1}_{index}"
        path=ET.SubElement(root,NS+"path",{"data-edge":"true","data-id":identity,
            "class":"relationshipLine edge-pattern-solid","d":f"M400,{start_y} L440,{start_y} L440,{end_y} L520,{end_y}",
            "marker-start":"url(#start)","marker-end":"url(#end)",
            "fill":"none","stroke":"rgb(48, 52, 55)","stroke-width":"1"})
        relationships.append(dict(id=identity,attributes=attrs(path),
            **{"from":dict(name="A",point=dict(x=400,y=start_y),gap=0),
               "to":dict(name=target,point=dict(x=520,y=end_y),gap=0)},
            strokeWidth=1,paint=paint(),start=deepcopy(marker_values["start"]),
            end=deepcopy(marker_values["end"]),minimumWidth=61.5))
        caption=ET.SubElement(root,NS+"g",{"class":"edgeLabel","transform":f"translate(460,{end_y})"})
        owner=ET.SubElement(caption,NS+"g",{"class":"label","data-id":identity})
        ET.SubElement(owner,NS+"rect",{"class":"background","x":"-36","y":"-10","width":"72","height":"20"})
        text=ET.SubElement(owner,NS+"text");ET.SubElement(text,NS+"tspan").text=label
        captions.append(dict(id=identity,text=label,box=dict(x=424,y=end_y-10,width=72,height=20),
            attributes=attrs(caption),fonts=[dict(text=label,font=deepcopy(FONT))]))
    live=dict(units="native-svg",rootId="trial",rootAttributes=attrs(root),
              viewBox=root.get("viewBox"),tables=tables,immutable=immutable(root))
    original=deepcopy(root);original_live=deepcopy(live);input_tables=[]
    nodes=[e for e in original if e.get("class")=="node"]
    for node,table,measured in zip(nodes,budget["tables"],original_live["tables"]):
        del node.attrib["data-zg-er-row-layout"]
        width=400 if table["name"]=="A" else 160
        outer=next(e for e in node if e.get("class")=="outer-path")
        for path in outer:
            path.set("d",f"M{-width/2},-40 L{width/2},-40 L{width/2},40 L{-width/2},40 L{-width/2},-40")
        measured.update(nodeAttributes=attrs(node),outer=dict(x=-width/2,y=-40,width=width,height=80))
        words=[]
        for role in ("name","attribute-type","attribute-name","attribute-keys","attribute-comment"):
            for row,label in enumerate(e for e in node if e.get("class")=="label "+role):
                value="".join(label.itertext());runs=[];segments=[]
                if value:
                    runs=[dict(start=0,text=value,font=deepcopy(FONT))]
                    cuts=[0]+[i for i in range(1,len(value)) if value[i-1].islower() and value[i].isupper()]+[len(value)]
                    for start,end in zip(cuts,cuts[1:]):
                        advance=table["wholeWordMinimumPt"]/.75 if role=="attribute-name" else 10
                        piece=dict(start=start,end=end,text=value[start:end],width=advance,font=deepcopy(FONT))
                        segments.append({key:piece[key] for key in ("start","end","text","width")}|dict(slices=[piece]))
                words.append(dict(kind="heading" if role=="name" else role,row=-1 if role=="name" else row,
                    text=value,runs=runs,segments=segments,width=max((s["width"] for s in segments),default=0)))
        x,y=positions[table["name"]]
        input_tables.append(dict(name=table["name"],rootBox=dict(x=x-width/2,y=y-40,width=width,height=80),
            words=words,wholeWordWidth=table["wholeWordMinimumPt"]/.75,
            rules=[dict(attributes=attrs(path),paint=paint(),strokeWidth=1) for path in outer]))
    original_live["inputs"]=dict(tables=input_tables,relationships=relationships,captions=captions,maxStrokeWidth=1)
    original_live["immutable"]=immutable(original)
    snapshot=dict(renderIndex=0,renderId="trial",ordinal=0,live=live,svg=ET.tostring(root,encoding="unicode"),
                  restoredLive=original_live,restoredSvg=ET.tostring(original,encoding="unicode"))
    raw=dict(calls=[dict(index=0,id="trial",source=SOURCE,completed=True)],snapshots=[snapshot],hookUnchanged=True,errors=[])
    pair=dict(source=SOURCE,request=deepcopy(REQUEST),after=dict(native=dict(trials=[
        dict(strategy="wrapped",rendered=True,erWidthBudget=budget)])))
    return pair,raw


def evidence(pair, raw):
    files = {"capture.json": json.dumps(raw).encode()}
    snapshots = []
    for item in raw["snapshots"]:
        name = f"trial-{item['renderIndex']}-{item['ordinal']}.svg"
        original_name=f"trial-{item['renderIndex']}-{item['ordinal']}-restored.svg"
        files[name] = item["svg"].encode()
        files[original_name]=item["restoredSvg"].encode()
        snapshots.append({**{key:deepcopy(value) for key,value in item.items() if key not in ("svg","restoredSvg")},
                          "svgFile":name,"svgSHA256":sha256(files[name]).hexdigest(),"reopened":deepcopy(item["live"]),
                          "restoredSvgFile":original_name,"restoredSvgSHA256":sha256(files[original_name]).hexdigest(),
                          "restoredReopened":deepcopy(item["restoredLive"])})
    bindings = []
    for index, trial in enumerate(pair["after"]["native"]["trials"]):
        if "erWidthBudget" not in trial:
            continue
        matching = [snapshot for snapshot in snapshots if snapshot["renderIndex"] == index]
        if matching:
            last = matching[-1]
            inputs=last["restoredReopened"]["inputs"]
            caption=max(row["box"]["width"]+48*max(1,inputs["maxStrokeWidth"]) for row in inputs["captions"])*.75
            marker=max(row["minimumWidth"] for row in inputs["relationships"])*.75
            corridors=[dict(index=0,policyMinimumPt=66,captionMinimumPt=caption,markerMinimumPt=marker,
                            minimumWidthPt=max(66,caption,marker))]
            bindings.append(dict(trialIndex=index,strategy=trial["strategy"],renderId=last["renderId"],
                                 snapshotOrdinal=last["ordinal"],svgFile=last["svgFile"],svgSHA256=last["svgSHA256"],
                                 restoredSvgFile=last["restoredSvgFile"],restoredSvgSHA256=last["restoredSvgSHA256"],
                                 corridors=corridors))
    pair["after"]["widthBudgetMeasurements"] = dict(schemaVersion=1,scope="actual-refused-trial-before-rollback",
        hookRestored=True,sourceSHA256=sha256(SOURCE.encode()).hexdigest(),calls=deepcopy(raw["calls"]),
        snapshots=snapshots,bindings=bindings,captureFile="capture.json",captureSHA256=sha256(files["capture.json"]).hexdigest())
    def read(name, checksum, *, svg=True):
        require(name in files and sha256(files[name]).hexdigest() == checksum, "Saved identity differs")
        return ET.fromstring(files[name]) if svg else files[name]
    return read


class WidthTrialReceiptTests(unittest.TestCase):
    def validate(self, pair, raw):
        read = evidence(pair, raw)
        validate_width_trial_evidence(pair, {}, require, read)

    def test_accepts_the_actual_trial_binding(self):
        self.validate(*case())

    def test_arithmetic_consistency_does_not_replace_saved_width(self):
        pair, raw = case()
        budget = pair["after"]["native"]["trials"][0]["erWidthBudget"]
        budget["tables"][0]["minimumWidthPt"] += 2
        budget["ranks"][0]["minimumWidthPt"] += 2
        budget["requiredWidthPt"] += 2; budget["shortfallPt"] += 2
        with self.assertRaisesRegex(ValueError, "actual measured trial"):
            self.validate(pair,raw)

    def test_changing_all_width_claims_still_cannot_change_saved_paths(self):
        pair, raw = case()
        raw["snapshots"][0]["live"]["tables"][0]["outer"]["width"] += 2
        with self.assertRaisesRegex(ValueError, "saved paths"):
            self.validate(pair,raw)

    def test_changing_all_font_claims_still_cannot_change_saved_css(self):
        for key, value in (("sizePx",13),("family",'"Other Font"'),("weight","700"),("style","italic")):
            pair,raw=case()
            raw["snapshots"][0]["live"]["tables"][0]["fonts"][1][key]=value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"typography"):
                self.validate(pair,raw)

    def test_saved_css_and_inline_weight_changes_are_not_hidden_by_rehashed_files(self):
        for old,new in (("font-size:12px","font-size:11px"),("<ns0:text>",'<ns0:text font-weight="bold">')):
            pair,raw=case()
            self.assertIn(old,raw["snapshots"][0]["svg"])
            raw["snapshots"][0]["svg"]=raw["snapshots"][0]["svg"].replace(old,new,1)
            with self.subTest(old=old),self.assertRaisesRegex(ValueError,"typography|immutable"):
                self.validate(pair,raw)

    def test_source_ownership_is_bound_to_saved_text(self):
        pair,raw=case()
        raw["snapshots"][0]["svg"]=raw["snapshots"][0]["svg"].replace("uninterruptedidentifier","differentidentifier")
        with self.assertRaisesRegex(ValueError,"records"):
            self.validate(pair,raw)

    def test_root_and_table_attributes_are_bound(self):
        for old,new in (('viewBox="0 0 700 260"','viewBox="0 0 700 300"'),('id="A"','id="OTHER"')):
            pair,raw=case();raw["snapshots"][0]["svg"]=raw["snapshots"][0]["svg"].replace(old,new)
            with self.subTest(old=old),self.assertRaisesRegex(ValueError,"attributes"):
                self.validate(pair,raw)

    def test_duplicate_minimum_attempts_are_not_selected_by_matching_width(self):
        pair,raw=case();raw["snapshots"].append(deepcopy(raw["snapshots"][0]));raw["snapshots"][1]["ordinal"]=1
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            self.validate(pair,raw)

    def test_render_call_source_cannot_be_replaced(self):
        pair,raw=case();raw["calls"][0]["source"]=SOURCE.replace("keeps","deletes")
        with self.assertRaisesRegex(ValueError,"different source"):
            self.validate(pair,raw)

    def test_missing_or_changed_capture_is_not_a_valid_proof(self):
        for update in (dict(hookUnchanged=False),dict(errors=["lost event"]),dict(snapshots=[])):
            pair,raw=case();raw.update(update)
            with self.subTest(update=update),self.assertRaises(ValueError):
                self.validate(pair,raw)

    def test_failed_reopen_is_rejected(self):
        pair,raw=case();read=evidence(pair,raw)
        pair["after"]["widthBudgetMeasurements"]["snapshots"][0]["reopened"]["tables"][0]["outer"]["width"]+=1
        with self.assertRaisesRegex(ValueError,"reopened"):
            validate_width_trial_evidence(pair,{},require,read)

    def test_original_svg_and_reopen_are_required(self):
        pair,raw=case();read=evidence(pair,raw)
        snapshot=pair["after"]["widthBudgetMeasurements"]["snapshots"][0]
        snapshot["restoredReopened"]["tables"][0]["outer"]["width"]+=1
        with self.assertRaisesRegex(ValueError,"Original ER input.*reopened"):
            validate_width_trial_evidence(pair,{},require,read)

    def test_saved_text_scale_cannot_hide_below_floor_type(self):
        pair,raw=case();snapshot=raw["snapshots"][0]
        snapshot["svg"]=snapshot["svg"].replace("<ns0:text>",'<ns0:text transform="scale(0.5)">',1)
        with self.assertRaisesRegex(ValueError,"transform"):
            self.validate(pair,raw)

    def test_unmeasured_css_at_rules_cannot_override_saved_typography(self):
        for rule in ('@media not all {#trial{font-size:99px}}',
                     '@supports (unknown-property: unknown) {#trial{font-size:99px}}',
                     '@layer hidden {@media not all {#trial{font-size:99px}}}'):
            _pair,raw=case();root=ET.fromstring(raw["snapshots"][0]["svg"])
            style=next(element for element in root.iter() if element.tag==NS+"style")
            style.text+=rule
            text=next(element for element in root.iter() if element.tag==NS+"text")
            with self.subTest(rule=rule),self.assertRaisesRegex(ValueError,"at-rule"):
                typography(root,require)(text,"body")

    def test_whole_word_budget_is_bound_to_actual_original_runs(self):
        pair,raw=case()
        pair["after"]["native"]["trials"][0]["erWidthBudget"]["tables"][0]["wholeWordMinimumPt"]+=1
        with self.assertRaisesRegex(ValueError,"word or original font"):
            self.validate(pair,raw)

    def test_consistent_caption_or_marker_budget_forgery_is_rejected(self):
        for field in ("captionMinimumPt","markerMinimumPt"):
            pair,raw=case();budget=pair["after"]["native"]["trials"][0]["erWidthBudget"]
            corridor=budget["corridors"][0];old=corridor["minimumWidthPt"]
            corridor[field]+=100
            corridor["minimumWidthPt"]=max(corridor[key] for key in ("policyMinimumPt","captionMinimumPt","markerMinimumPt"))
            change=corridor["minimumWidthPt"]-old
            budget["requiredWidthPt"]+=change;budget["shortfallPt"]+=change
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"corridor differs"):
                self.validate(pair,raw)

    def test_rehashed_marker_boxes_cannot_replace_saved_geometry(self):
        pair,raw=case()
        edge=raw["snapshots"][0]["restoredLive"]["inputs"]["relationships"][0]
        part=edge["start"]["parts"][0]
        part["box"]["width"]+=10;part["projected"]["right"]+=10
        edge["start"]["extent"]+=10;edge["minimumWidth"]+=10
        with self.assertRaisesRegex(ValueError,"marker bounds"):
            self.validate(pair,raw)

    def test_rehashed_marker_projection_cannot_replace_saved_stroke(self):
        pair,raw=case()
        edge=raw["snapshots"][0]["restoredLive"]["inputs"]["relationships"][0]
        part=edge["start"]["parts"][0]
        part["pad"]+=1;part["projected"]["right"]+=1;part["projected"]["left"]-=1
        part["projected"]["top"]-=1;part["projected"]["bottom"]+=1
        edge["start"]["extent"]+=1;edge["minimumWidth"]+=1
        with self.assertRaisesRegex(ValueError,"projection differs"):
            self.validate(pair,raw)

    def test_rehashed_endpoint_gap_cannot_replace_saved_route(self):
        for field in ("gap","point"):
            pair,raw=case();edge=raw["snapshots"][0]["restoredLive"]["inputs"]["relationships"][0]
            edge["from"]["gap"]+=1;edge["minimumWidth"]+=1
            if field=="point":
                edge["from"]["point"]["x"]+=1
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"endpoint gap differs"):
                self.validate(pair,raw)

    def test_original_rule_and_marker_strokes_are_bound_to_css(self):
        for kind in ("rule","marker"):
            pair,raw=case();inputs=raw["snapshots"][0]["restoredLive"]["inputs"]
            if kind=="rule":
                rule=inputs["tables"][0]["rules"][0]
                rule["strokeWidth"]=2;rule["paint"]["strokeWidth"]=2;inputs["maxStrokeWidth"]=2
            else:
                inputs["relationships"][0]["start"]["parts"][0]["paint"]["strokeWidth"]=2
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,"paint width"):
                self.validate(pair,raw)

    def test_marker_css_change_is_checked_even_when_immutable_tree_is_rehashed(self):
        pair,raw=case();snapshot=raw["snapshots"][0]
        snapshot["restoredSvg"]=snapshot["restoredSvg"].replace("stroke-width:1}","stroke-width:2}")
        snapshot["restoredLive"]["immutable"]=immutable(ET.fromstring(snapshot["restoredSvg"]))
        with self.assertRaisesRegex(ValueError,"paint width"):
            self.validate(pair,raw)

    def test_caption_cannot_be_reassigned_after_rehashing_saved_xml(self):
        pair,raw=case();snapshot=raw["snapshots"][0]
        snapshot["restoredSvg"]=snapshot["restoredSvg"].replace(">sends<",">deletes<")
        snapshot["restoredLive"]["immutable"]=immutable(ET.fromstring(snapshot["restoredSvg"]))
        snapshot["restoredLive"]["inputs"]["captions"][0]["text"]="deletes"
        with self.assertRaisesRegex(ValueError,"caption differs"):
            self.validate(pair,raw)

    def test_marker_reference_and_classes_are_bound_to_authored_cardinality(self):
        for field in ("id","classes"):
            pair,raw=case();marker=raw["snapshots"][0]["restoredLive"]["inputs"]["relationships"][0]["start"]
            if field=="id":
                marker["id"]="end"
            else:
                marker["classes"]=["marker","zeroOrOne","er"]
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"marker"):
                self.validate(pair,raw)

    def test_complete_words_cannot_be_split_at_an_invented_boundary(self):
        pair,raw=case();word=next(word for word in raw["snapshots"][0]["restoredLive"]["inputs"]["tables"][0]["words"]
                                 if word["kind"]=="attribute-name")
        original=word["segments"][0]
        pieces=[]
        for start,end in ((0,10),(10,len(word["text"]))):
            piece=dict(start=start,end=end,text=word["text"][start:end],width=original["width"]/2,font=deepcopy(FONT))
            pieces.append({key:piece[key] for key in ("start","end","text","width")}|dict(slices=[piece]))
        word["segments"]=pieces;word["width"]=pieces[0]["width"]
        with self.assertRaisesRegex(ValueError,"legal word boundary"):
            self.validate(pair,raw)

    def test_word_slices_cannot_use_a_different_font_or_source_offset(self):
        for field in ("font","offset"):
            pair,raw=case();word=raw["snapshots"][0]["restoredLive"]["inputs"]["tables"][0]["words"][0]
            part=word["segments"][0]["slices"][0]
            if field=="font":
                part["font"]["sizePx"]=13
            else:
                part["start"]=1
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"styled runs"):
                self.validate(pair,raw)

    def test_immutable_metadata_does_not_replace_actual_svg_inventory(self):
        for field in ("styles","markers","routes","captions"):
            pair,raw=case();raw["snapshots"][0]["live"]["immutable"][field].clear()
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"immutable"):
                self.validate(pair,raw)

    def test_boolean_ordinals_and_versions_are_not_integer_evidence(self):
        for field in ("ordinal","call","version"):
            pair,raw=case()
            if field=="ordinal":
                raw["snapshots"][0]["ordinal"]=False
            elif field=="call":
                raw["calls"][0]["index"]=False
            read=evidence(pair,raw)
            if field=="version":
                pair["after"]["widthBudgetMeasurements"]["schemaVersion"]=True
            with self.subTest(field=field),self.assertRaises(ValueError):
                validate_width_trial_evidence(pair,{},require,read)

    def test_quadratic_marker_extent_uses_curve_extrema(self):
        path=ET.Element(NS+"path",d="M0,18 Q18,0 36,18 Q18,36 0,18")
        self.assertEqual(marker_box(path,require),dict(x=0,y=9,width=36,height=18))
        circle=ET.Element(NS+"circle",cx="9",cy="18",r="6")
        self.assertEqual(marker_box(circle,require),dict(x=3,y=12,width=12,height=12))


if __name__ == "__main__":
    unittest.main()
