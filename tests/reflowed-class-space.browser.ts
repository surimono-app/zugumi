import {
  prepareStyledNativeText,
  wrapStyledNativeText,
} from "../src/engines/class-reflow";
import { normalizeSvg } from "../src/engines/svg";

const xml = "http://www.w3.org/XML/1998/namespace";
const base =
  '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40" viewBox="0 0 120 40"><g class="node"><g class="members-group"><g class="label"><g><text data-zg-role="node" y="-10.1" style="white-space:nowrap"><tspan class="text-outer-tspan row" x="0" y="-0.1em" dy="1.1em"><tspan class="text-inner-tspan">+String</tspan><tspan class="text-inner-tspan"> reference</tspan></tspan></text></g></g></g></g></svg>';
type Case = {
  name: string;
  source?: string;
  nativeType?: string;
  omit?: boolean;
  untouched?: boolean;
  width?: number;
  mutate?: (svg: SVGSVGElement) => void;
  count?: number;
  priorHint?: "default" | "preserve";
  receiverOwner?: number;
  expectedFamily?: string;
  whitespaceControl?: {
    raw: string;
    normalized: string;
    presentation: string | null;
    xmlSpace: string | null;
  };
};

function required<T extends Element = Element>(
  svg: SVGSVGElement,
  selector: string,
): T {
  const found = svg.querySelector<T>(selector);
  if (!found) throw new Error(`Missing probe element ${selector}`);
  return found;
}

/** Read only the hardcoded SVG specimens. This independent baseline has no
 * normalization, wrapping, presentation freeze or injected print CSS. */
function rawOwnerSpace(source: string) {
  const parsed = new DOMParser().parseFromString(source, "image/svg+xml");
  const svg = document.importNode(parsed.documentElement, true);
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;left:-100000px";
  host.attachShadow({ mode: "closed" }).append(svg);
  document.body.append(host);
  try {
    const owner = svg.querySelector("text"),
      row = owner?.querySelector(".row");
    if (!owner || !row) throw new Error("Missing raw field");
    return {
      presentation: owner.getAttribute("white-space"),
      xmlSpace: owner.getAttributeNS(xml, "space"),
      owner: getComputedStyle(owner).whiteSpace,
      row: getComputedStyle(row).whiteSpace,
    };
  } finally {
    host.remove();
  }
}

const styledField = base
  .replaceAll(
    'class="text-inner-tspan"',
    'class="text-inner-tspan" style="font-family:serif!important" font-style="normal" font-weight="normal"',
  )
  .replace(
    'class="text-outer-tspan row"',
    'class="text-outer-tspan row" style="font-family:serif!important"',
  );

