import { preserveSequenceFragmentText } from "../src/native-sequence";
import { restoreSequenceBlankLines } from "../src/native-sequence-blank-lines";
import { reflowSequenceFragmentCaptions } from "../src/native-sequence-caption";
import { redistributeSequenceCaptionColumns } from "../src/native-sequence-caption-columns";
import { sequenceCaptionsAvoidSequenceInk } from "../src/native-sequence-caption-ink";

Object.assign(window, {
  SequenceLaneProbe: {
    redistributeSequenceCaptionColumns,
    reflowSequenceFragmentCaptions,
    preserveSequenceFragmentText,
    restoreSequenceBlankLines,
    sequenceCaptionsAvoidSequenceInk,
  },
});
