import { protectTimelineTitle } from "../src/native-timeline-title";

Object.assign(globalThis, { TimelineTitleProbe: { protectTimelineTitle } });
