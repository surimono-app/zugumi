"""Independently recompute the meaning and counts of native label audit records.

Bun supplies only standard Unicode grapheme segmentation and character classes;
no Zugumi implementation is loaded. Python checks source intents, exact visible
text, legal break positions and all aggregates. SVG-to-row correspondence is a
separate browser proof; this function never silently replaces measured evidence.
"""
from collections import Counter
from functools import lru_cache
from html.entities import html5
import json
import re
import subprocess

MAX_LABELS = 128
MAX_LABEL = 2048
MAX_ROWS = 64
ROLES = {'node', 'group', 'edge', 'condition'}
KINDS = {'stateDiagram', 'stateDiagram-v2', 'sequenceDiagram'}
REASONS = {'unsupported-diagram', 'audit-limit', 'unsupported-source',
           'unmeasurable-lines', 'rendered-label-unmatched',
           'ambiguous-source-label', 'source-label-unmatched'}

# The JSON input is passed on stdin, never interpolated into executable code.
# Bit flags: space, Latin letter (+ marks), number, lower, upper, punctuation/symbol.
UNICODE = r'''
const input=JSON.parse(await Bun.stdin.text());
const segmenter=new Intl.Segmenter('ja',{granularity:'grapheme'});
const rows=input.map(text=>[...segmenter.segment(text)].map(({segment:s})=>[
 s, Number(/^\s+$/u.test(s)) | (Number(/^\p{Script=Latin}\p{M}*$/u.test(s))<<1)
  | (Number(/^\p{N}$/u.test(s))<<2) | (Number(/^\p{Ll}/u.test(s))<<3)
  | (Number(/^\p{Lu}/u.test(s))<<4) | (Number(/^[\p{P}\p{S}]/u.test(s))<<5)
]));
process.stdout.write(JSON.stringify(rows));
'''


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def utf16_length(value):
    return len(value.encode('utf-16-le', errors='surrogatepass')) // 2


@lru_cache(maxsize=128)
def unicode_rows(texts):
    """One bounded Unicode query per distinct audit, reused across paper proofs."""
    try:
        completed = subprocess.run(['bun', '-e', UNICODE], input=json.dumps(texts),
                                   capture_output=True, text=True, check=True, timeout=15)
        rows = json.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as error:
        raise ValueError('readability: Bun Unicode segmentation is unavailable') from error
    require(isinstance(rows, list) and len(rows) == len(texts), 'readability: Unicode row inventory')
    result = []
    for text, row in zip(texts, rows):
        require(isinstance(row, list), 'readability: Unicode segments')
        require(all(isinstance(item, list) and len(item) == 2 and isinstance(item[0], str)
                    and item[0] and integer(item[1]) and 0 <= item[1] < 64 for item in row),
                'readability: Unicode segment classes')
        require(''.join(item[0] for item in row) == text, 'readability: Unicode text changed')
        result.append(tuple((glyph, flags) for glyph, flags in row))
    return tuple(result)


def explicit_lines(value, label):
    normalized = re.sub(r'<br\s*/?\s*>', '\n', value, flags=re.I)
    normalized = re.sub(r'\r\n?', '\n', normalized)
    require(not re.search(r'</?[a-z][^>]*>', normalized, re.I), label + ': unsupported label markup')
    normalized = re.sub(r'ﬂ°(°?)([a-zA-Z0-9_]+)¶ß',
                        lambda match: '&' + ('#' if match[1] else '') + match[2] + ';', normalized)

    def decode(match):
        entity, bare_number = match.groups()
        if bare_number is not None or entity.startswith('#'):
            value = int(bare_number) if bare_number is not None else (
                int(entity[2:], 16) if entity.lower().startswith('#x') else int(entity[1:]))
            require(0 < value <= 0x10ffff and not 0xd800 <= value <= 0xdfff,
                    label + ': invalid character reference')
            return chr(value)
        # Decode exactly one complete entity, without HTML parser error recovery.
        decoded = html5.get(entity + ';')
        require(decoded is not None, label + ': unknown character reference')
        return decoded

    decoded = re.sub(r'&(#x[\da-f]+|#\d+|[a-z][a-z\d]*);|#(\d+);', decode, normalized, flags=re.I)
    lines = decoded.split('\n')
    require(len(lines) <= MAX_ROWS, label + ': authored row limit')
    return lines


def source_signature(value, complete, label):
    require(isinstance(value, str) and len(value) <= 1048576, label + ': source signature')
    if not value:
        require(not complete, label + ': complete audit lacks source signature')
        return Counter()
    try:
        encoded = json.loads(value)
    except (ValueError, TypeError) as error:
        raise ValueError(label + ': invalid source signature') from error
    require(isinstance(encoded, list) and len(encoded) == 2 and isinstance(encoded[0], str)
            and encoded[0] in KINDS and isinstance(encoded[1], list)
            and len(encoded[1]) <= MAX_LABELS, label + ': source signature inventory')
    result = Counter()
    for entry in encoded[1]:
        require(isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str)
                and entry[0] in ROLES and isinstance(entry[1], str), label + ': source label signature')
        try:
            intent = json.loads(entry[1])
        except (ValueError, TypeError) as error:
            raise ValueError(label + ': invalid source label intent') from error
        require(isinstance(intent, list) and len(intent) == 3, label + ': source label intent')
        glyphs, hard, spaces = intent
        require(isinstance(glyphs, list) and 0 < len(glyphs) <= MAX_LABEL
                and all(isinstance(glyph, str) and glyph for glyph in glyphs)
                and utf16_length(''.join(glyphs)) <= MAX_LABEL, label + ': source glyph inventory')
        for boundaries in (hard, spaces):
            require(isinstance(boundaries, list) and all(integer(offset) and 0 <= offset <= len(glyphs) for offset in boundaries)
                    and boundaries == sorted(set(boundaries)), label + ': source line boundaries')
        result[(entry[0], tuple(glyphs), tuple(hard), tuple(spaces))] += 1
    return result


