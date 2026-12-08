import { sequenceCaptionsAvoidSequenceInk } from "zugumi-source/native-sequence-caption-ink";
import { fitSequenceRetainedTextBoxes } from "zugumi-source/native-sequence-participants";
import { sequenceMessageSource } from "zugumi-source/native-sequence-self-clearance";
import {
  clearSequenceKeywordTab,
  sequenceTabClearanceAdmitted,
  sequenceTabFrameContacts,
} from "zugumi-source/native-sequence-tab-clearance";
import { measureSequenceTabInsets } from "zugumi-source/native-sequence-tabs";
import type { PaperInput } from "zugumi-source/paper";

// Diagnostic only: replay the production predicates on a copy of a final SVG.
// No source module, saved evidence, or public candidate is changed by this probe.
function surroundings(svg: SVGSVGElement) {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  for (const tab of copy.querySelectorAll("polygon.labelBox"))
    tab.removeAttribute("points");
  for (const word of copy.querySelectorAll("text.labelText"))
    for (const element of [word, ...word.querySelectorAll("*")]) {
      element.removeAttribute("x");
      element.removeAttribute("y");
    }
  return copy.outerHTML;
}

function paintedBox(svg: SVGSVGElement, element: SVGGraphicsElement) {
  const root = svg.getCTM(), matrix = element.getCTM();
  if (!root || !matrix) throw Error("Unmeasured diagnostic coordinate system");
  const m = root.inverse().multiply(matrix), b = element.getBBox();
  const corners = [
    [b.x, b.y], [b.x + b.width, b.y],
    [b.x, b.y + b.height], [b.x + b.width, b.y + b.height],
  ].map(([x, y]) => ({x: m.a * x + m.c * y + m.e, y: m.b * x + m.d * y + m.f}));
  const sum = m.a ** 2 + m.b ** 2 + m.c ** 2 + m.d ** 2;
  const determinant = m.a * m.d - m.b * m.c;
  const scale = Math.sqrt((sum + Math.sqrt(Math.max(0, sum ** 2 - 4 * determinant ** 2))) / 2);
  const style = getComputedStyle(element);
  const halfStroke = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth) * scale / 2;
  const box = {
    left: Math.min(...corners.map(p => p.x)) - halfStroke,
    right: Math.max(...corners.map(p => p.x)) + halfStroke,
    top: Math.min(...corners.map(p => p.y)) - halfStroke,
    bottom: Math.max(...corners.map(p => p.y)) + halfStroke,
  };
  if (!Object.values(box).every(Number.isFinite)) throw Error("Unmeasured diagnostic box");
  return box;
}

function captionPairs(svg: SVGSVGElement) {
  const identify = (element: SVGGraphicsElement, index: number) => ({
    index,
    frame: element.closest('g[data-et="control-structure"]')?.getAttribute("data-id") ?? null,
    tag: element.tagName,
    class: element.getAttribute("class"),
    text: element.tagName === "text" ? element.textContent : null,
    box: paintedBox(svg, element),
  });
  const captions = [...svg.querySelectorAll<SVGGraphicsElement>(
    "text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]",
  )].filter(e => e.tagName !== "text" || e.textContent?.replace(/[\s\u200b]/gu, "")).map(identify);
  const obstacles = [...svg.querySelectorAll<SVGGraphicsElement>(
    'rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1,line.loopLine,polygon.labelBox,text.labelText',
  )].map(identify);
  return captions.flatMap(caption => obstacles.flatMap(obstacle => {
    const a = caption.box, b = obstacle.box;
    return a.left < b.right - .01 && a.right > b.left + .01 &&
      a.top < b.bottom - .01 && a.bottom > b.top + .01
      ? [{caption, obstacle}] : [];
  }));
}

function snapshot(svg: SVGSVGElement, source: string) {
  const tabs = measureSequenceTabInsets(svg, source);
  return {
    tabs,
    frameContacts: sequenceTabFrameContacts(svg, source) ?? null,
    captionsClear: sequenceCaptionsAvoidSequenceInk(svg) ?? null,
    captionPairs: captionPairs(svg),
    keywords: [...svg.querySelectorAll<SVGGraphicsElement>("text.labelText")].map(word => ({
      frame: word.closest('g[data-et="control-structure"]')?.getAttribute("data-id"),
      text: word.textContent,
      sizePx: Number.parseFloat(getComputedStyle(word).fontSize),
      box: paintedBox(svg, word),
    })),
    polygons: [...svg.querySelectorAll<SVGPolygonElement>("polygon.labelBox")].map(tab => ({
      frame: tab.closest('g[data-et="control-structure"]')?.getAttribute("data-id"),
      points: tab.getAttribute("points"),
      box: paintedBox(svg, tab),
    })),
  };
}

