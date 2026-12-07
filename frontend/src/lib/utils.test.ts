import { describe, expect, it } from "vitest";

import { cn } from "./utils";

describe("cn", () => {
  it("keeps the last conflicting utility class", () => {
    expect(cn("px-2 text-sm", "px-6 font-medium")).toBe(
      "text-sm px-6 font-medium",
    );
  });
});