def label_intent(paragraphs, segments):
    glyphs, hard, spaces = [], set(), set()
    for index, paragraph in enumerate(paragraphs):
        for glyph, flags in segments[paragraph]:
            if flags & 1:
                spaces.add(len(glyphs))
            else:
                glyphs.append((glyph, flags))
        if index + 1 < len(paragraphs):
            hard.add(len(glyphs))
    return glyphs, hard, spaces


def inside_word(left, right, following):
    if not left & 2 or not right & 2:
        return bool(left & 4 and right & 4)
    if left & 8 and right & 16:
        return False
    if left & 16 and right & 16 and following & 8:
        return False
    return True


def measured_counts(glyphs, hard, spaces, rows):
    def flags(index):
        return glyphs[index][1] if 0 <= index < len(glyphs) else 0

    def natural_boundary(offset):
        if offset in hard or offset in spaces:
            return True
        left, right, following = flags(offset - 1), flags(offset), flags(offset + 1)
        if left & 32 or right & 32:
            return True
        if left & 2 and right & 2:
            return not inside_word(left, right, following)
        return bool(left & 4 and right & 2 or left & 2 and right & 4)

    offset = run = splits = 0
    stacked = False
    for index, row in enumerate(rows):
        run = (1 if natural_boundary(offset) else run + 1) if len(row) == 1 else 0
        stacked = stacked or run >= 3
        offset += len(row)
        if row and index + 1 < len(rows) and offset not in hard and offset not in spaces:
            splits += int(inside_word(flags(offset - 1), flags(offset), flags(offset + 1)))
    return splits, stacked


def validate_readability(audit, label):
    """Validate an optional audit without treating unknown coverage as zero."""
    if audit is None:
        return None
    try:
        return _validate_readability(audit, label)
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError(label + ': malformed readability evidence') from error


def _validate_readability(audit, label):
    require(isinstance(audit, dict) and isinstance(audit['complete'], bool), label + ': audit completeness')
    for name in ('measuredLabels', 'unmeasuredLabels', 'wordSplitLabels', 'wordSplits', 'stackedLabels'):
        require(integer(audit[name]) and audit[name] >= 0, label + ': audit ' + name)
    details, reasons = audit['details'], audit['reasons']
    require(isinstance(details, list) and len(details) == audit['measuredLabels'] <= MAX_LABELS,
            label + ': measured label inventory')
    require(audit['unmeasuredLabels'] <= MAX_LABELS + 1, label + ': unmeasured label limit')
    require(isinstance(reasons, list) and all(isinstance(reason, str) and reason in REASONS for reason in reasons)
            and len(set(reasons)) == len(reasons), label + ': unknown coverage reasons')
    require((audit['unmeasuredLabels'] == 0 and not reasons) if audit['complete'] else bool(reasons),
            label + ': inconsistent audit coverage')
    source = source_signature(audit['signature'], audit['complete'], label)
    if not audit['signature']:
        require(not details and audit['unmeasuredLabels'] == 0
                and any(reason in ('unsupported-diagram', 'audit-limit') for reason in reasons),
                label + ': missing source intent')
    prepared, texts = [], set()
    for detail in details:
        require(isinstance(detail, dict) and isinstance(detail['role'], str) and detail['role'] in ROLES,
                label + ': measured label role')
        require(isinstance(detail['label'], str) and utf16_length(detail['label']) <= MAX_LABEL,
                label + ': measured authored label')
        require(isinstance(detail['lines'], list) and 0 < len(detail['lines']) <= MAX_ROWS
                and all(isinstance(line, str) for line in detail['lines'])
                and utf16_length(''.join(detail['lines'])) <= MAX_LABEL, label + ': measured visible rows')
        require(integer(detail['wordSplits']) and detail['wordSplits'] >= 0
                and isinstance(detail['stacked'], bool), label + ': measured label counts')
        paragraphs = explicit_lines(detail['label'], label)
        prepared.append((detail, paragraphs))
        texts.update(paragraphs)
        texts.update(detail['lines'])
    ordered = tuple(sorted(texts))
    segments = dict(zip(ordered, unicode_rows(ordered))) if ordered else {}
    seen = Counter()
    total_splits = broken_labels = total_stacked = 0
    for detail, paragraphs in prepared:
        glyphs, hard, spaces = label_intent(paragraphs, segments)
        require(bool(glyphs), label + ': empty measured label')
        rows = [[item for item in segments[line] if not item[1] & 1] for line in detail['lines']]
        require(''.join(glyph for row in rows for glyph, _ in row) == ''.join(glyph for glyph, _ in glyphs),
                label + ': visible rows changed authored text')
        key = (detail['role'], tuple(glyph for glyph, _ in glyphs), tuple(sorted(hard)), tuple(sorted(spaces)))
        seen[key] += 1
        require(seen[key] <= source[key], label + ': measured label differs from source signature')
        splits, stacked = measured_counts(glyphs, hard, spaces, rows)
        require(detail['wordSplits'] == splits and detail['stacked'] is stacked,
                label + ': recomputed line-break counts differ')
        total_splits += splits
        broken_labels += int(splits > 0)
        total_stacked += int(stacked)
    require(audit['wordSplits'] == total_splits and audit['wordSplitLabels'] == broken_labels
            and audit['stackedLabels'] == total_stacked, label + ': recomputed audit counts differ')
    if audit['complete']:
        require(source == seen, label + ': complete audit omitted source labels')
    else:
        require(audit['unmeasuredLabels'] >= sum((source - seen).values()), label + ': missing labels reported as measured')
    return audit
