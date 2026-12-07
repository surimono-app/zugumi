import { expect, test } from "bun:test";
import { sequenceHeightSource } from "../src/native-sequence-height";
import { sequenceMessageSource } from "../src/native-sequence-self-clearance";

const preamble =
  "sequenceDiagram\nparticipant A as Client\nparticipant B as Service\nparticipant C as Store\n";
const inline = `${preamble}A->>+B: request
loop Order is active
B->>+B: inspect
B-->>-B: inspected
end
B->>C: persist
B-->>-A: reply
`;
const explicit = `${preamble}A->>B: request
activate B
loop Order is active
B->>B: inspect
activate B
B-->>B: inspected
deactivate B
end
B->>C: persist
B-->>A: reply
deactivate B
`;

test("inline activations bind to the same event sequence as their explicit form", () => {
  expect(sequenceHeightSource(inline)).toEqual(sequenceHeightSource(explicit));
  expect(sequenceMessageSource(inline)).toEqual(
    sequenceMessageSource(explicit),
  );
  expect(sequenceMessageSource(inline)?.activationEvents).toEqual([
    { start: "i1", end: "i10", owner: "B", depth: 0 },
    { start: "i4", end: "i6", owner: "B", depth: 1 },
  ]);
  expect(
    sequenceMessageSource(inline)?.messages.map(({ id, active }) => ({
      id,
      active,
    })),
  ).toEqual([
    { id: "i0", active: 0 },
    { id: "i3", active: 1 },
    { id: "i5", active: 2 },
    { id: "i8", active: 1 },
    { id: "i9", active: 1 },
  ]);
});

test("inline deactivation belongs to the sender, including nested and mixed forms", () => {
  const mixed = inline.replace("B->>+B: inspect", "B->>B: inspect\nactivate B");
  expect(sequenceMessageSource(mixed)).toEqual(sequenceMessageSource(explicit));
  expect(sequenceMessageSource(inline)?.frames).toEqual([
    { id: "i7", kind: "loop", conditions: ["Order is active"] },
  ]);
});

test("comments, whitespace and CRLF do not add activation events", () => {
  const formatted = inline
    .replace("loop Order", "%% A->>+B: comment\n\nloop Order")
    .replaceAll("\n", "\r\n");
  expect(sequenceMessageSource(formatted)).toEqual(
    sequenceMessageSource(explicit),
  );
});

test("inline activation preserves hyphenated participant identities and message text", () => {
  const source =
    "sequenceDiagram\nparticipant api-client\nparticipant order_service\napi-client->>+order_service: request + keep - literal\norder_service-->>-api-client: reply\n";
  const parsed = sequenceMessageSource(source);
  expect(parsed?.messages[0]).toMatchObject({
    from: "api-client",
    to: "order_service",
    arrow: "->>",
    text: "request + keep - literal",
  });
  expect(parsed?.activationEvents).toEqual([
    { start: "i1", end: "i3", owner: "order_service", depth: 0 },
  ]);
});

test("unbalanced, ambiguous and unsupported activation forms remain outside the adapter", () => {
  for (const source of [
    `${preamble}A->>+B: open\n`,
    `${preamble}B-->>-A: close\n`,
    `${preamble}A->>+-B: ambiguous\n`,
    `${preamble}A->>++B: ambiguous\n`,
    `${preamble}A->>+Missing: unknown\nMissing-->>-A: reply\n`,
    inline.replace("loop Order", "autonumber\nloop Order"),
    inline.replace("inspect\n", "first<br/>second\n"),
    `${preamble}${"A->>+B: open\n".repeat(9)}${"B-->>-A: close\n".repeat(9)}`,
  ]) {
    expect(sequenceHeightSource(source)).toBeUndefined();
    expect(sequenceMessageSource(source)).toBeUndefined();
  }
});
