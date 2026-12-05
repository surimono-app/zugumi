export interface SequenceMessageLifelineAudit {
  signature: string;
  contacts: string[];
}

/** Paper size, split words and activation/column clearance can require the
 * established fragment layout. A trial requested only to improve a condition
 * beside its border needs the additional message-contact proof instead. */
export function sequenceFragmentLayoutNeeded(input: {
  scale: number;
  plannedScale: number;
  captionsClear?: boolean;
  readability?: {
    complete: boolean;
    wordSplits: number;
    stackedLabels: number;
  };
}) {
  return (
    input.scale < input.plannedScale * 0.98 ||
    input.captionsClear === false ||
    Boolean(
      input.readability?.complete &&
        (input.readability.wordSplits > 0 ||
          input.readability.stackedLabels > 0),
    )
  );
}

/** A wider fragment candidate may move distant message labels even when the
 * caption-column adapter is unused. Keep the known message/actor pairs clear. */
export function sequenceMessageLifelinesNotWorse(
  before: SequenceMessageLifelineAudit | undefined,
  after: SequenceMessageLifelineAudit | undefined,
) {
  if (!before || !after || before.signature !== after.signature) return false;
  const existing = new Set(before.contacts);
  return after.contacts.every((contact) => existing.has(contact));
}

/** Observe the real text boxes and participant lines in one SVG coordinate
 * system. Unknown event ownership is not enough evidence to adopt a layout. */
export function auditSequenceMessageLifelines(
  svg: SVGSVGElement,
): SequenceMessageLifelineAudit | undefined {
  try {
    return observeSequenceMessageLifelines(svg);
  } catch {
    // This optional proof may reject an alternative, never the base drawing.
    return;
  }
}

function observeSequenceMessageLifelines(
  svg: SVGSVGElement,
): SequenceMessageLifelineAudit | undefined {
  const root = svg.getCTM();
  if (!root) return;
  const inverse = root.inverse();
  const bounds = (element: SVGGraphicsElement) => {
    const box = element.getBBox(),
      matrix = element.getCTM();
    if (!matrix) return;
    const relative = inverse.multiply(matrix);
    const corners = [
      [box.x, box.y],
      [box.x + box.width, box.y],
      [box.x, box.y + box.height],
      [box.x + box.width, box.y + box.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const sum =
      relative.a ** 2 + relative.b ** 2 + relative.c ** 2 + relative.d ** 2;
    const determinant = relative.a * relative.d - relative.b * relative.c;
    const scale = Math.sqrt(
      (sum + Math.sqrt(Math.max(0, sum ** 2 - 4 * determinant ** 2))) / 2,
    );
    const style = getComputedStyle(element);
    const stroke =
      style.stroke === "none"
        ? 0
        : (Number.parseFloat(style.strokeWidth) * scale) / 2;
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
  const lines = [...svg.querySelectorAll<SVGLineElement>("line.actor-line")];
  const events = [
    ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
  ];
  const labels = [...svg.querySelectorAll<SVGTextElement>("text.messageText")];
  if (
    !lines.length ||
    lines.length > 64 ||
    events.length > 128 ||
    labels.length > 256
  )
    return;
  const actors = new Map<string, NonNullable<ReturnType<typeof bounds>>>();
  for (const line of lines) {
    const id = line.getAttribute("data-id") ?? line.getAttribute("name");
    const box = bounds(line);
    if (!id || !box || actors.has(id)) return;
    actors.set(id, box);
  }
  const messages: string[][] = [];
  const identities = new Set<string>();
  const seen = new Set<SVGTextElement>();
  const contacts = new Set<string>();
  const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
  for (const event of events) {
    const id = event.getAttribute("data-id"),
      from = event.getAttribute("data-from"),
      to = event.getAttribute("data-to");
    if (
      !id ||
      !from ||
      !to ||
      identities.has(id) ||
      !actors.has(from) ||
      !actors.has(to)
    )
      return;
    if (
      !event.matches(
        "line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1",
      )
    )
      return;
    identities.add(id);
    const rows: SVGTextElement[] = [];
    let sibling = event.previousElementSibling;
    while (sibling?.matches("text.messageText")) {
      rows.unshift(sibling as SVGTextElement);
      sibling = sibling.previousElementSibling;
    }
    if (!rows.length || rows.some((row) => seen.has(row))) return;
    messages.push([
      id,
      from,
      to,
      compact(rows.map((row) => row.textContent ?? "").join("")),
    ]);
    for (const row of rows) {
      seen.add(row);
      if (!compact(row.textContent ?? "")) continue;
      const box = bounds(row);
      if (!box || box.right <= box.left || box.bottom <= box.top) return;
      for (const [actor, line] of actors) {
        if (actor === from || actor === to) continue;
        if (
          box.left < line.right - 0.01 &&
          box.right > line.left + 0.01 &&
          box.top < line.bottom - 0.01 &&
          box.bottom > line.top + 0.01
        )
          contacts.add(JSON.stringify([id, actor]));
      }
    }
  }
  if (seen.size !== labels.length) return;
  return {
    signature: JSON.stringify({ actors: [...actors.keys()].sort(), messages }),
    contacts: [...contacts].sort(),
  };
}
