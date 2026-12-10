"""Read the actual minimum-width rollback SVGs without the renderer's helpers.

These are intermediate attempts, not delivered SVGs. The reader binds the raw
capture, renderer call order, saved XML, reopened measurements and public budget.
It supports the bounded rectangular record shapes and simple typography emitted
by the observed plain ER trials; unknown geometry or typography is a refusal.
"""

from hashlib import sha256
import json
import math
import re
import xml.etree.ElementTree as ET

from rc40_er_source import ROLES, classes, source_records, tag
from rc40_er_saved import NUMBER, bounds, scalar


# Fixed Mermaid classic cardinality definitions. Geometry is still measured
# independently below; an arbitrary path cannot acquire meaning from a class.
MARKER_SPECS = {
    "onlyOne": [(0,9,18,18,"M9,0 L9,18 M15,0 L15,18",None),
                (18,9,18,18,"M3,0 L3,18 M9,0 L9,18",None)],
    "zeroOrOne": [(0,9,30,18,"M9,0 L9,18",(21,9,6)),
                  (30,9,30,18,"M21,0 L21,18",(9,9,6))],
    "oneOrMore": [(18,18,45,36,"M0,18 Q18,0 36,18 Q18,36 0,18 M42,9 L42,27",None),
                  (27,18,45,36,"M3,9 L3,27 M9,18 Q27,0 45,18 Q27,36 9,18",None)],
    "zeroOrMore": [(18,18,57,36,"M0,18 Q18,0 36,18 Q18,36 0,18",(48,18,6)),
                   (39,18,57,36,"M21,18 Q39,0 57,18 Q39,36 21,18",(9,18,6))],
}
CARDINALITY = {"||":"onlyOne", "|o":"zeroOrOne", "o|":"zeroOrOne",
               "}o":"zeroOrMore", "o{":"zeroOrMore", "}|":"oneOrMore", "|{":"oneOrMore"}


def same(left, right, tolerance=.0002):
    if type(left) in (int, float) and type(right) in (int, float):
        return math.isfinite(left) and math.isfinite(right) and abs(left - right) <= tolerance
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(left[key], right[key], tolerance) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same(a, b, tolerance) for a, b in zip(left, right))
    return left == right


def attributes(values, require):
    require(isinstance(values, list) and all(isinstance(row, list) and len(row) == 3 for row in values),
            "Refused ER trial attributes are incomplete")
    result = {}
    for namespace, name, value in values:
        require((namespace is None or isinstance(namespace, str))
                and isinstance(name, str) and isinstance(value, str), "Refused ER trial attribute is malformed")
        if namespace == "http://www.w3.org/2000/xmlns/":
            continue
        key = "{" + namespace + "}" + name.split(":")[-1] if namespace else name
        require(key not in result, "Refused ER trial attribute is duplicated")
        result[key] = value
    return result


def style_reader(root, require, properties, defaults, *, non_inherited=()):
    """Resolve the bounded presentation cascade used in saved native ER XML."""
    parents = {child: parent for parent in root.iter() for child in parent}
    simple = r'(?:[#.]?[\w-]+|\[[\w-]+="[^"\s]*"\])+'

    def declarations(value):
        result = []
        for declaration in value.split(";"):
            if ":" not in declaration:
                continue
            key, val = declaration.split(":", 1)
            key, val = key.strip(), val.strip()
            if key in properties:
                important = bool(re.search(r"\s*!important\s*$", val))
                result.append((key, re.sub(r"\s*!important\s*$", "", val), important))
        return result

    rules = []
    for style in (element for element in root.iter() if tag(element) == "style"):
        css = style.text or ""
        # This bounded receipt CSS has no at-rules. Refuse before collecting
        # inner blocks, whose conditions and cascade layers are unmeasured.
        require("@" not in css, "Refused ER trial has an unsupported CSS at-rule")
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            found = declarations(body)
            if not found:
                continue
            for part in selector.split(","):
                part = part.strip()
                require(re.fullmatch(simple + r'(?:\s+' + simple + r')*', part) is not None,
                        "Refused ER trial has unsupported presentation selectors")
                specificity = (part.count("#"), part.count(".") + part.count("["),
                               sum(bool(re.match(r"^[A-Za-z]", item)) for item in part.split()))
                rules.append((part.split(), specificity, found))

    def matches_one(element, selector):
        tokens = re.findall(r'[#.]?[\w-]+|\[[\w-]+="[^"\s]*"\]', selector)
        def match(token):
            if token.startswith("#"):
                return element.get("id") == token[1:]
            if token.startswith("."):
                return token[1:] in classes(element)
            if token.startswith("["):
                name, value = token[1:-1].split("=", 1)
                return element.get(name) == value[1:-1]
            return tag(element) == token
        return all(match(token) for token in tokens)

    def matches(element, selector):
        if not matches_one(element, selector[-1]):
            return False
        for part in reversed(selector[:-1]):
            element = parents.get(element)
            while element is not None and not matches_one(element, part):
                element = parents.get(element)
            if element is None:
                return False
        return True

    cache = {}

    def computed(element):
        if element in cache:
            return cache[element]
        parent = parents.get(element)
        result = dict(computed(parent)) if parent is not None else dict(defaults)
        for key in non_inherited:
            result[key] = defaults[key]
        candidates = {}
        for key in properties:
            if element.get(key) is not None:
                candidates[key] = ((0, 0, 0, 0, -1), element.get(key))
        for index, (selector, specificity, found) in enumerate(rules):
            if matches(element, selector):
                for key, value, important in found:
                    priority = (int(important), *specificity, index)
                    if key not in candidates or priority >= candidates[key][0]:
                        candidates[key] = (priority, value)
        for key, value, important in declarations(element.get("style", "")):
            priority = (int(important), 1_000_000, 0, 0, len(rules))
            if key not in candidates or priority >= candidates[key][0]:
                candidates[key] = (priority, value)
        require("font" not in candidates, "Refused ER trial has an unmeasured font shorthand")
        result.update({key: value for key, (_, value) in candidates.items()})
        cache[element] = result
        return result

    return computed


