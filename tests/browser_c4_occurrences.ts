import {
  assertC4OccurrenceSvg,
  prepareC4OccurrenceRoutes,
} from "../src/c4-occurrence-routes";
import { c4OccurrencePlan, renderC4Occurrences } from "../src/c4-occurrences";
import { withMermaidInstance } from "../src/engines/official";

Object.assign(globalThis, {
  ZugumiC4OccurrenceProbe: {
    plan: c4OccurrencePlan,
    prepare: prepareC4OccurrenceRoutes,
    assert: assertC4OccurrenceSvg,
    render: renderC4Occurrences,
    transaction: withMermaidInstance,
  },
});
