import { sequenceCaptionsAvoidSequenceInk } from "../src/native-sequence-caption-ink";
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
});
