import { redistributeSequenceSelfMessageColumns } from "../src/native-sequence-caption-columns";
import { auditSequenceMessageInk } from "../src/native-sequence-caption-messages";
import { measureSequenceMessageInk } from "../src/native-sequence-message-clearance";
import { trySequenceSameRowHeadings } from "../src/native-sequence-self-heading";
import {
  clearSequenceUnscaledKeywordTab,
  clearSequenceWrappedHeadingTab,
} from "../src/native-sequence-tab-clearance";
import { measureSequenceTabInsets } from "../src/native-sequence-tabs";

Reflect.set(globalThis, "ZugumiSequenceSameRowProbe", {
  repair: redistributeSequenceSelfMessageColumns,
  wrap: trySequenceSameRowHeadings,
  audit: auditSequenceMessageInk,
  ink: measureSequenceMessageInk,
  tabs: clearSequenceWrappedHeadingTab,
  ordinaryTabs: clearSequenceUnscaledKeywordTab,
  measureTabs: measureSequenceTabInsets,
});
