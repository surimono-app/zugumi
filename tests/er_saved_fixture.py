"""Small fictional ER observation for independent saved-evidence contracts."""

from copy import deepcopy
from hashlib import sha256
import xml.etree.ElementTree as ET

SVG = "{http://www.w3.org/2000/svg}"
FILL, FAMILY = "rgb(32, 35, 38)", "Test Sans"
EDGE = "id_entity-A-0_entity-B-1_0"


def er_fixture():
    source = "erDiagram\n direction LR\n A ||--o{ B : links\n A {\n string first PK\n }\n B {\n string second PK\n }\n"
    pair = dict(source=source, sourceFile="fixtures/receipt-example.mmd", sourceSHA256=sha256(source.encode()).hexdigest(),
                request=dict(paper="A5", fit="auto", orientation="preserve"))
    root = ET.Element(SVG + "svg", dict(width="150pt", height="75pt", viewBox="0 0 200 100"))
    root.attrib.update({"font-size": "12px", "font-family": FAMILY, "font-weight": "400", "font-style": "normal",
                        "text-decoration": "none", "fill": FILL})
    definitions = ET.SubElement(root, SVG + "defs")
    observed_markers, edge = [], dict(id=EDGE, dash="0px", classes=["edge-pattern-solid", "edge-thickness-normal", "relationshipLine"])
    for side, cardinality in (("start", "onlyOne"), ("end", "zeroOrMore")):
        marker = ET.SubElement(definitions, SVG + "marker", dict(id=side, refX="0", refY="0"))
        marker.set("class", "marker " + cardinality + " er")
        ET.SubElement(marker, SVG + "path", dict(d="M0,0 L1,1"))
        definition = '<path d="M0,0 L1,1"/>'
        edge[side] = definition
        observed_markers.append(dict(edgeId=EDGE, side=side, markerClass=marker.get("class"), definition=definition,
                                     units="strokeWidth", refX=0, refY=0, parts=[dict(paint={})]))
    drawing = ET.SubElement(root, SVG + "g")
    ET.SubElement(drawing, SVG + "path", {"data-id": EDGE, "data-edge": "true", "d": "M10,10 L50,10",
        "class": "edge-pattern-solid edge-thickness-normal relationshipLine", "stroke-dasharray": "0px",
        "marker-start": "url(#start)", "marker-end": "url(#end)"})
    box = dict(x=0, y=0, width=20, height=10)
    caption = ET.SubElement(drawing, SVG + "g", {"class": "edgeLabel"})
    caption_group = ET.SubElement(caption, SVG + "g", {"class": "label", "data-id": EDGE})
    word = ET.SubElement(caption_group, SVG + "text", {"font-size": "10px"})
    ET.SubElement(word, SVG + "tspan", {"class": "row"}).text = "links"
    fonts = [dict(role="relationship", text="links", fontPt=7.5)]
    tables, identifiers = [], []
    for name, attribute in (("A", "first"), ("B", "second")):
        node = ET.SubElement(drawing, SVG + "g", {"class": "node", "id": "node-" + name})
        fields = []
        for kind, value in (("name", name), ("attribute-type", "string"), ("attribute-name", attribute),
                            ("attribute-keys", "PK"), ("attribute-comment", "")):
            group = ET.SubElement(node, SVG + "g", {"class": "label " + kind})
            word = ET.SubElement(group, SVG + "text")
            ET.SubElement(word, SVG + "tspan", {"class": "row"}).text = value
            fields.append(dict(kind=kind, rowIndex=-1 if kind == "name" else 0, elementClass="label " + kind,
                               text=value, lines=[value], fontPt=9, box=deepcopy(box),
                               paint=[[value, FILL, FAMILY, "400", "normal", "none"]] if value else []))
            if value:
                fonts.append(dict(role="heading" if kind == "name" else "body", text=value, fontPt=9))
        tables.append(dict(name=name, nodeId="node-" + name, layout="columns", reflow=False, title=fields[0],
                           box=deepcopy(box), colors=[], dividers=[],
                           rows=[dict(index=0, box=deepcopy(box), cells=fields[1:])]))
        identifiers.append(dict(text=attribute, lines=[attribute], fontPt=9, widthPt=20, minimumWidthAt8Pt=20 * 8 / 9))
    captions = [dict(text="links", box=deepcopy(box))]
    row = dict(sourceFile=pair["sourceFile"], sourceSHA256=pair["sourceSHA256"], request=deepcopy(pair["request"]),
               fits=True, sourcePreserved=True, coordinateSpace="svg-root", widthPt=150, heightPt=75, dimensions=dict(widthPt=150, heightPt=75),
               native=dict(sourceDirection="LR", selectedDirection="LR", outsideLabels=0, overlappingLabels=0,
                           overfullLabels=0, layoutScale=1), tables=tables, captions=captions,
               text=sorted(item["text"] for item in fonts), textFloors=fonts, reopenedTextFloors=deepcopy(fonts),
               identifierBounds=identifiers, reopenedIdentifiers=deepcopy(identifiers),
               reopenedIdentifierBounds=deepcopy(identifiers),
               reopenedTables=dict(tables=deepcopy(tables), captions=deepcopy(captions)), edges=[edge],
               visibility=dict(idsUnique=True, labelsMapped=True, unknown=[], markerInkTextContacts=0,
                   opaqueOccludedInkSamples=0, captionConflicts=[], markers=observed_markers,
                   labels=[dict(edgeId=EDGE, text="links", fonts=[7.5])]))
    return root, row, pair
