import { expect, test } from "bun:test";
import { releaseOverrides } from "../scripts/release-overrides";

test("current catalogue metadata validates version and existing identities without mutation", () => {
  const original = {
    schemaVersion: 1,
    version: "0.1.0-rc.29",
    cases: { diagram: { caption: "Current behavior", expectedWarnings: {} } },
  };
  const snapshot = JSON.stringify(original);
  const result = releaseOverrides("0.1.0-rc.29", ["diagram"], original);
  expect(result.get("diagram")?.caption).toBe("Current behavior");
  const changed = result.get("diagram");
  if (!changed) throw new Error("Missing validated metadata");
  changed.caption = "Locally changed";
  expect(JSON.stringify(original)).toBe(snapshot);
  expect(() => releaseOverrides("0.1.0-rc.28", ["diagram"], original)).toThrow(
    "current package version",
  );
  expect(() => releaseOverrides("0.1.0-rc.29", [], original)).toThrow(
    "known manuscript",
  );
  expect(() =>
    releaseOverrides("0.1.0-rc.29", ["diagram"], {
      ...original,
      cases: { diagram: { source: "changed" } },
    }),
  ).toThrow("known manuscript");
});