def typography(root, require):
    """Apply the supported CSS font cascade independently to saved text leaves."""
    computed = style_reader(root, require,
        {"font-family", "font-size", "font-weight", "font-style", "font"},
        {"font-weight": "normal", "font-style": "normal"})

    def font(element, role):
        value = computed(element)
        family = value.get("font-family", "").strip()
        require(family and "," not in family and "var(" not in family,
                "Refused ER trial has an unmeasured font family")
        family = family.strip("\"'")
        return dict(family=family, sizePx=scalar(value.get("font-size"), require, unit="px"),
                    weight={"normal": "400", "bold": "700"}.get(value["font-weight"], value["font-weight"]),
                    style=value["font-style"], role=role)

    return font


def paint_reader(root, require):
    defaults = {"fill":"black", "fill-opacity":"1", "stroke":"none", "stroke-width":"1",
                "stroke-opacity":"1", "opacity":"1", "stroke-linecap":"butt",
                "stroke-linejoin":"miter", "stroke-miterlimit":"4"}
    computed = style_reader(root, require, set(defaults), defaults, non_inherited=("opacity",))

    def color(value):
        value = value.strip()
        if value == "none":
            return value
        named = {"white":(255,255,255), "black":(0,0,0)}
        if value in named:
            return named[value]
        if re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", value):
            digits = value[1:]
            if len(digits) == 3:
                digits = "".join(c*2 for c in digits)
            return tuple(int(digits[i:i+2],16) for i in (0,2,4))
        match = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", value)
        require(match is not None and all(int(v) <= 255 for v in match.groups()),
                "Original ER paint color is unsupported")
        return tuple(map(int,match.groups()))

    def paint(element, observed):
        require(isinstance(observed,dict), "Original ER paint measurements are missing")
        values = computed(element)
        for name in ("fill", "stroke"):
            require(isinstance(observed.get(name),str) and color(observed[name]) == color(values[name]),
                    "Original ER paint color differs from saved CSS")
        for observed_name, css_name in (("fillOpacity","fill-opacity"),("strokeOpacity","stroke-opacity"),
                                       ("opacity","opacity"),("strokeWidth","stroke-width"),("miterlimit","stroke-miterlimit")):
            actual = scalar(values[css_name],require,unit="px" if css_name=="stroke-width" else "")
            got = observed.get(observed_name)
            if isinstance(got,str):
                got = scalar(got,require)
            require(same(got,actual), "Original ER paint width or opacity differs from saved CSS")
        require(observed.get("linecap") == values["stroke-linecap"]
                and observed.get("linejoin") == values["stroke-linejoin"], "Original ER paint cap or join differs from saved CSS")
        return 0 if values["stroke"] == "none" else scalar(values["stroke-width"],require,unit="px")

    return paint


def path_commands(value, require, allowed="MLCQ"):
    require(isinstance(value,str) and value, "Original ER path is empty")
    result, offset = [], 0
    arity = {"M":2, "L":2, "Q":4, "C":6}
    for match in re.finditer(r"([MLCQ])([^MLCQ]*)", value):
        require(match.start() == offset and match[1] in allowed,
                "Original ER path command is unsupported")
        raw = re.findall(NUMBER,match[2])
        require(len(raw) == arity[match[1]] and not re.sub(NUMBER,"",match[2]).strip(" ,\t\n"),
                "Original ER path coordinates are malformed")
        values = list(map(float,raw))
        require(all(math.isfinite(number) for number in values), "Original ER path is not finite")
        result.append((match[1],list(zip(values[::2],values[1::2])))); offset=match.end()
    require(result and result[0][0] == "M" and offset == len(value), "Original ER path is incomplete")
    return result


def marker_box(element, require):
    """Exact geometric bounds for the supported line/quadratic/circle glyphs."""
    if tag(element) == "circle":
        x,y,r = [scalar(element.get(name),require) for name in ("cx","cy","r")]
        require(r>0,"Original ER marker circle is empty")
        return dict(x=x-r,y=y-r,width=2*r,height=2*r)
    require(tag(element) == "path", "Original ER marker primitive is unsupported")
    points, current = [], None
    for command, controls in path_commands(element.get("d"),require,"MLQ"):
        if command == "Q":
            require(current is not None,"Original ER marker curve has no start")
            control,end = controls
            for axis in (0,1):
                denominator = current[axis] - 2*control[axis] + end[axis]
                if denominator:
                    t=(current[axis]-control[axis])/denominator
                    if 0<t<1:
                        points.append(tuple((1-t)**2*current[i]+2*(1-t)*t*control[i]+t*t*end[i] for i in (0,1)))
            points.append(end)
        else:
            points.extend(controls)
        current=controls[-1]
    xs,ys=zip(*points)
    return dict(x=min(xs),y=min(ys),width=max(xs)-min(xs),height=max(ys)-min(ys))