export function inspectReflowedClassSpace(includeControlSvg = false) {
  const cases: Case[] = [
    { name: "complete adjacent field", count: 1 },
    { name: "omitted evidence", omit: true },
    { name: "shared ER wrapper", nativeType: "erDiagram" },
    { name: "method", source: base.replace("members-group", "methods-group") },
    { name: "heading", source: base.replace("members-group", "label-group") },
    { name: "wrong role", source: base.replace('role="node"', 'role="group"') },
    { name: "preformatted owner", source: base.replace("nowrap", "pre") },
    {
      name: "author CSS",
      source: base.replace(
        "<g class=",
        "<style>.row {white-space:pre}</style><g class=",
      ),
    },
    ...["preserve", "default"].map((mode) => ({
      name: `inherited XML ${mode}`,
      source: base.replace(
        '<g class="label"',
        `<g xml:space="${mode}" class="label"`,
      ),
    })),
    ...[
      "<!--comment-->",
      "<!--comment-->x",
      '<tspan class="text-inner-tspan"/>',
    ].map((gap, i) => ({
      name: `original separator ${i}`,
      source: base.replace("</tspan><tspan", `</tspan>${gap}<tspan`),
    })),
    {
      name: "nested leaf",
      source: base.replace(
        " reference</tspan>",
        "<tspan> reference</tspan></tspan>",
      ),
    },
    {
      name: "positioned leaf",
      source: base.replace('"> reference', '" dx="2"> reference'),
    },
    {
      name: "positioned row",
      source: base.replace('row" x="0"', 'row" x="10"'),
    },
    {
      name: "offset owner",
      source: base.replace("<text data-zg-role", '<text dx="12" data-zg-role'),
    },
    {
      name: "nonstock owner y",
      source: base.replace('y="-10.1"', 'y="-9"'),
    },
    {
      name: "late owner offset",
      mutate: (svg) => required(svg, "text").setAttribute("dx", "12"),
    },
    {
      name: "late inline white-space",
      mutate: (svg) =>
        required<SVGElement>(svg, ".row > :last-child").style.setProperty(
          "white-space",
          "pre",
        ),
    },
    ...["baseline", "super", "0px"].flatMap((value) => [
      {
        name: `original row baseline-shift ${value}`,
        source: base.replace(
          'class="text-outer-tspan row"',
          `class="text-outer-tspan row" baseline-shift="${value}"`,
        ),
      },
      {
        name: `late row baseline-shift ${value}`,
        mutate: (svg: SVGSVGElement) =>
          required(svg, ".row").setAttribute("baseline-shift", value),
      },
      {
        name: `original receiver baseline-shift ${value}`,
        source: base.replace(
          '"> reference',
          `" baseline-shift="${value}"> reference`,
        ),
      },
    ]),
    {
      name: "original owner CSS baseline keyword",
      source: base.replace(
        "<g class=",
        "<style>text {baseline-shift:baseline}</style><g class=",
      ),
    },
    {
      name: "late explicit default on the predecessor",
      mutate: (svg) =>
        required<SVGElement>(svg, ".row > :first-child").style.setProperty(
          "baseline-shift",
          "baseline",
        ),
    },
    { name: "double gap", source: base.replace("> reference", ">  reference") },
    { name: "partial receiver", width: 80 },
    {
      name: "partial predecessor",
      source: base
        .replace("+String", "+ExtremelyLongUnbrokenTypeIdentifier")
        .replace(" reference", " x"),
      width: 100,
    },
    {
      name: "untouched authored pre",
      whitespaceControl: {
        raw: "pre",
        normalized: "nowrap",
        presentation: null,
        xmlSpace: null,
      },
      priorHint: "preserve",
      source: base.replace("nowrap", "pre"),
      untouched: true,
    },
    {
      name: "disabled reflow marker",
      mutate: (svg) =>
        required(svg, ".node").removeAttribute("data-zg-class-reflow"),
    },
    {
      name: "replaced predecessor",
      mutate: (svg) => {
        const previous = required(svg, ".row > :first-child");
        previous.replaceWith(previous.cloneNode(true));
      },
    },
    {
      name: "new position",
      mutate: (svg) =>
        required(svg, ".row > :last-child").setAttribute("x", "0"),
    },
    {
      name: "new row placement",
      mutate: (svg) => required(svg, ".row").setAttribute("y", "1"),
    },
    {
      name: "new row whitespace",
      mutate: (svg) =>
        required(svg, ".row").setAttribute("white-space", "nowrap"),
    },
    {
      name: "new ancestor XML",
      mutate: (svg) =>
        required(svg, ".label").setAttributeNS(xml, "xml:space", "default"),
    },
    {
      name: "definition",
      mutate: (svg) => {
        const defs = document.createElementNS(svg.namespaceURI, "defs");
        svg.append(defs);
        defs.append(required(svg, ".node"));
      },
    },
    {
      name: "local white-space",
      source: base.replace('"> reference', '" white-space="pre"> reference'),
    },
    {
      name: "split native rows",
      source: base.replace(
        "</tspan><tspan",
        '</tspan></tspan><tspan class="text-outer-tspan row" x="0" y="0.1em"><tspan',
      ),
    },
    {
      name: "compatibility font declarations",
      source: styledField,
      count: 1,
      expectedFamily: "serif",
    },
    {
      name: "changed print family",
      source: styledField,
      mutate: (svg) => {
        for (const el of svg.querySelectorAll<SVGElement>(
          ".row,.text-inner-tspan",
        ))
          el.style.setProperty("font-family", "monospace", "important");
      },
    },
    {
      name: "nonuniform print family",
      source: styledField.replace(
        'font-family:serif!important" font-style="normal"',
        'font-family:monospace!important" font-style="normal"',
      ),
    },
    {
      // Historical v4 name. The bare attribute survives the input pass, but
      // these engines use nowrap for this SVG text and inherit it on the row.
      name: "preserved presentation pre on untouched owner",
      source: base.replace('style="white-space:nowrap"', 'white-space="pre"'),
      untouched: true,
      priorHint: "preserve",
      whitespaceControl: {
        raw: "nowrap",
        normalized: "nowrap",
        presentation: "pre",
        xmlSpace: null,
      },
    },
    {
      name: "untouched owner with XML preserve",
      source: base.replace(
        'style="white-space:nowrap"',
        'xml:space="preserve"',
      ),
      untouched: true,
      whitespaceControl: {
        raw: "pre",
        normalized: "pre",
        presentation: null,
        xmlSpace: "preserve",
      },
    },
    {
      name: "unrelated pre selector",
      source: base.replace(
        "<g class=",
        "<style>.methods-group {white-space:pre}</style><g class=",
      ),
      count: 1,
    },
    {
      name: "mixed original owners",
      source: base.replace(
        /(<g class="label">.*?<\/text><\/g><\/g>)/,
        (label) => label.replace("nowrap", "pre") + label,
      ),
      receiverOwner: 1,
      count: 1,
    },
    ...(["preserve", "default"] as const).map((priorHint) => ({
      name: `existing leaf XML ${priorHint}`,
      source: base.replace(
        '"> reference',
        `" xml:space="${priorHint}"> reference`,
      ),
      priorHint,
    })),
    {
      name: "replaced row",
      mutate: (svg) => {
        const row = required(svg, ".row");
        row.replaceWith(row.cloneNode(true));
      },
    },
    {
      name: "moved pair",
      mutate: (svg) => {
        const row = required(svg, ".row"),
          copy = row.cloneNode(false) as Element;
        row.after(copy);
        copy.append(...row.children);
      },
    },
    {
      name: "replaced node",
      mutate: (svg) => {
        const node = required(svg, ".node"),
          copy = node.cloneNode(false) as Element;
        node.after(copy);
        copy.append(...node.children);
        node.remove();
      },
    },
    {
      name: "new separator",
      mutate: (svg) =>
        required(svg, ".text-inner-tspan").after(
          document.createComment("later"),
        ),
    },
    {
      name: "changed text",
      mutate: (svg) => {
        required(svg, ".row > :last-child").textContent = " another";
      },
    },
    {
      name: "spoofed flags",
      source: base
        .replace("nowrap", "pre")
        .replace('class="node"', 'data-zg-class-reflow="true" class="node"'),
      omit: true,
    },
  ];
  return cases.map(
    ({
      name,
      source = base,
      nativeType = "classDiagram",
      omit,
      untouched,
      width = 500,
      mutate,
      count = 0,
      priorHint,
      receiverOwner = 0,
      expectedFamily,
      whitespaceControl,
    }) => {
      // Compare the same draw with recording switched off. This preserves
      // existing normal/nowrap and author hints in the expected full SVG.
      let liveBeforeWrap:
        | {
            ownerPresentation: string | null;
            ownerXmlSpace: string | null;
            ownerSpace: string;
            rowSpace: string;
            ownerFamily: string;
            rowFamily: string;
          }
        | undefined;
      const render = (collectClassFieldSpaces: boolean) =>
        normalizeSvg(source, {
          nativeType,
          collectClassFieldSpaces,
          configure(svg, evidence) {
            for (const [index, owner] of [
              ...svg.querySelectorAll<SVGTextElement>("text"),
            ].entries()) {
              const row = owner.querySelector(".row");
              if (index === receiverOwner && row) {
                const ownerStyle = getComputedStyle(owner),
                  rowStyle = getComputedStyle(row);
                liveBeforeWrap = {
                  ownerPresentation: owner.getAttribute("white-space"),
                  ownerXmlSpace: owner.getAttributeNS(xml, "space"),
                  ownerSpace: ownerStyle.whiteSpace,
                  rowSpace: rowStyle.whiteSpace,
                  ownerFamily: ownerStyle.fontFamily,
                  rowFamily: rowStyle.fontFamily,
                };
              }
              const prepared = prepareStyledNativeText(owner);
              if (prepared && !untouched)
                wrapStyledNativeText(
                  owner,
                  width,
                  prepared,
                  omit ? undefined : evidence,
                );
            }
            required(svg, ".node").setAttribute("data-zg-class-reflow", "true");
            mutate?.(svg);
          },
        });
      const parse = (value: string) =>
        new DOMParser().parseFromString(value, "image/svg+xml");
      const controlSvg = render(false).svg;
      const control = parse(controlSvg);
      const saved = parse(render(true).svg);
      const actual = [...saved.querySelectorAll(".text-inner-tspan")]
        .filter((leaf) => leaf.hasAttributeNS(xml, "space"))
        .map((leaf) => [leaf.textContent, leaf.getAttributeNS(xml, "space")]);
      const controlHints = [...control.querySelectorAll(".text-inner-tspan")]
        .filter((el) => el.hasAttributeNS(xml, "space"))
        .map((el) => [el.textContent, el.getAttributeNS(xml, "space")]);
      const expectedPrior = priorHint ? [[" reference", priorHint]] : [];
      const priorMatches =
        JSON.stringify(controlHints) === JSON.stringify(expectedPrior);
      const expectedOwner = control.querySelectorAll("text")[receiverOwner];
      const target = expectedOwner?.querySelector(
        ":scope > .row > :last-child",
      );
      const canAdd =
        target?.textContent === " reference" &&
        !target.hasAttributeNS(xml, "space");
      if (count && canAdd) target.setAttributeNS(xml, "xml:space", "preserve");
      const exactDelta = control.documentElement.isEqualNode(
        saved.documentElement,
      );
      const savedOwner = saved.querySelectorAll("text")[receiverOwner];
      const savedRow = savedOwner?.querySelector(":scope > .row");
      const stockReflowGeometry =
        savedOwner !== null &&
        !savedOwner.hasAttribute("y") &&
        savedRow?.getAttribute("x") === "0" &&
        savedRow.getAttribute("y") === "0" &&
        !savedRow.hasAttribute("dy");
      const raw = whitespaceControl ? rawOwnerSpace(source) : undefined;
      const whitespaceMatches =
        !whitespaceControl ||
        (raw?.owner === whitespaceControl.raw &&
          raw.row === whitespaceControl.raw &&
          raw.presentation === whitespaceControl.presentation &&
          raw.xmlSpace === whitespaceControl.xmlSpace &&
          liveBeforeWrap?.ownerPresentation ===
            whitespaceControl.presentation &&
          liveBeforeWrap?.ownerXmlSpace === whitespaceControl.xmlSpace &&
          liveBeforeWrap?.ownerSpace === whitespaceControl.normalized &&
          liveBeforeWrap?.rowSpace === whitespaceControl.normalized &&
          savedOwner?.getAttribute("white-space") ===
            whitespaceControl.normalized &&
          savedOwner?.getAttributeNS(xml, "space") ===
            whitespaceControl.xmlSpace &&
          savedOwner?.getAttribute("y") === "-10.1" &&
          savedRow?.getAttribute("y") === "-0.1em" &&
          savedRow?.getAttribute("dy") === "1.1em");
      return {
        name,
        actual,
        liveBeforeWrap,
        ...(whitespaceControl ? { raw, whitespaceMatches } : {}),
        controlHints,
        ...(includeControlSvg ? { controlSvg } : {}),
        exactDelta,
        priorMatches,
        ownerWhitespace: savedOwner?.getAttribute("white-space"),
        rowFontFamily: savedRow?.getAttribute("font-family"),
        stockReflowGeometry,
        rowBaselineShift: savedRow?.getAttribute("baseline-shift") ?? null,
        pass:
          whitespaceMatches &&
          exactDelta &&
          priorMatches &&
          (!count || canAdd) &&
          (!expectedFamily ||
            savedRow?.getAttribute("font-family") === expectedFamily) &&
          actual.length === count + expectedPrior.length &&
          (!count || stockReflowGeometry) &&
          (!count || JSON.stringify(actual) === '[[" reference","preserve"]]'),
      };
    },
  );
}

Object.assign(globalThis, { inspectReflowedClassSpace });
