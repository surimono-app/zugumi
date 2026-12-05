"""Reconcile RC19 DOM ink counts with the archived SVG checker, without edits."""
from copy import deepcopy
import xml.etree.ElementTree as ET


def with_legacy_empty_row_count(raw, row, label):
    # The archived checker counts every non-whitespace XML text run. The DOM
    # producer counts only runs whose measured bounding box has positive width.
    # Keep the archived checks intact and reconcile only proved U+200B rows in
    # an isolated copy of the expected count. Raw bytes and all other fields
    # (including complete text, geometry and physical font size) are unchanged.
    if 'messages' not in row or 'geometry' not in row or 'labelCount' not in row:
        return row
    root = ET.fromstring(raw)
    tag = lambda element: element.tag.rsplit('}', 1)[-1]
    parents = {child: parent for parent in root.iter() for child in parent}

    def chain(element):
        while element is not None:
            yield element
            element = parents.get(element)

    def outside_defs(element):
        return not any(tag(parent) == 'defs' for parent in chain(element))

    runs = [element for element in root.iter() if tag(element) in ('text', 'tspan')
            and outside_defs(element) and (element.text or '').strip()]
    blank_owners = [element for element in root.iter() if tag(element) == 'text'
                    and outside_defs(element) and ''.join(element.itertext()) == '\u200b']
    zero_runs = []
    for element in runs:
        if len(element) or element.text != '\u200b':
            continue
        owner = next((parent for parent in chain(element) if tag(parent) == 'text'), None)
        if owner not in blank_owners:
            continue
        for parent in chain(element):
            if any(parent.get(key) is not None for key in ('textLength', 'lengthAdjust', 'style')):
                raise ValueError(label + ': empty text has an unmeasured width override')
            if any(parent.get(key) not in (None, 'normal', '0', '0px')
                   for key in ('letter-spacing', 'word-spacing')):
                raise ValueError(label + ': empty text has nonzero spacing')
        zero_runs.append(element)
    actual_blanks = [element.get('class') for element in blank_owners]
    if ('blankRows' in row or zero_runs) and row.get('blankRows') != actual_blanks:
        raise ValueError(label + ': saved invisible rows differ from DOM blank-row receipt')
    if not zero_runs:
        return row
    if len(runs) - len(zero_runs) != row['labelCount']:
        raise ValueError(label + ': saved visible run count differs from DOM ink count')
    adapted = deepcopy(row)
    adapted['labelCount'] += len(zero_runs)
    return adapted
