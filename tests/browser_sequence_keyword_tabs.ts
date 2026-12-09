import { sequenceCaptionsAvoidSequenceInk } from "../src/native-sequence-caption-ink";
import { prepareSequenceHeaderClearance } from "../src/native-sequence-header-clearance";
import { measureSequenceMessageInk } from "../src/native-sequence-message-clearance";
import { fitSequenceRetainedTextBoxes } from "../src/native-sequence-participants";
import { sequenceMessageSource } from "../src/native-sequence-self-clearance";
import {
  clearSequenceKeywordTab,
  sequenceTabFrameContacts,
} from "../src/native-sequence-tab-clearance";
import { measureSequenceTabInsets } from "../src/native-sequence-tabs";

Reflect.set(globalThis, "ZugumiSequenceKeywordTabProbe", {
  repair: clearSequenceKeywordTab,
  measure: measureSequenceTabInsets,
  captions: sequenceCaptionsAvoidSequenceInk,
  frameContacts: sequenceTabFrameContacts,
  prepareHeaders: prepareSequenceHeaderClearance,
  ink: measureSequenceMessageInk,
  fit: fitSequenceRetainedTextBoxes,
  source: sequenceMessageSource,
});