def validate_immutable_xml(root, measured, require):
    """Bind the untouched style, relationship and caption trees to XML bytes."""
    immutable=measured.get("immutable")
    require(isinstance(immutable,dict) and set(immutable)=={"styles","markers","routes","captions"},
            "Refused ER immutable paint inventory is missing")
    selectors={"styles":lambda e:tag(e)=="style", "markers":lambda e:tag(e)=="marker",
               "routes":lambda e:tag(e)=="path" and e.get("data-edge")=="true",
               "captions":lambda e:tag(e)=="g" and "edgeLabel" in classes(e)}
    def tree(element, observed):
        require(isinstance(observed,dict) and set(observed)=={"tag","attributes","children"}
                and observed["tag"]==tag(element) and attributes(observed["attributes"],require)==element.attrib,
                "Refused ER immutable element differs from saved XML")
        expected=[]
        if element.text:
            expected.append(element.text)
        for child in element:
            expected.append(child)
            if child.tail:
                expected.append(child.tail)
        children=observed["children"]
        require(isinstance(children,list) and len(children)==len(expected),
                "Refused ER immutable children differ from saved XML")
        for actual,row in zip(expected,children):
            if isinstance(actual,str):
                require(row=={"text":actual}, "Refused ER immutable text differs from saved XML")
            else:
                tree(actual,row)
    for key,select in selectors.items():
        elements=[element for element in root.iter() if select(element)]
        rows=immutable[key]
        require(isinstance(rows,list) and len(rows)==len(elements), "Refused ER immutable inventory differs from saved XML")
        for element,row in zip(elements,rows):
            tree(element,row)


def validate_coordinate_effects(root, require):
    defaults={"transform":"none","filter":"none","clip-path":"none","mask":"none",
              "mix-blend-mode":"normal","vector-effect":"none","text-shadow":"none"}
    computed=style_reader(root,require,set(defaults),defaults,
                          non_inherited=("transform","filter","clip-path","mask","mix-blend-mode"))
    require(root.get("transform") is None,"Refused ER root transform is unsupported")
    for element in root.iter():
        transform=element.get("transform")
        if transform is not None:
            match=re.fullmatch(r"translate\(("+NUMBER+r")[ ,]+("+NUMBER+r")\)",transform)
            require(match is not None and all(math.isfinite(float(v)) for v in match.groups()),
                    "Refused ER transform changes or obscures measured text scale")
        style=computed(element)
        require(style["transform"]==(transform if transform is not None else "none"),
                "Refused ER CSS transform replaces its measured coordinates")
        require(all(style[key]==value for key,value in defaults.items() if key!="transform"),
                "Refused ER effects obscure measured paint")


