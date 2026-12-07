import { sequenceAnalysisLines } from "./native-sequence-activation";
import {
  sequenceHeightSelfCurve,
  sequenceHeightSource,
} from "./native-sequence-height";

export interface SequenceMessageBox {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

export function sequenceMessageStrokePadding(
  shape: string,
  stroke: number,
  join: string,
  miter: number,
  cap = "butt",
  axisAligned = false,
): number | undefined {
  if (
    ![stroke, miter].every(Number.isFinite) ||
    stroke < 0 ||
    miter < 1 ||
    ![
      "line",
      "rect",
      "circle",
      "ellipse",
      "path",
      "polygon",
      "polyline",
      "text",
    ].includes(shape) ||
    !["miter", "round", "bevel"].includes(join) ||
    !["butt", "round", "square"].includes(cap)
  )
    return;
  // A straight line has no joined segments. Axis-aligned rectangle corners
  // reach exactly half a stroke beyond either axis, as do circles/ellipses.
  const joined = ["path", "polygon", "polyline", "text"].includes(shape);
  const open =
    ["path", "polyline", "text"].includes(shape) ||
    (shape === "line" && !axisAligned);
  // A square cap on a diagonal can project both its tangent and its normal
  // onto either axis; sqrt(2) is a conservative corner bound.
  const capFactor = open && cap === "square" ? Math.SQRT2 : 1;
  return (
    (stroke * Math.max(joined && join === "miter" ? miter : 1, capFactor)) / 2
  );
}

export function sequenceMessagePathStrokePadding(
  path: string,
  stroke: number,
  join: string,
  miter: number,
  cap = "butt",
): number | undefined {
  // A known open cubic has no joined segments. Its whole stroke remains
  // inside the curve bbox plus half the width (or the square-cap bound).
  return sequenceMessageStrokePadding(
    sequenceHeightSelfCurve(path) ? "line" : "path",
    stroke,
    join,
    miter,
    cap,
  );
}

/** Place already stroke-padded marker bounds on a known horizontal tangent.
 * The caller resolves markerUnits and auto-start-reverse before this step. */
export function sequenceMessageHorizontalMarkerBox(
  bounds: SequenceMessageBox,
  reference: { x: number; y: number },
  endpoint: { x: number; y: number },
  direction: number,
  scale: number,
): SequenceMessageBox | undefined {
  if (
    ![
      ...Object.values(bounds),
      reference.x,
      reference.y,
      endpoint.x,
      endpoint.y,
      direction,
      scale,
    ].every(Number.isFinite) ||
    bounds.right < bounds.left ||
    bounds.bottom < bounds.top ||
    ![1, -1].includes(direction) ||
    scale <= 0
  )
    return;
  const x = [bounds.left, bounds.right].map(
    (value) => endpoint.x + (value - reference.x) * direction * scale,
  );
  const y = [bounds.top, bounds.bottom].map(
    (value) => endpoint.y + (value - reference.y) * direction * scale,
  );
  if (![...x, ...y].every(Number.isFinite)) return;
  return {
    left: Math.min(...x),
    right: Math.max(...x),
    top: Math.min(...y),
    bottom: Math.max(...y),
  };
}

export function planSequenceMessageShift(
  label: SequenceMessageBox,
  range: { left: number; right: number },
  obstacles: SequenceMessageBox[],
  clearance = 2,
): number | undefined {
  const valid = (box: SequenceMessageBox) =>
    Object.values(box).every(Number.isFinite) &&
    box.right >= box.left &&
    box.bottom >= box.top;
  if (
    !valid(label) ||
    label.right <= label.left ||
    label.bottom <= label.top ||
    ![range.left, range.right, clearance].every(Number.isFinite) ||
    clearance < 0 ||
    range.right <= range.left ||
    obstacles.length > 2048 ||
    obstacles.some((box) => !valid(box))
  )
    return;
  const low = range.left - label.left;
  const high = range.right - label.right;
  if (low > high) return;
  const bands = obstacles.filter(
    (box) =>
      label.top < box.bottom + clearance && label.bottom > box.top - clearance,
  );
  const candidates = [
    Math.max(low, Math.min(high, 0)),
    low,
    high,
    ...bands.flatMap((box) => [
      box.left - clearance - label.right,
      box.right + clearance - label.left,
    ]),
  ].filter((dx) => dx >= low && dx <= high);
  return candidates
    .sort((a, b) => Math.abs(a) - Math.abs(b) || a - b)
    .find((dx) =>
      bands.every(
        (box) =>
          label.right + dx <= box.left - clearance + 0.000001 ||
          label.left + dx >= box.right + clearance - 0.000001,
      ),
    );
}

const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
const numeric = (element: Element, name: string) => {
  const text = element.getAttribute(name);
  if (!text || !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu.test(text))
    return;
  const value = Number(text);
  return Number.isFinite(value) ? value : undefined;
};
const axisAlignedLine = (element: Element) => {
  if (element.localName !== "line") return false;
  const values = ["x1", "y1", "x2", "y2"].map((name) => numeric(element, name));
  return (
    values.every((value) => value !== undefined) &&
    (values[0] === values[2] || values[1] === values[3])
  );
};
const overlap = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
const combine = (boxes: SequenceMessageBox[]) => ({
  left: Math.min(...boxes.map((box) => box.left)),
  right: Math.max(...boxes.map((box) => box.right)),
  top: Math.min(...boxes.map((box) => box.top)),
  bottom: Math.max(...boxes.map((box) => box.bottom)),
});

const sequenceMessageGeometry = (svg: SVGSVGElement) => {
  try {
    if (
      [
        ...svg.querySelectorAll(
          "foreignObject,use,image,svg,clipPath,mask,filter",
        ),
      ].some((element) => !element.closest("defs,marker"))
    )
      return;
    const containers = [svg, ...svg.querySelectorAll<SVGGElement>("g")];
    const plain = (element: Element) => {
      const style = getComputedStyle(element);
      return [
        style.filter,
        style.clipPath,
        style.mask,
        style.vectorEffect,
      ].every((value) => !value || value === "none");
    };
    if (
      containers.length > 1024 ||
      containers.some((element) => !plain(element))
    )
      return;
    const root = svg.getCTM();
    if (!root) return;
    const inverse = root.inverse();
    const pathData = new Map<string, string>();
    const matchesPathData = (element: Element, style: CSSStyleDeclaration) => {
      if (element.localName !== "path") return true;
      const painted = style.getPropertyValue("d").trim();
      if (!painted)
        return globalThis.CSS?.supports?.("d", 'path("M 0 0 L 1 1")') === false;
      const data = element.getAttribute("d") ?? "";
      let normalized = pathData.get(data);
      if (normalized === undefined) {
        const detached = svg.ownerDocument.createElementNS(
          svg.namespaceURI,
          "path",
        );
        (detached as SVGPathElement).style.setProperty(
          "d",
          `path(${JSON.stringify(data)})`,
        );
        normalized = (detached as SVGPathElement).style
          .getPropertyValue("d")
          .trim();
        pathData.set(data, normalized);
      }
      return !!normalized && painted === normalized;
    };
    const matrix = (element: SVGGraphicsElement) => {
      const own = element.getCTM();
      if (!own) return;
      const relative = inverse.multiply(own);
      if (
        ![
          relative.a,
          relative.b,
          relative.c,
          relative.d,
          relative.e,
          relative.f,
        ].every(Number.isFinite) ||
        relative.a <= 0 ||
        Math.abs(relative.a - relative.d) > 0.000001 ||
        Math.abs(relative.b) > 0.000001 ||
        Math.abs(relative.c) > 0.000001
      )
        return;
      return relative;
    };
    const box = (
      element: SVGGraphicsElement,
    ): SequenceMessageBox | undefined => {
      const transform = matrix(element);
      if (!transform) return;
      const local = element.getBBox();
      const style = getComputedStyle(element);
      if (!matchesPathData(element, style)) return;
      if (
        [style.filter, style.clipPath, style.mask, style.vectorEffect].some(
          (value) => value && value !== "none",
        )
      )
        return;
      const stroke =
        style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
      const selfMessage =
        element.matches("path.messageLine0,path.messageLine1") &&
        element.getAttribute("data-et") === "message" &&
        !!element.getAttribute("data-from") &&
        element.getAttribute("data-from") === element.getAttribute("data-to");
      const spread = selfMessage
        ? sequenceMessagePathStrokePadding(
            element.getAttribute("d") ?? "",
            stroke,
            style.strokeLinejoin,
            Number.parseFloat(style.strokeMiterlimit),
            style.strokeLinecap,
          )
        : sequenceMessageStrokePadding(
            element.localName,
            stroke,
            style.strokeLinejoin,
            Number.parseFloat(style.strokeMiterlimit),
            style.strokeLinecap,
            axisAlignedLine(element),
          );
      if (spread === undefined) return;
      const pad = spread * transform.a;
      if (
        ![local.x, local.y, local.width, local.height, pad].every(
          Number.isFinite,
        ) ||
        local.width < 0 ||
        local.height < 0
      )
        return;
      return {
        left: local.x * transform.a + transform.e - pad,
        right: (local.x + local.width) * transform.a + transform.e + pad,
        top: local.y * transform.d + transform.f - pad,
        bottom: (local.y + local.height) * transform.d + transform.f + pad,
      };
    };
    return { matrix, box, plain, matchesPathData };
  } catch {
    return;
  }
};

/** Snapshot measurable SVG ink without changing the drawing. Both horizontal
 * and self-message planners use the same unsupported-geometry safeguards. */
export function measureSequenceMessageInk(
  svg: SVGSVGElement,
  geometry = sequenceMessageGeometry(svg),
) {
  if (!geometry) return;
  try {
    const { matrix, box, plain, matchesPathData } = geometry;
    const graphics = [
      ...svg.querySelectorAll<SVGGraphicsElement>(
        "text,rect,line,path,polygon,polyline,circle,ellipse",
      ),
    ].filter(
      (element) =>
        !element.closest("defs,marker,clipPath,mask,pattern") &&
        !element.matches('[data-zg-role="paper"]'),
    );
    if (graphics.length > 2048) return;
    const ink = new Map<SVGGraphicsElement, SequenceMessageBox>();
    const markerInk: SequenceMessageBox[] = [];
    const markerOwners: {
      element: SVGGraphicsElement;
      end: "marker-start" | "marker-end";
      box: SequenceMessageBox;
    }[] = [];
    const styles = new Map<Element, string>();
    const appearance = (element: Element) => {
      const style = getComputedStyle(element);
      return [
        "font-family",
        "font-size",
        "font-weight",
        "font-style",
        "font-stretch",
        "letter-spacing",
        "word-spacing",
        "fill",
        "fill-opacity",
        "stroke",
        "stroke-width",
        "stroke-dasharray",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-opacity",
        "marker-start",
        "marker-mid",
        "marker-end",
        "opacity",
        "visibility",
        "display",
        "filter",
        "clip-path",
        "mask",
        "vector-effect",
        "text-anchor",
        "writing-mode",
        "transform",
        "d",
      ]
        .map((name) => style.getPropertyValue(name))
        .join("|");
    };
    for (const element of graphics) {
      const style = getComputedStyle(element);
      if (
        style.display === "none" ||
        style.visibility === "hidden" ||
        Number(style.opacity) === 0 ||
        (style.fill === "none" && style.stroke === "none")
      )
        continue;
      const bounds = box(element),
        transform = matrix(element);
      if (!bounds || !transform) return;
      for (const name of ["marker-start", "marker-mid", "marker-end"]) {
        const value = element.getAttribute(name);
        if (!value || value === "none") {
          if (
            style.getPropertyValue(name) &&
            style.getPropertyValue(name) !== "none"
          )
            return;
          continue;
        }
        if (name === "marker-mid" || !element.matches("line,path")) return;
        let markerRadius = 0;
        const markerBounds: SequenceMessageBox[] = [];
        const reference = /^url\(#([^\s)]+)\)$/u.exec(value);
        const paintedReference = /^url\((["']?)([^"'\s()]+)\1\)$/u.exec(
          style.getPropertyValue(name).trim(),
        );
        if (!reference || !paintedReference) return;
        const documentReference = new URL(svg.ownerDocument.URL);
        documentReference.hash = reference[1];
        if (
          new URL(paintedReference[2], svg.baseURI).href !==
          documentReference.href
        )
          return;
        const marker = [
          ...svg.querySelectorAll<SVGMarkerElement>("marker"),
        ].find((item) => item.id === reference[1]);
        if (
          !marker ||
          marker.hasAttribute("viewBox") ||
          marker.hasAttribute("transform") ||
          !plain(marker) ||
          getComputedStyle(marker).transform !== "none" ||
          !["auto", "auto-start-reverse"].includes(
            marker.getAttribute("orient") ?? "",
          )
        )
          return;
        const refX = numeric(marker, "refX"),
          refY = numeric(marker, "refY");
        const units = marker.getAttribute("markerUnits") ?? "strokeWidth";
        if (
          refX === undefined ||
          refY === undefined ||
          !["userSpaceOnUse", "strokeWidth"].includes(units) ||
          !marker.children.length ||
          marker.children.length > 8
        )
          return;
        const multiplier =
          units === "userSpaceOnUse" ? 1 : Number.parseFloat(style.strokeWidth);
        for (const child of marker.children) {
          if (
            !child.matches("path,polygon,polyline,circle,ellipse,line") ||
            child.hasAttribute("transform") ||
            !plain(child) ||
            getComputedStyle(child).transform !== "none"
          )
            return;
          const childBox = (child as SVGGraphicsElement).getBBox(),
            childStyle = getComputedStyle(child);
          if (!matchesPathData(child, childStyle)) return;
          const childStroke =
            childStyle.stroke === "none"
              ? 0
              : Number.parseFloat(childStyle.strokeWidth);
          const spread = sequenceMessageStrokePadding(
            child.localName,
            childStroke,
            childStyle.strokeLinejoin,
            Number.parseFloat(childStyle.strokeMiterlimit),
            childStyle.strokeLinecap,
            axisAlignedLine(child),
          );
          if (spread === undefined) return;
          markerBounds.push({
            left: childBox.x - spread,
            right: childBox.x + childBox.width + spread,
            top: childBox.y - spread,
            bottom: childBox.y + childBox.height + spread,
          });
          const radius =
            Math.hypot(
              Math.max(
                Math.abs(childBox.x - refX),
                Math.abs(childBox.x + childBox.width - refX),
              ) + spread,
              Math.max(
                Math.abs(childBox.y - refY),
                Math.abs(childBox.y + childBox.height - refY),
              ) + spread,
            ) *
            multiplier *
            transform.a;
          if (!Number.isFinite(radius)) return;
          markerRadius = Math.max(markerRadius, radius);
          styles.set(child, appearance(child));
        }
        const geometry = element as SVGGeometryElement;
        const endpoint = geometry.getPointAtLength(
          name === "marker-start" ? 0 : geometry.getTotalLength(),
        );
        const x = endpoint.x * transform.a + transform.e;
        const y = endpoint.y * transform.d + transform.f;
        if (![x, y].every(Number.isFinite)) return;
        const x1 = numeric(element, "x1"),
          x2 = numeric(element, "x2"),
          y1 = numeric(element, "y1"),
          y2 = numeric(element, "y2");
        if (
          element.localName === "line" &&
          x1 !== undefined &&
          x2 !== undefined &&
          y1 !== undefined &&
          y1 === y2 &&
          x1 !== x2
        ) {
          const reverseStart =
            name === "marker-start" &&
            marker.getAttribute("orient") === "auto-start-reverse";
          const direction = Math.sign(x2 - x1) * (reverseStart ? -1 : 1);
          const oriented = markerBounds.map((item) =>
            sequenceMessageHorizontalMarkerBox(
              item,
              { x: refX, y: refY },
              { x, y },
              direction,
              multiplier * transform.a,
            ),
          );
          if (oriented.some((item) => !item)) return;
          markerInk.push(combine(oriented as SequenceMessageBox[]));
        } else {
          // Paths and unknown tangents keep the direction-independent bound.
          markerInk.push({
            left: x - markerRadius,
            right: x + markerRadius,
            top: y - markerRadius,
            bottom: y + markerRadius,
          });
        }
        markerOwners.push({
          element,
          end: name as "marker-start" | "marker-end",
          box: markerInk[markerInk.length - 1],
        });
      }
      ink.set(element, bounds);
      styles.set(element, appearance(element));
    }
    return { ...geometry, ink, markerInk, markerOwners, styles, appearance };
  } catch {
    return;
  }
}

/** Move an entire message label along its unchanged horizontal arrow. Only
 * known source-bound events are considered, and every new position must clear
 * visible ink without crossing its original frame boundaries. */
export function clearSequenceMessageInk(
  svg: SVGSVGElement,
  source: string,
): boolean {
  let original: string | undefined;
  try {
    const parsed = sequenceHeightSource(source);
    if (
      !parsed?.messages.some(
        (message) =>
          Math.abs(
            parsed.participants.indexOf(message.from) -
              parsed.participants.indexOf(message.to),
          ) > 1,
      )
    )
      return false;
    const geometry = sequenceMessageGeometry(svg);
    if (!geometry) return false;
    const { box, matrix } = geometry;
    const lifelines = [
      ...svg.querySelectorAll<SVGLineElement>("line.actor-line"),
    ];
    const actors = new Map<string, SequenceMessageBox>();
    for (const line of lifelines) {
      const id = line.getAttribute("data-id") ?? line.getAttribute("name");
      const bounds = box(line);
      if (
        !id ||
        !bounds ||
        actors.has(id) ||
        numeric(line, "x1") === undefined ||
        numeric(line, "y1") === undefined ||
        numeric(line, "y2") === undefined ||
        numeric(line, "x1") !== numeric(line, "x2")
      )
        return false;
      actors.set(id, bounds);
    }
    if (
      actors.size !== parsed.participants.length ||
      [...actors.entries()]
        .sort((a, b) => a[1].left - b[1].left)
        .some(([id], index) => id !== parsed.participants[index])
    )
      return false;
    const events = [
      ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
    ];
    const labels = [
      ...svg.querySelectorAll<SVGTextElement>("text.messageText"),
    ];
    const sourceLabels = [
      ...sequenceAnalysisLines(source)
        .join("\n")
        .matchAll(
          /^\s*[A-Za-z_][\w-]*?\s*(?:-->>|->>|-->|->|--x|-x|--\)|-\))\s*[A-Za-z_][\w-]*\s*:\s*(\S.*)$/gmu,
        ),
    ].map((match) => compact(match[1]));
    if (
      events.length !== parsed.messages.length ||
      events.length > 128 ||
      labels.length > 256 ||
      sourceLabels.length !== events.length
    )
      return false;
    const seen = new Set<SVGTextElement>();
    const identities = new Set<string>();
    const targets: {
      event: SVGGraphicsElement;
      rows: SVGTextElement[];
      box: SequenceMessageBox;
      range: { left: number; right: number };
    }[] = [];
    for (const [index, event] of events.entries()) {
      const from = event.getAttribute("data-from"),
        to = event.getAttribute("data-to"),
        id = event.getAttribute("data-id");
      if (
        !id ||
        identities.has(id) ||
        from !== parsed.messages[index].from ||
        to !== parsed.messages[index].to ||
        !event.matches(
          "line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1",
        )
      )
        return false;
      identities.add(id);
      const rows: SVGTextElement[] = [];
      let sibling = event.previousElementSibling;
      while (sibling?.matches("text.messageText")) {
        rows.unshift(sibling as SVGTextElement);
        sibling = sibling.previousElementSibling;
      }
      if (
        !rows.length ||
        rows.some((row) => seen.has(row)) ||
        compact(rows.map((row) => row.textContent ?? "").join("")) !==
          sourceLabels[index]
      )
        return false;
      for (const row of rows) seen.add(row);
      if (
        Math.abs(
          parsed.participants.indexOf(from) - parsed.participants.indexOf(to),
        ) <= 1 ||
        event.localName !== "line"
      )
        continue;
      if (
        numeric(event, "y1") === undefined ||
        numeric(event, "y1") !== numeric(event, "y2")
      )
        return false;
      const edge = box(event);
      if (!edge) return false;
      const measured = rows.map(box);
      if (
        measured.some((item) => !item) ||
        rows.some(
          (row) =>
            row.children.length ||
            numeric(row, "x") === undefined ||
            !matrix(row),
        )
      )
        return false;
      const bounds = combine(measured as SequenceMessageBox[]);
      const intermediate = [...actors.entries()]
        .filter(([id]) => id !== from && id !== to)
        .some(([, line]) => overlap(bounds, line));
      const active = [
        ...svg.querySelectorAll<SVGRectElement>('rect[class^="activation"]'),
      ].some((rect) => {
        const boundsOfRect = box(rect);
        if (!boundsOfRect) throw Error("unknown activation bounds");
        return overlap(bounds, boundsOfRect);
      });
      if (intermediate || active)
        targets.push({
          event,
          rows,
          box: bounds,
          range: { left: edge.left + 4, right: edge.right - 4 },
        });
    }
    if (seen.size !== labels.length || !targets.length) return false;
    const measuredInk = measureSequenceMessageInk(svg, geometry);
    if (!measuredInk) return false;
    const { ink, markerInk, styles, appearance } = measuredInk;
    const frames = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
    ].map((group) => {
      const lines = [
        ...group.querySelectorAll<SVGLineElement>("line.loopLine"),
      ].filter(
        (line) => line.closest('g[data-et="control-structure"]') === group,
      );
      const boxes = lines.map((line) => ink.get(line));
      return lines.length >= 4 && boxes.every(Boolean)
        ? combine(boxes as SequenceMessageBox[])
        : undefined;
    });
    if (
      frames.length !== parsed.frames ||
      frames.some((frame) => !frame) ||
      svg.querySelectorAll('rect[class^="activation"]').length !==
        parsed.activations
    )
      return false;
    const changes: {
      row: SVGTextElement;
      x: number;
      dx: number;
      before: SequenceMessageBox;
    }[] = [];
    const planned: {
      rows: SVGTextElement[];
      range: { left: number; right: number };
    }[] = [];
    for (const target of targets) {
      let admissible = true;
      for (const frame of frames) {
        if (
          !frame ||
          target.box.bottom <= frame.top ||
          target.box.top >= frame.bottom
        )
          continue;
        if (target.box.left >= frame.left && target.box.right <= frame.right) {
          target.range.left = Math.max(target.range.left, frame.left + 2);
          target.range.right = Math.min(target.range.right, frame.right - 2);
        } else if (target.box.right <= frame.left)
          target.range.right = Math.min(target.range.right, frame.left - 2);
        else if (target.box.left >= frame.right)
          target.range.left = Math.max(target.range.left, frame.right + 2);
        else admissible = false;
      }
      if (!admissible) continue;
      const rows = new Set<SVGGraphicsElement>(target.rows);
      if (target.rows.some((row) => !ink.has(row))) continue;
      const obstacles = [...ink.entries()]
        .filter(([element]) => !rows.has(element))
        .map(([, bounds]) => bounds)
        .concat(markerInk);
      const dx = planSequenceMessageShift(
        target.box,
        target.range,
        obstacles,
        2.25,
      );
      if (dx === undefined || Math.abs(dx) < 0.001) continue;
      planned.push({ rows: target.rows, range: target.range });
      for (const row of target.rows) {
        const transform = matrix(row),
          before = box(row),
          x = numeric(row, "x");
        if (!transform || !before || x === undefined) return false;
        changes.push({ row, x: x + dx / transform.a, dx, before });
        ink.set(row, {
          left: before.left + dx,
          right: before.right + dx,
          top: before.top,
          bottom: before.bottom,
        });
      }
    }
    if (!changes.length) return false;
    original = svg.innerHTML;
    for (const change of changes)
      change.row.setAttribute("x", String(change.x));
    for (const change of changes) {
      const after = box(change.row);
      if (
        !after ||
        Math.abs(after.left - change.before.left - change.dx) > 0.04 ||
        Math.abs(after.right - change.before.right - change.dx) > 0.04 ||
        Math.abs(after.top - change.before.top) > 0.04 ||
        Math.abs(after.bottom - change.before.bottom) > 0.04
      )
        throw Error("message geometry changed unexpectedly");
    }
    const afterInk = new Map<SVGGraphicsElement, SequenceMessageBox>();
    for (const [element, expected] of ink) {
      const measured = box(element);
      if (
        !measured ||
        (Object.keys(expected) as (keyof SequenceMessageBox)[]).some(
          (key) => Math.abs(measured[key] - expected[key]) > 0.04,
        )
      )
        throw Error("surrounding geometry changed unexpectedly");
      afterInk.set(element, measured);
    }
    for (const [element, before] of styles)
      if (appearance(element) !== before)
        throw Error("appearance changed unexpectedly");
    for (const group of planned) {
      const rowSet = new Set<SVGGraphicsElement>(group.rows);
      const bounds = combine(
        group.rows.map((row) => afterInk.get(row) as SequenceMessageBox),
      );
      const obstacles = [...afterInk.entries()]
        .filter(([element]) => !rowSet.has(element))
        .map(([, bounds]) => bounds)
        .concat(markerInk);
      if (planSequenceMessageShift(bounds, group.range, obstacles, 2) !== 0)
        throw Error("message did not clear visible ink");
    }
    return true;
  } catch {
    if (original !== undefined) svg.innerHTML = original;
    return false;
  }
}
