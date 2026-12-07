import {
  type SequenceMessageLifelineAudit,
  sequenceMessageLifelinesNotWorse,
} from "./native-sequence-caption-messages";

interface SequenceRepairCandidate {
  sequenceCaptionRepairApplied?: boolean;
  sequenceMessageInk?: SequenceMessageLifelineAudit;
}

/** Declining an optional caption repair must not remove an established native
 * profile. Normalize its original native SVG with the new repair disabled;
 * never erase a marker and reuse a drawing whose additional proof failed. */
export async function retainSequenceCandidate<
  T extends SequenceRepairCandidate,
>(preceding: T, repaired: T, restore: () => Promise<T>): Promise<T> {
  if (
    !repaired.sequenceCaptionRepairApplied ||
    sequenceMessageLifelinesNotWorse(
      preceding.sequenceMessageInk,
      repaired.sequenceMessageInk,
    )
  )
    return repaired;
  const established = await restore();
  if (established.sequenceCaptionRepairApplied)
    throw Error(
      "The retained sequence profile still includes an unproven repair.",
    );
  return established;
}
