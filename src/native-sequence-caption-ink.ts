import { measureSequenceMessageInk } from "./native-sequence-message-clearance";

function strokeScale(matrix: DOMMatrix) {
  const sum = matrix.a ** 2 + matrix.b ** 2 + matrix.c ** 2 + matrix.d ** 2;
  const determinant = matrix.a * matrix.d - matrix.b * matrix.c;
  return Math.sqrt(
    (sum + Math.sqrt(Math.max(0, sum ** 2 - 4 * determinant ** 2))) / 2,
  );
}

/** Horizontal exclusion bands for activations that cross a caption's measured
 * vertical allocation. Real bounds include transforms and stroke clearance. */
export function sequenceCaptionActivationBands(
  svg: SVGSVGElement,
  top: number,
  bottom: number,
) {
  const matrix = svg.getCTM();
  if (
    !matrix ||
    !Number.isFinite(top) ||
    !Number.isFinite(bottom) ||
    top >= bottom
  )
    return;
  const inverse = matrix.inverse();
  const bars = [...svg.querySelectorAll<SVGRectElement>("rect")].filter(
    (rect) => [...rect.classList].some((name) => /^activation\d*$/u.test(name)),
  );
  if (bars.length > 64) return;
  const bands: { left: number; right: number }[] = [];
  for (const rect of bars) {
    const local = rect.getBBox(),
      transform = rect.getCTM();
    if (!transform) return;
    const relative = inverse.multiply(transform);
    const corners = [
      [local.x, local.y],
      [local.x + local.width, local.y],
      [local.x, local.y + local.height],
      [local.x + local.width, local.y + local.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const left = Math.min(...corners.map((p) => p.x)),
      right = Math.max(...corners.map((p) => p.x));
    const low = Math.min(...corners.map((p) => p.y)),
      high = Math.max(...corners.map((p) => p.y));
    if (![left, right, low, high].every(Number.isFinite)) return;
    const clearance =
      2 +
      ((Number.parseFloat(getComputedStyle(rect).strokeWidth) || 0) *
        strokeScale(relative)) /
        2;
    if (high + clearance > top && low - clearance < bottom)
      bands.push({ left: left - clearance, right: right + clearance });
  }
  return bands;
}

/** Keep an already clear candidate when a narrower native layout would place
 * condition text across activation ink. This observes geometry without changing
 * the SVG, and returns no verdict for an unmeasurable structure. */
export function sequenceCaptionsAvoidActivations(
  svg: SVGSVGElement,
  selected?: SVGTextElement[],
) {
  const root = svg.getCTM();
  if (!root) return;
  const inverse = root.inverse();
  const captions = selected ?? [
    ...svg.querySelectorAll<SVGTextElement>("text.loopText,text.sectionTitle"),
  ];
  if (captions.length > 128) return;
  for (const caption of captions) {
    if (!caption.textContent?.replace(/[\s\u200b]/gu, "")) continue;
    const local = caption.getBBox();
    const matrix = caption.getCTM();
    if (!matrix || local.width <= 0 || local.height <= 0) return;
    const relative = inverse.multiply(matrix);
    const corners = [
      [local.x, local.y],
      [local.x + local.width, local.y],
      [local.x, local.y + local.height],
      [local.x + local.width, local.y + local.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const left = Math.min(...corners.map((point) => point.x));
    const right = Math.max(...corners.map((point) => point.x));
    const top = Math.min(...corners.map((point) => point.y));
    const bottom = Math.max(...corners.map((point) => point.y));
    if (![left, right, top, bottom].every(Number.isFinite)) return;
    const bands = sequenceCaptionActivationBands(svg, top, bottom);
    if (!bands) return;
    if (bands.some((band) => left < band.right && right > band.left))
      return false;
  }
  return true;
}

/** Check conditions and paper patches against event ink and frame borders.
 * A replacement additionally checks neighbouring text and graphics, allowing
 * a caption to use space beside a message only when both remain uncovered. */
export function sequenceCaptionsAvoidSequenceInk(
  svg: SVGSVGElement,
  selected?: SVGTextElement[],
  replacing?: SVGTextElement[],
) {
  const activations = sequenceCaptionsAvoidActivations(svg, selected);
  if (activations !== true) return activations;
  const root = svg.getCTM();
  if (!root) return;
  const inverse = root.inverse();
  const bounds = (element: SVGGraphicsElement) => {
    const local = element.getBBox(),
      matrix = element.getCTM();
    if (!matrix) return;
    const relative = inverse.multiply(matrix);
    const corners = [
      [local.x, local.y],
      [local.x + local.width, local.y],
      [local.x, local.y + local.height],
      [local.x + local.width, local.y + local.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const style = getComputedStyle(element);
    const stroke =
      style.stroke === "none"
        ? 0
        : (Number.parseFloat(style.strokeWidth) * strokeScale(relative)) / 2;
    const left = Math.min(...corners.map((p) => p.x)) - stroke;
    const right = Math.max(...corners.map((p) => p.x)) + stroke;
    const top = Math.min(...corners.map((p) => p.y)) - stroke;
    const bottom = Math.max(...corners.map((p) => p.y)) + stroke;
    if (
      ![left, right, top, bottom].every(Number.isFinite) ||
      right < left ||
      bottom < top
    )
      return;
    return { left, right, top, bottom };
  };
  const captions = (
    selected ?? [
      ...svg.querySelectorAll<SVGGraphicsElement>(
        "text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]",
      ),
    ]
  ).filter(
    (e) => e.tagName !== "text" || e.textContent?.replace(/[\s\u200b]/gu, ""),
  );
  const replaced = new Set<Element>(replacing ?? []);
  for (const text of replacing ?? []) {
    let background = text.previousElementSibling;
    // Proposed rows are inserted immediately before the old first row. Walk
    // only those known replacements to recover that row's own paper patch.
    while (background && selected?.includes(background as SVGTextElement))
      background = background.previousElementSibling;
    if (background?.hasAttribute("data-zg-sequence-caption-background"))
      replaced.add(background);
  }
  const obstacles = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      replacing
        ? "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject"
        : 'rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1,line.loopLine,polygon.labelBox,text.labelText',
    ),
  ].filter((element) => {
    if (!replacing) return true;
    if (
      replaced.has(element) ||
      selected?.includes(element as SVGTextElement) ||
      element.closest("defs,marker,clipPath,mask,pattern") ||
      element.matches('line.actor-line,[data-zg-role="paper"]')
    )
      return false;
    const style = getComputedStyle(element);
    return (
      style.visibility !== "hidden" &&
      style.display !== "none" &&
      Number(style.opacity) !== 0 &&
      (style.fill !== "none" || style.stroke !== "none")
    );
  });
  if (captions.length > 256 || obstacles.length > 512) return;
  const measured = obstacles.map(bounds);
  if (measured.some((b) => !b)) return;
  for (const caption of captions) {
    const box = bounds(caption);
    if (!box || box.right <= box.left || box.bottom <= box.top) return;
    if (
      measured.some(
        (b) =>
          b &&
          box.left < b.right - 0.01 &&
          box.right > b.left + 0.01 &&
          box.top < b.bottom - 0.01 &&
          box.bottom > b.top + 0.01,
      )
    )
      return false;
  }
  return true;
}

/** Put the paper colour behind words that cross participant lifelines. Reject
 * the reflow when such a patch would cover any other ink, including activation
 * bars, messages or an enclosing/adjacent fragment. */
export function protectSequenceCaptionInk(
  svg: SVGSVGElement,
  frame: SVGGElement,
  texts: SVGTextElement[],
  previous: SVGTextElement[],
  paperColor?: string,
  movingFrameSides = false,
) {
  const paper = svg.querySelector<SVGGraphicsElement>('[data-zg-role="paper"]');
  const fill = paperColor ?? (paper ? getComputedStyle(paper).fill : undefined);
  if (
    !fill ||
    fill === "none" ||
    fill === "transparent" ||
    /^rgba\([^)]*,\s*0\s*\)$/u.test(fill)
  )
    return true;
  const rootMatrix = svg.getCTM();
  if (!rootMatrix) return false;
  const inverse = rootMatrix.inverse();
  // Patches are inserted beside their text in native root coordinates. Unknown
  // transforms need a different coordinate conversion, so leave those alone.
  for (const text of texts) {
    const matrix = text.getCTM();
    if (!matrix) return false;
    const relative = inverse.multiply(matrix);
    if (
      [
        relative.a - 1,
        relative.b,
        relative.c,
        relative.d - 1,
        relative.e,
        relative.f,
      ].some((value) => !Number.isFinite(value) || Math.abs(value) > 0.0001)
    )
      return false;
  }
  const bounds = (element: SVGGraphicsElement) => {
    const local = element.getBBox();
    const matrix = element.getCTM();
    if (!matrix) return;
    const relative = inverse.multiply(matrix);
    const corners = [
      [local.x, local.y],
      [local.x + local.width, local.y],
      [local.x, local.y + local.height],
      [local.x + local.width, local.y + local.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const left = Math.min(...corners.map((point) => point.x)),
      right = Math.max(...corners.map((point) => point.x));
    const top = Math.min(...corners.map((point) => point.y)),
      bottom = Math.max(...corners.map((point) => point.y));
    if (![left, right, top, bottom].every(Number.isFinite)) return;
    return { left, right, top, bottom, strokeScale: strokeScale(relative) };
  };
  const lifelines = [...svg.querySelectorAll<SVGLineElement>("line.actor-line")]
    .map(bounds)
    .filter((value) => value !== undefined);
  const masks = texts.flatMap((text) => {
    const box = text.getBBox();
    if (
      box.width <= 0 ||
      text.previousElementSibling?.matches(
        '[data-zg-sequence-caption-background="paper"]',
      ) ||
      !lifelines.some(
        (line) =>
          line.right >= box.x - 1 &&
          line.left <= box.x + box.width + 1 &&
          line.bottom > box.y &&
          line.top < box.y + box.height,
      )
    )
      return [];
    return [
      {
        text,
        left: box.x - 1,
        right: box.x + box.width + 1,
        // A patch aligned exactly with the nominal character box can leave a
        // partially covered lifeline pixel at a fractional raster boundary.
        // The same obstacle checks below protect this extra paper margin.
        top: box.y - 1,
        bottom: box.y + box.height + 1,
      },
    ];
  });
  if (!masks.length) return true;
  const obstacles = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject",
    ),
  ];
  if (obstacles.length > 1024) return false;
  for (const element of obstacles) {
    if (
      element.closest("defs,marker,clipPath,mask,pattern") ||
      element.matches(
        'line.actor-line,[data-zg-role="paper"],[data-zg-sequence-caption-background]',
      ) ||
      texts.includes(element as SVGTextElement) ||
      previous.includes(element as SVGTextElement)
    )
      continue;
    if (
      movingFrameSides &&
      element.matches("line.loopLine") &&
      element.closest('g[data-et="control-structure"]') === frame &&
      element.getAttribute("x1") === element.getAttribute("x2")
    )
      continue;
    const style = getComputedStyle(element);
    if (
      style.visibility === "hidden" ||
      style.display === "none" ||
      Number(style.opacity) === 0 ||
      (style.fill === "none" && style.stroke === "none")
    )
      continue;
    const box = bounds(element);
    if (!box) return false;
    const stroke =
      style.stroke === "none"
        ? 0
        : ((Number.parseFloat(style.strokeWidth) || 0) * box.strokeScale) / 2;
    // Native one-line headings begin next to the top border. Their nominal
    // font-ascent box may overlap that rule before any glyph ink starts. A
    // small top trim leaves the complete rule visible without moving text.
    if (
      element.matches("line.loopLine") &&
      element.closest('g[data-et="control-structure"]') === frame &&
      element.getAttribute("y1") === element.getAttribute("y2")
    ) {
      for (const mask of masks) {
        const bottom = box.bottom + stroke;
        if (
          mask.left < box.right + stroke &&
          mask.right > box.left - stroke &&
          mask.top < bottom &&
          mask.bottom > box.top - stroke &&
          bottom + 0.5 - mask.top <= (mask.bottom - mask.top) * 0.25
        )
          mask.top = bottom + 0.5;
      }
    }
    // SVG text boxes include font ascent/descent beyond the painted tab word.
    // Keep that complete box uncovered too, trimming only the small top strip
    // of a caption's patch when the two nominal boxes approach one another.
    if (
      element.matches("text.labelText") &&
      element.closest('g[data-et="control-structure"]') === frame
    ) {
      for (const mask of masks) {
        if (
          mask.left < box.right &&
          mask.right > box.left &&
          mask.top < box.bottom &&
          mask.bottom > box.top &&
          box.bottom - mask.top <= (mask.bottom - mask.top) * 0.25
        )
          mask.top = box.bottom + 0.5;
      }
    }
    if (
      masks.some(
        (mask) =>
          mask.left < box.right + stroke &&
          mask.right > box.left - stroke &&
          mask.top < box.bottom + stroke &&
          mask.bottom > box.top - stroke,
      )
    )
      return false;
  }
  for (const mask of masks) {
    const background = svg.ownerDocument.createElementNS(
      svg.namespaceURI,
      "rect",
    ) as SVGRectElement;
    background.setAttribute("x", String(mask.left));
    background.setAttribute("y", String(mask.top));
    background.setAttribute("width", String(mask.right - mask.left));
    background.setAttribute("height", String(mask.bottom - mask.top));
    background.setAttribute("data-zg-sequence-caption-background", "paper");
    background.setAttribute("aria-hidden", "true");
    background.style.setProperty("fill", fill, "important");
    background.style.setProperty("stroke", "none", "important");
    mask.text.before(background);
  }
  return true;
}

/** Marker ink can extend beyond a message path's own bounding box. New border
 * repairs must prove that both their text and a one-pixel paper patch stay clear
 * of those measured arrowheads; unknown marker geometry declines the repair. */
export function sequenceCaptionsAvoidMessageMarkers(
  svg: SVGSVGElement,
  captions: SVGTextElement[],
): boolean {
  const measured = measureSequenceMessageInk(svg);
  if (!measured || captions.length > 128) return false;
  return captions.every((caption) => {
    const box = measured.ink.get(caption);
    return (
      !!box &&
      measured.markerInk.every(
        (marker) =>
          box.left - 1 >= marker.right ||
          box.right + 1 <= marker.left ||
          box.top - 1 >= marker.bottom ||
          box.bottom + 1 <= marker.top,
      )
    );
  });
}