Reflect.set(globalThis, "diagnoseKeywordGate", async ({markup, source, paper, ordinarySizePx}: {
  markup: string; source: string; paper: PaperInput; ordinarySizePx: number;
}) => {
  const restore = () => {
    document.body.innerHTML = markup;
    const svg = document.querySelector("svg");
    if (!svg) throw Error("Saved SVG is missing");
    return svg;
  };
  let svg = restore();
  await document.fonts.ready;
  const original = svg.outerHTML, parsed = sequenceMessageSource(source);
  const view = svg.viewBox.baseVal, scale = .75 * paper.plannedScale;
  const before = snapshot(svg, source), surroundingBefore = surroundings(svg);
  const viewport = {x: view.x, y: view.y, width: view.width, height: view.height};
  const nativeSizePt = {width: view.width * scale, height: view.height * scale};
  const sizes = before.keywords.map(word => word.sizePx);
  const gates: {predicate: string; pass: boolean}[] = [
    {predicate: "source.length <= 8192", pass: source.length <= 8192},
    {predicate: "source frame count is 1..32", pass: !!parsed?.frames.length && parsed.frames.length <= 32},
    {predicate: "native viewport fits paper for non-loop or multiple frames", pass: !!parsed?.frames.length &&
      ((parsed.frames.length === 1 && parsed.frames[0].kind === "loop") ||
        [view.width,view.height,paper.widthPt,paper.heightPt,scale].every(n => Number.isFinite(n) && n > 0) &&
        nativeSizePt.width <= paper.widthPt + .01 && nativeSizePt.height <= paper.heightPt + .01)},
    {predicate: "measured tab count matches source", pass: !!before.tabs && before.tabs.count === parsed?.frames.length},
    {predicate: "at least one keyword has negative inset", pass: (before.tabs?.minimumInsetPx ?? Infinity) < 0},
    {predicate: "event ink is measurable", pass: !!before.tabs?.ink},
    {predicate: "captions clear before tab fitting", pass: before.captionsClear === true},
    {predicate: "every keyword is larger than ordinarySizePx + 0.2", pass: sizes.length === before.tabs?.count &&
      Number.isFinite(ordinarySizePx) && ordinarySizePx >= 0 && sizes.every(size => Number.isFinite(size) && size > ordinarySizePx + .2)},
    {predicate: "frame topology and ownership are measurable", pass: before.frameContacts !== null},
  ];

  // Evaluate the retained-box operation independently even when an earlier gate
  // rejects. This is a counterfactual diagnostic, never an accepted rendering.
  const retainedBoxes = fitSequenceRetainedTextBoxes(svg, source, "tabs");
  const candidate = snapshot(svg, source);
  const candidateSvg = svg.outerHTML;
  const newEventContacts = candidate.tabs?.ink?.contacts.filter(contact => !before.tabs?.ink?.contacts.includes(contact)) ?? null;
  const newFrameContacts = candidate.frameContacts?.filter(contact => !before.frameContacts?.includes(contact)) ?? null;
  gates.push(
    {predicate: "fitSequenceRetainedTextBoxes(tabs) succeeds", pass: retainedBoxes},
    {predicate: "sequenceTabClearanceAdmitted(before, after, maxSize * 0.2)", pass: sequenceTabClearanceAdmitted(before.tabs, candidate.tabs, Math.max(...sizes) * .2)},
    {predicate: "no new frame contacts", pass: newFrameContacts !== null && newFrameContacts.length === 0},
    {predicate: "captions clear after tab fitting", pass: candidate.captionsClear === true},
    {predicate: "all non-tab surroundings remain exact", pass: surroundings(svg) === surroundingBefore},
  );

  svg = restore();
  const applied = clearSequenceKeywordTab(svg, source, ordinarySizePx, paper);
  const transactionUnchanged = svg.outerHTML === original;
  const transactionMatchesCandidate = applied && svg.outerHTML === candidateSvg;
  return {
    analysisMode: "saved-svg gate replay; not a trace of public candidate construction",
    ordinarySizePx, paper, viewport, nativeSizePt,
    parsedFrames: parsed?.frames ?? null,
    before, candidate, gates,
    firstRejectedPredicate: gates.find(gate => !gate.pass)?.predicate ?? null,
    newEventContacts, newFrameContacts,
    retainedBoxes, applied, transactionUnchanged, transactionMatchesCandidate,
    candidateSvg, transactionSvg: svg.outerHTML,
  };
});