def validate_trial_xml(root, measured, source, require, *, stacked=True):
    require(isinstance(measured, dict) and measured.get("units") == "native-svg"
            and root.get("id") == measured.get("rootId")
            and root.get("viewBox") == measured.get("viewBox")
            and root.attrib == attributes(measured.get("rootAttributes"), require),
            "Refused ER trial root attributes differ from saved XML")
    require(not any(tag(element) in ("script", "foreignObject") for element in root.iter()),
            "Refused ER trial contains unsupported active content")
    validate_coordinate_effects(root,require)
    records, _, _ = source_records(source, require)
    nodes = [element for element in root.iter() if tag(element) == "g" and "node" in classes(element)]
    tables = measured.get("tables")
    require(isinstance(tables, list) and len(tables) == len(nodes) == len(records),
            "Refused ER trial table inventory differs")
    font = typography(root, require)
    seen = set()
    for node, table in zip(nodes, tables):
        require(isinstance(table, dict) and node.attrib == attributes(table.get("nodeAttributes"), require)
                and (not stacked or node.get("data-zg-er-row-layout") == "stacked"),
                "Refused ER trial table attributes differ")
        labels = [element for element in node if tag(element) == "g" and "label" in classes(element)]

        def field(group):
            found = [element for element in group.iter() if tag(element) == "text"]
            require(len(found) == 1, "Refused ER trial has an incomplete field")
            return found[0]

        headings = [field(group) for group in labels if "name" in classes(group)]
        require(len(headings) == 1, "Refused ER trial heading is ambiguous")
        name = "".join(headings[0].itertext())
        require(name == table.get("name") and name in records and name not in seen,
                "Refused ER trial source table ownership differs")
        seen.add(name)
        columns = [[field(group) for group in labels if role in classes(group)] for role in ROLES]
        require(all(len(column) == len(records[name]) for column in columns),
                "Refused ER trial source columns are incomplete")
        actual = [dict(type="".join(columns[0][i].itertext()), name="".join(columns[1][i].itertext()),
                       keys=re.sub(r"\s+", "", "".join(columns[2][i].itertext())),
                       comment="".join(columns[3][i].itertext())) for i in range(len(records[name]))]
        require(actual == table.get("records")
                == [dict(type=t, name=n, keys=k, comment=c) for t, n, k, c in records[name]],
                "Refused ER trial saved records differ from their source")
        outers = [element for element in node if "outer-path" in classes(element)]
        require(len(outers) == 1 and len(outers[0]) == 2, "Refused ER trial outer box is unsupported")
        rectangles = []
        for path in outers[0]:
            if not stacked:
                require(tag(path) == "path" and not path.get("transform"), "Original ER outline is unsupported")
                points, current, offset = [], None, 0
                for command in re.finditer(r"([MLC])([^MLC]*)", path.get("d", "")):
                    require(command.start() == offset, "Original ER outline has an unsupported command")
                    raw = re.findall(NUMBER, command[2])
                    require(len(raw) == (6 if command[1] == "C" else 2)
                            and not re.sub(NUMBER, "", command[2]).strip(" ,\t\n"),
                            "Original ER outline coordinates are malformed")
                    values = list(map(float, raw))
                    require(all(math.isfinite(value) for value in values), "Original ER outline is not finite")
                    pairs = list(zip(values[::2], values[1::2]))
                    if command[1] == "C":
                        require(current is not None and (all(p[0] == current[0] for p in pairs)
                                or all(p[1] == current[1] for p in pairs)),
                                "Original ER outline curve is not an axis-aligned rule")
                        require(all(min(current[i], pairs[-1][i]) <= point[i] <= max(current[i], pairs[-1][i])
                                    for point in pairs for i in (0, 1)), "Original ER outline curve overshoots")
                    current = pairs[-1]; points.extend(pairs); offset = command.end()
                require(points and offset == len(path.get("d", "")), "Original ER outline is incomplete")
                xs, ys = [p[0] for p in points], [p[1] for p in points]
                rectangles.append(dict(x=min(xs), y=min(ys), width=max(xs)-min(xs), height=max(ys)-min(ys)))
                continue
            match = re.fullmatch(r"M(" + NUMBER + r"),(" + NUMBER + r") H(" + NUMBER
                                 + r") V(" + NUMBER + r") H(" + NUMBER + r") Z", path.get("d", ""))
            require(tag(path) == "path" and not path.get("transform") and match is not None,
                    "Refused ER trial outer path is unmeasured")
            left, top, right, bottom, close_x = map(float, match.groups())
            require(left == close_x, "Refused ER trial outer path does not close its rectangle")
            rectangles.append(dict(x=left, y=top, width=right-left, height=bottom-top))
        bounds(table.get("outer"), require)
        require(all(same(box, table["outer"]) for box in rectangles),
                "Refused ER trial outer width or height differs from saved paths")
        actual_fonts = []
        for word, role in [(headings[0], "heading"), *[(word, "body") for column in columns for word in column]]:
            if not "".join(word.itertext()).strip():
                continue
            leaves = [element for element in word.iter() if tag(element) == "tspan" and not len(element) and element.text]
            for leaf in leaves or [word]:
                value = font(leaf, role)
                if value not in actual_fonts:
                    actual_fonts.append(value)
        observed = table.get("fonts")
        require(isinstance(observed, list) and all(isinstance(value, dict) for value in observed),
                "Refused ER trial fonts are incomplete")
        normalized = [{**value, "family": value.get("family", "").strip("\"'")} for value in observed]
        sort = lambda values: sorted(values, key=lambda value: json.dumps(value, sort_keys=True))
        require(same(sort(actual_fonts), sort(normalized)),
                "Refused ER trial typography differs from saved styles")
    validate_immutable_xml(root,measured,require)
    return measured


