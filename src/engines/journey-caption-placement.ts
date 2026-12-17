// Sizes are in the native Journey SVG's user units. Keep caption ink clear of
// the complete dot stroke and the cell edge; never rescale the text.
export type CaptionBox = {
  x: number;
  y: number;
  width: number;
  height: number;
};

const inset = 2,
  maxShift = 6,
  markerClearance = 8;

export const CAPTION_BBOX_EPSILON = 1 / 64;

export function captionInCard(card: CaptionBox, caption: CaptionBox): boolean {
  return (
    [
      card.x,
      card.y,
      card.width,
      card.height,
      caption.x,
      caption.y,
      caption.width,
      caption.height,
    ].every(Number.isFinite) &&
    caption.width > 0 &&
    caption.height > 0 &&
    caption.x >= card.x + inset &&
    caption.x + caption.width <= card.x + card.width - inset &&
    caption.y >= card.y &&
    caption.y + caption.height <= card.y + card.height - inset
  );
}

export function journeyCaptionNudge(
  card: CaptionBox,
  caption: CaptionBox,
): number | undefined {
  if (card.width !== 62 || card.height !== 69 || !captionInCard(card, caption))
    return;
  // WPE uses binary fractional bounds on text. Snap the move up to a quarter
  // of a unit and leave a separate measurement margin above the first line.
  const shift = Math.ceil((card.y + markerClearance - caption.y) * 4) / 4;
  if (
    shift <= 0 ||
    shift > maxShift ||
    caption.y + caption.height + shift > card.y + card.height - inset
  )
    return;
  return shift;
}

// Treat a touching conservative box as occupied, including any extra padding
// already applied by the caller to bound strokes and arrowheads.
export function captionSweepAvoids(
  box: CaptionBox,
  down: number,
  obstacle: CaptionBox,
): boolean {
  if (
    ![down, obstacle.x, obstacle.y, obstacle.width, obstacle.height].every(
      Number.isFinite,
    ) ||
    down <= 0 ||
    obstacle.width < 0 ||
    obstacle.height < 0
  )
    return false;
  // The measured origin and size may each differ by one text-layout quantum.
  // Cover that sum at the far edge of the translated caption.
  const guard = 2 * CAPTION_BBOX_EPSILON;
  return (
    box.x - guard > obstacle.x + obstacle.width ||
    box.x + box.width + guard < obstacle.x ||
    box.y - guard > obstacle.y + obstacle.height ||
    box.y + box.height + down + guard < obstacle.y
  );
}
