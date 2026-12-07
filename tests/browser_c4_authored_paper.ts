import { c4AuthoredCaptionCandidates } from "../src/c4-authored-captions";
import { c4AuthoredProbe } from "./browser_c4_authored_captions";

Object.assign(globalThis, {
  ZugumiC4AuthoredProbe: c4AuthoredProbe,
  ZugumiC4AuthoredPaperProbe: { candidates: c4AuthoredCaptionCandidates },
});
