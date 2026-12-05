import { protectErRelationshipLabels } from "../src/native-er-visibility";

Object.assign(globalThis, {
  zugumiErVisibilityProbe: { apply: protectErRelationshipLabels },
});