def validate_input_measurements(root, measured, source, require):
    """Bind independent word and relationship measurements to restored XML."""
    records, edges, _ = source_records(source, require)
    inputs = measured.get("inputs")
    require(isinstance(inputs, dict) and isinstance(inputs.get("tables"), list)
            and len(inputs["tables"])==len(records) and all(isinstance(row,dict) for row in inputs["tables"])
            and {row.get("name") for row in inputs["tables"]} == set(records),
            "Original ER width inputs omit a source table")
    tables = {table["name"]: table for table in inputs["tables"]}
    saved = {table["name"]: table for table in measured["tables"]}
    elements = list(root.iter())
    parents = {child: parent for parent in elements for child in parent}
    nodes = [element for element in elements if tag(element) == "g" and "node" in classes(element)]
    computed_font = typography(root, require)
    check_paint = paint_reader(root, require)

    def translated(element):
        x = y = 0
        while element is not None:
            value = element.get("transform", "")
            if value:
                match = re.fullmatch(r"translate\((" + NUMBER + r")[ ,]+(" + NUMBER + r")\)", value)
                require(match is not None, "Original ER input transform is unsupported")
                x += float(match[1]); y += float(match[2])
            element = parents.get(element)
        return x, y

    all_strokes = []
    for node, name in zip(nodes, saved):
        table = tables[name]
        box = table.get("rootBox"); bounds(box, require)
        outers=[element for element in node if "outer-path" in classes(element)]
        require(len(outers)==1,"Original ER outer group is ambiguous")
        x, y = translated(outers[0])
        outer = saved[name]["outer"]
        require(same(box, {**outer, "x":outer["x"]+x, "y":outer["y"]+y}),
                "Original ER root box differs from its saved table transform")
        groups = [element for element in node if "label" in classes(element)]
        expected_words = [("heading", -1, name)]
        expected_words.extend((role, i, "".join(group.itertext())) for role in ROLES
                              for i,group in enumerate(group for group in groups if role in classes(group)))
        words = table.get("words")
        require(isinstance(words, list) and all(isinstance(word,dict) for word in words)
                and [(word.get("kind"),word.get("row"),word.get("text")) for word in words] == expected_words,
                "Original ER legal word inventory differs from source fields")
        for word in words:
            role = "name" if word["kind"] == "heading" else word["kind"]
            matching = [group for group in groups if role in classes(group)]
            group = matching[0 if word["row"] == -1 else word["row"]]
            leaves = [element for element in group.iter() if tag(element) == "tspan" and not len(element)]
            runs = word.get("runs"); segments = word.get("segments")
            require(isinstance(runs, list) and isinstance(segments, list), "Original ER word measurements are incomplete")
            if not word["text"].strip():
                require(not runs and not segments and word.get("width") == 0, "An empty ER field has invented word ink")
                continue
            # The focused receipt manuscripts use ASCII tokens. Their byte,
            # code-point and UTF-16 offsets agree; a new vocabulary needs an
            # explicit grapheme contract before this offline reader accepts it.
            require(word["text"].isascii(), "Original ER word vocabulary is outside the focused receipt scope")
            require(len(runs) == len(leaves) and all(isinstance(run,dict) for run in runs)
                    and "".join(run.get("text", "") for run in runs) == word["text"],
                    "Original ER word runs omit or replace source text")
            offset = 0
            for run, leaf in zip(runs, leaves):
                expected_font = computed_font(leaf, "body"); expected_font.pop("role")
                observed_font = dict(run.get("font", {}))
                if "family" in observed_font:
                    observed_font["family"] = observed_font["family"].strip("\"'")
                require(type(run.get("start")) is int and run["start"] == offset and run["text"] == (leaf.text or "") and same(observed_font, expected_font),
                        "Original ER word font or source offset differs")
                offset += len(run["text"])
            value=word["text"]
            cuts=[0]+[i for i in range(1,len(value)) if value[i-1].isspace() or value[i-1] in ",(:_-"
                      or ((value[i-1].islower() or value[i-1].isdigit()) and value[i].isupper())
                      or (value[i-1].isupper() and value[i].isupper() and i+1<len(value) and value[i+1].islower())]+[len(value)]
            require(len(segments)==len(cuts)-1,"Original ER legal word boundary inventory differs")
            position = 0
            for segment, expected_end in zip(segments,cuts[1:]):
                require(isinstance(segment,dict),"Original ER word segment is malformed")
                end = segment.get("end")
                require(type(end) is int and type(segment.get("start")) is int and segment["start"] == position and end==expected_end
                        and segment.get("text") == word["text"][position:end], "Original ER word segments are incomplete")
                slices = segment.get("slices")
                require(isinstance(slices, list) and slices and all(isinstance(item,dict) and type(item.get("width")) in (int,float)
                        and math.isfinite(item["width"]) and item["width"] >= 0 for item in slices)
                        and "".join(item.get("text", "") for item in slices) == segment["text"]
                        and same(segment.get("width"), sum(item["width"] for item in slices)),
                        "Original ER word slice width differs")
                expected_slices=[]
                for run in runs:
                    a,b=max(position,run["start"]),min(end,run["start"]+len(run["text"]))
                    if a<b:
                        expected_slices.append(dict(start=a,end=b,text=value[a:b],font=run["font"]))
                require([{key:item.get(key) for key in ("start","end","text","font")} for item in slices]==expected_slices,
                        "Original ER word slices differ from saved styled runs")
                position = end
            require(position == len(word["text"]) and same(word.get("width"), max(segment["width"] for segment in segments)),
                    "Original ER whole-word width differs from its complete segments")
        require(same(table.get("wholeWordWidth"), max(word["width"] for word in words)),
                "Original ER table whole-word maximum differs")
        paths = [path for group in node if classes(group) & {"outer-path", "divider"} for path in group if tag(path) == "path"]
        rules = table.get("rules")
        require(isinstance(rules, list) and len(rules) == len(paths), "Original ER rule inventory differs")
        for rule, path in zip(rules, paths):
            require(attributes(rule.get("attributes"), require) == path.attrib
                    and type(rule.get("strokeWidth")) in (int,float) and math.isfinite(rule["strokeWidth"])
                    and rule["strokeWidth"] >= 0, "Original ER rule width or attributes differ")
            require(same(rule["strokeWidth"],check_paint(path,rule.get("paint"))),
                    "Original ER rule width differs from saved CSS")
            all_strokes.append(rule["strokeWidth"])
    relations = inputs.get("relationships"); captions = inputs.get("captions")
    paths = [element for element in elements if tag(element) == "path" and element.get("data-edge") == "true"]
    require(isinstance(relations,list) and isinstance(captions,list) and len(relations) == len(paths) == len(edges)
            and len(captions) == len(edges) and all(isinstance(row,dict) for row in relations+captions),
            "Original ER relationship inventory differs")
    ids = [f"id_entity-{a}-{list(records).index(a)}_entity-{b}-{list(records).index(b)}_{i}"
           for i,(a,b,*_) in enumerate(edges)]
    require([row.get("id") for row in relations] == ids and {row.get("id") for row in captions} == set(ids),
            "Original ER relationship ownership differs")
    for row, path, (start,end,start_card,end_card,line,_caption) in zip(relations, paths, edges):
        require(attributes(row.get("attributes"),require) == path.attrib
                and row.get("from",{}).get("name") == start and row.get("to",{}).get("name") == end,
                "Original ER route or endpoint ownership differs")
        require(("edge-pattern-dashed" in classes(path)) == (line==".."),
                "Original ER relationship line meaning differs")
        width=check_paint(path,row.get("paint"))
        require(same(row.get("strokeWidth"),width) and 0<width<=3,
                "Original ER route stroke differs from saved CSS")
        commands=path_commands(path.get("d"),require)
        require(sum(command=="M" for command,_ in commands)==1,"Original ER route has disconnected subpaths")
        dx,dy=translated(path)
        endpoints=[dict(x=point[0]+dx,y=point[1]+dy) for point in (commands[0][1][0],commands[-1][1][-1])]
        require(endpoints[1]["x"]>endpoints[0]["x"],"Original ER route does not preserve LR endpoint order")
        minimum = 8
        for position,(side, owner, cardinality) in enumerate((("start","from",start_card),("end","to",end_card))):
            marker = row.get(side,{}); referenced = [element for element in elements if tag(element) == "marker" and element.get("id") == marker.get("id")]
            require(len(referenced) == 1 and attributes(marker.get("attributes"),require) == referenced[0].attrib
                    and len(marker.get("parts",[])) == len(referenced[0]), "Original ER marker definition differs")
            definition=referenced[0]
            reference=re.fullmatch(r'url\(["\']?#([^"\')]+)["\']?\)',path.get("marker-"+side,""))
            require(reference is not None and reference[1]==marker["id"] and cardinality in CARDINALITY
                    and classes(definition)=={"marker","er",CARDINALITY[cardinality]}
                    and marker.get("classes")==definition.get("class","").split(),
                    "Original ER marker cardinality or ownership differs from source")
            spec=MARKER_SPECS[CARDINALITY[cardinality]][position]
            require(all(scalar(definition.get(name),require)==value
                        for name,value in zip(("refX","refY","markerWidth","markerHeight"),spec[:4]))
                    and definition.get("orient")=="auto" and not definition.get("viewBox") and not definition.get("transform"),
                    "Original ER marker coordinate system differs")
            units=definition.get("markerUnits","strokeWidth")
            require(units in ("strokeWidth","userSpaceOnUse") and marker.get("units")==units
                    and same(marker.get("unit"),width if units=="strokeWidth" else 1)
                    and same(marker.get("refX"),spec[0]) and same(marker.get("refY"),spec[1]),
                    "Original ER marker units or reference differ")
            glyphs=[element for element in definition if tag(element)=="path"]
            circles=[element for element in definition if tag(element)=="circle"]
            require(len(glyphs)==1 and len(circles)==int(spec[5] is not None)
                    and len(definition)==1+len(circles)
                    and path_commands(glyphs[0].get("d"),require,"MLQ")==path_commands(spec[4],require,"MLQ"),
                    "Original ER marker glyph differs from its cardinality")
            if circles:
                require(tuple(scalar(circles[0].get(key),require) for key in ("cx","cy","r"))==spec[5],
                        "Original ER marker circle differs from its cardinality")
            for part, element in zip(marker["parts"],referenced[0]):
                require(part.get("tag") == tag(element) and attributes(part.get("attributes"),require) == element.attrib,
                        "Original ER marker part differs")
                b=marker_box(element,require)
                require(same(part.get("box"),b),"Original ER marker bounds differ from saved geometry")
                stroke_width=check_paint(element,part.get("paint"))
                style=part["paint"]
                factor=1 if tag(element)=="circle" or style["linejoin"]!="miter" else style["miterlimit"]
                require(style["linejoin"] in ("miter","round","bevel") and style["linecap"] in ("butt","round","square")
                        and 0<=stroke_width<=16 and 1<=factor<=16,"Original ER marker stroke extent is unsupported")
                pad=stroke_width/2*factor
                unit=marker["unit"]
                projected=dict(left=(b["x"]-pad-spec[0])*unit,top=(b["y"]-pad-spec[1])*unit,
                               right=(b["x"]+b["width"]+pad-spec[0])*unit,
                               bottom=(b["y"]+b["height"]+pad-spec[1])*unit)
                require(same(part.get("pad"),pad) and same(part.get("projected"),projected),
                        "Original ER marker projection differs from saved geometry and paint")
            extent = max(0,*[(part["projected"]["right"] if side == "start" else -part["projected"]["left"]) for part in marker["parts"]])
            gap = row[owner].get("gap")
            point=endpoints[position]; box=tables[row[owner]["name"]]["rootBox"]
            expected_gap=point["x"]-box["x"]-box["width"] if position==0 else box["x"]-point["x"]
            require(same(marker.get("extent"),extent) and type(gap) in (int,float) and math.isfinite(gap) and -.1 <= gap <= 24,
                    "Original ER marker projection or endpoint gap differs")
            require(same(row[owner].get("point"),point) and same(gap,expected_gap)
                    and abs((point["y"]-box["y"]-box["height"]/2)/box["height"])<.48,
                    "Original ER endpoint gap differs from saved route and table")
            minimum += extent + gap
        require(same(row.get("minimumWidth"),minimum), "Original ER marker corridor sum differs")
        all_strokes.append(row["strokeWidth"])
    for caption in captions:
        edge_index=ids.index(caption["id"])
        matching=[element for element in elements if tag(element)=="g" and "edgeLabel" in classes(element)
                  and any(child.get("data-id")==caption["id"] for child in element.iter())]
        require(len(matching)==1 and attributes(caption.get("attributes"),require)==matching[0].attrib
                and caption.get("text")==edges[edge_index][-1]
                and "".join(matching[0].itertext()).strip()==caption["text"], "Original ER caption differs from source or saved XML")
        bounds(caption.get("box"),require)
        leaves=[element for element in matching[0].iter() if tag(element)=="tspan" and not len(element) and element.text]
        font_rows=caption.get("fonts")
        require(isinstance(font_rows,list) and len(font_rows)==len(leaves),"Original ER caption fonts are incomplete")
        for row,leaf in zip(font_rows,leaves):
            expected_font=computed_font(leaf,"body");expected_font.pop("role")
            actual_font=dict(row.get("font",{}))
            if "family" in actual_font:
                actual_font["family"]=actual_font["family"].strip("\"'")
            require(row.get("text")==leaf.text and same(actual_font,expected_font),
                    "Original ER caption font differs from saved XML")
        backgrounds=[element for element in matching[0].iter() if tag(element)=="rect" and "background" in classes(element)]
        require(len(backgrounds)==1,"Original ER caption background is ambiguous")
        background=backgrounds[0];dx,dy=translated(background)
        bx,by,bw,bh=[scalar(background.get(key),require) for key in ("x","y","width","height")]
        observed=caption["box"]
        require(bw>0 and bh>0 and observed["x"]<=bx+dx+.0002 and observed["y"]<=by+dy+.0002
                and observed["x"]+observed["width"]>=bx+dx+bw-.0002
                and observed["y"]+observed["height"]>=by+dy+bh-.0002,
                "Original ER caption bounds omit saved background geometry")
    require(same(inputs.get("maxStrokeWidth"),max(all_strokes)), "Original ER maximum rule width differs")
    return inputs


