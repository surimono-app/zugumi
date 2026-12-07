export interface SequenceCaptionBorderBox {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/** Clear a native heading that straddles its own top border. Its existing
 * horizontal lane must already clear the tab; the SVG adapter separately
 * verifies every activation, message, marker and neighbouring graphic. */
export function planSequenceCaptionBorderShift(
  caption: SequenceCaptionBorderBox,
  frame: SequenceCaptionBorderBox,
  tab: SequenceCaptionBorderBox,
  nextInk: number,
  clearance = 3,
): number | undefined {
  const boxes = [caption, frame, tab];
  if (
    !Number.isFinite(nextInk) ||
    !Number.isFinite(clearance) ||
    clearance < 2 ||
    boxes.some(
      (box) =>
        ![box.left, box.right, box.top, box.bottom].every(Number.isFinite) ||
        box.left >= box.right ||
        box.top >= box.bottom,
    ) ||
    caption.left < frame.left + clearance ||
    caption.right > frame.right - clearance ||
    (caption.left < tab.right + clearance &&
      caption.right > tab.left - clearance) ||
    caption.top >= frame.top + clearance ||
    caption.bottom <= frame.top - clearance
  )
    return;
  const shift = frame.top + clearance - caption.top;
  if (
    shift <= 0 ||
    shift > caption.bottom - caption.top ||
    caption.bottom + shift > Math.min(nextInk, frame.bottom - clearance)
  )
    return;
  return shift;
}
