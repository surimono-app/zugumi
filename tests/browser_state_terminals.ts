import {
  compactStateTerminals,
  planStateTerminals,
  stateTerminalSource,
} from "../src/native-state-terminals";

Reflect.set(globalThis, "ZugumiStateTerminalProbe", {
  apply: compactStateTerminals,
  plan: planStateTerminals,
  source: stateTerminalSource,
});