def validate_width_trial_evidence(pair, identities, require, read):
    measurements = pair["after"].get("widthBudgetMeasurements")
    trials = pair["after"].get("native", {}).get("trials", [])
    require(isinstance(measurements, dict) and type(measurements.get("schemaVersion")) is int and measurements["schemaVersion"] == 1
            and measurements.get("scope") == "actual-refused-trial-before-rollback"
            and measurements.get("hookRestored") is True
            and measurements.get("sourceSHA256") == sha256(pair["source"].encode()).hexdigest(),
            "Actual refused ER trial evidence is missing")
    raw = json.loads(read(measurements.get("captureFile"), measurements.get("captureSHA256"), svg=False))
    require(raw.get("hookUnchanged") is True and raw.get("errors") == [],
            "Refused ER trial capture failed or its observer changed")
    calls, snapshots = measurements.get("calls"), measurements.get("snapshots")
    require(isinstance(calls, list) and all(isinstance(call,dict) and type(call.get("index")) is int
                and isinstance(call.get("id"),str) and call["id"] and isinstance(call.get("source"),str) for call in calls)
            and len(calls) == len(trials) and calls == raw.get("calls")
            and [call.get("index") for call in calls] == list(range(len(calls)))
            and len({call.get("id") for call in calls}) == len(calls),
            "Refused ER trial renderer call order differs")
    require(isinstance(snapshots, list) and all(isinstance(snapshot,dict) and type(snapshot.get("ordinal")) is int for snapshot in snapshots)
            and isinstance(raw.get("snapshots"), list)
            and len(snapshots) == len(raw["snapshots"])
            and [snapshot.get("ordinal") for snapshot in snapshots] == list(range(len(snapshots))),
            "Refused ER trial snapshot order is incomplete")
    validated_inputs={}
    saved_fields={"svgFile","svgSHA256","reopened","restoredSvgFile","restoredSvgSHA256","restoredReopened"}
    for snapshot, original in zip(snapshots, raw["snapshots"]):
        index = snapshot.get("renderIndex")
        require(type(index) is int and 0 <= index < len(calls)
                and snapshot.get("renderId") == calls[index]["id"]
                and isinstance(original,dict) and "error" not in original
                and {key: value for key, value in snapshot.items() if key not in saved_fields}
                == {key: value for key, value in original.items() if key not in ("svg","restoredSvg")},
                "Refused ER trial snapshot is attached to a different renderer call")
        content = read(snapshot.get("svgFile"), snapshot.get("svgSHA256"), svg=False)
        require(content.decode() == original.get("svg") and same(snapshot.get("live"), snapshot.get("reopened")),
                "Refused ER trial saved bytes or reopened measurements differ")
        restored_content=read(snapshot.get("restoredSvgFile"),snapshot.get("restoredSvgSHA256"),svg=False)
        require(restored_content.decode()==original.get("restoredSvg")
                and same(snapshot.get("restoredLive"),snapshot.get("restoredReopened")),
                "Original ER input saved bytes or reopened measurements differ")
        root = ET.fromstring(content)
        restored_root=ET.fromstring(restored_content)
        validate_immutable_xml(root,snapshot["reopened"],require)
        validate_immutable_xml(restored_root,snapshot["restoredReopened"],require)
        if trials[index].get("erWidthBudget") is not None:
            require(calls[index]["source"]==pair["source"]==trials[index]["erWidthBudget"].get("source"),
                    "Refused ER trial was rendered from a different source")
            validate_trial_xml(root, snapshot["reopened"], calls[index]["source"], require)
            validate_trial_xml(restored_root,snapshot["restoredReopened"],calls[index]["source"],require,stacked=False)
            validated_inputs[snapshot["ordinal"]]=validate_input_measurements(
                restored_root,snapshot["restoredReopened"],calls[index]["source"],require)
    expected = []
    for index, trial in enumerate(trials):
        budget = trial.get("erWidthBudget")
        if budget is None:
            continue
        require(isinstance(budget,dict) and budget.get("topology") in ("three-table-branch","four-table-continuation"),
                "Refused ER trial topology is unsupported")
        require(calls[index].get("completed") is True and trial.get("rendered") is True
                and calls[index].get("source") == pair["source"] == budget.get("source"),
                "Refused ER trial was rendered from a different source")
        matching = [snapshot for snapshot in snapshots if snapshot["renderIndex"] == index]
        require(len(matching) == (1 if budget["topology"] == "three-table-branch" else 2),
                "Refused ER trial minimum-width attempt is missing or ambiguous")
        snapshot = matching[-1]
        require(snapshot["reopened"]["immutable"]==snapshot["restoredReopened"]["immutable"],
                "Refused ER minimum trial changed caption ownership or relationship paint")
        actual = {table["name"]: table for table in snapshot["reopened"]["tables"]}
        original={table["name"]:table for table in snapshot["restoredReopened"]["tables"]}
        inputs=validated_inputs[snapshot["ordinal"]]
        words={table["name"]:table for table in inputs["tables"]}
        require(set(actual) == {table["name"] for table in budget["tables"]},
                "Refused ER trial budget table inventory differs")
        pt = .75 * pair["request"].get("plannedScale", 1)
        for table in budget["tables"]:
            measured = actual[table["name"]]
            fonts = [{**{key: value for key, value in font.items() if key != "sizePx"},
                      "sizePt": font["sizePx"] * pt} for font in measured["fonts"]]
            sort = lambda values: sorted(values, key=lambda value: json.dumps(value, sort_keys=True))
            require(same(table["minimumWidthPt"], measured["outer"]["width"] * pt)
                    and table["records"] == measured["records"] and same(sort(table["fonts"]), sort(fonts)),
                    "ER width budget differs from its actual measured trial")
            require(same(table.get("wholeWordMinimumPt"),words[table["name"]]["wholeWordWidth"]*pt)
                    and original[table["name"]]["records"]==measured["records"]
                    and same(sort(original[table["name"]]["fonts"]),sort(measured["fonts"])),
                    "ER width budget word or original font differs from actual measured input")
        # The measured route owners determine the rank partition and each
        # corridor's membership; no budget grouping chooses its own evidence.
        outgoing={name:[] for name in actual}; incoming={name:[] for name in actual}
        for edge in inputs["relationships"]:
            outgoing[edge["from"]["name"]].append(edge); incoming[edge["to"]["name"]].append(edge)
        hubs=[name for name in actual if len(outgoing[name])==2 and not incoming[name]]
        require(len(hubs)==1,"Original ER branch hub is ambiguous")
        hub=hubs[0];ranks={hub:0,**{edge["to"]["name"]:1 for edge in outgoing[hub]}}
        continuing=[edge for edge in inputs["relationships"] if edge["from"]["name"]!=hub]
        if len(actual)==4:
            require(len(continuing)==1 and continuing[0]["from"]["name"] in ranks and continuing[0]["to"]["name"] not in ranks,
                    "Original ER continuation ownership differs")
            ranks[continuing[0]["to"]["name"]]=2
        else:
            require(len(actual)==3 and not continuing,"Original ER branch inventory differs")
        require(set(ranks)==set(actual) and all(table.get("rank")==ranks[table["name"]] for table in budget["tables"]),
                "ER width budget rank ownership differs from original relationships")
        corridors=[]
        for corridor_index in range(len(actual)-2):
            edges=[edge for edge in inputs["relationships"] if ranks[edge["from"]["name"]]==corridor_index]
            labels=[label for label in inputs["captions"] if label["id"] in {edge["id"] for edge in edges}]
            require(edges and len(labels)==len(edges),"Original ER corridor inventory is incomplete")
            policy=88 if len(actual)==3 else 64
            allowance=48*max(1,inputs["maxStrokeWidth"]) if len(actual)==3 else 12
            caption=max(label["box"]["width"]+allowance for label in labels)
            marker=max(edge["minimumWidth"] for edge in edges)
            corridors.append(dict(index=corridor_index,policyMinimumPt=policy*pt,captionMinimumPt=caption*pt,
                                  markerMinimumPt=marker*pt,minimumWidthPt=max(policy,caption,marker)*pt))
        require(same(budget.get("corridors"),corridors),"ER width budget corridor differs from actual measured input")
        expected.append(dict(trialIndex=index, strategy=trial["strategy"], renderId=calls[index]["id"],
                             snapshotOrdinal=snapshot["ordinal"], svgFile=snapshot["svgFile"], svgSHA256=snapshot["svgSHA256"],
                             restoredSvgFile=snapshot["restoredSvgFile"],restoredSvgSHA256=snapshot["restoredSvgSHA256"],
                             corridors=corridors))
    require(same(measurements.get("bindings"),expected), "Refused ER trial bindings differ from actual call order")
