import { describe, expect, it } from "vitest";

import ar from "../i18n/locales/ar.json";
import en from "../i18n/locales/en.json";
import { designs, findDesign } from "./catalog";
import { cases, filterCases, getCase } from "./fixtures";

describe("workspace routes", () => {
  it("provides ten unique designs and preserves old numeric links", () => {
    expect(new Set(designs).size).toBe(10);
    designs.forEach((design, index) => {
      expect(findDesign(design)).toBe(design);
      expect(findDesign(String(index + 1).padStart(2, "0"))).toBe(design);
    });
    expect(findDesign("11")).toBeUndefined();
    expect(findDesign("unknown")).toBeUndefined();
  });

  it("provides the same catalog and UI strings in English and Arabic", () => {
    expect(Object.keys(en.designs)).toEqual([...designs]);
    expect(Object.keys(ar.designs)).toEqual([...designs]);
    expect(Object.keys(en.ui).sort()).toEqual(Object.keys(ar.ui).sort());
    expect(Object.keys(en.demo)).toEqual(Object.keys(ar.demo));
    expect(Object.keys(en.demo.history)).toEqual(Object.keys(ar.demo.history));
    expect(Object.keys(en.demo.fields)).toEqual(Object.keys(ar.demo.fields));
    expect(Object.keys(en.demo.values)).toEqual(Object.keys(ar.demo.values));
    expect(Object.keys(en.demo.status)).toEqual(Object.keys(ar.demo.status));
    expect(Object.keys(en.demo.results)).toEqual(Object.keys(ar.demo.results));
    expect(Object.keys(en.demo.results.stages)).toEqual(
      Object.keys(ar.demo.results.stages),
    );
    expect(Object.keys(en.demo.results.decisions)).toEqual(
      Object.keys(ar.demo.results.decisions),
    );
    for (const design of designs) {
      expect(Object.keys(en.designs[design])).toEqual(
        Object.keys(ar.designs[design]),
      );
    }
  });
});

describe("synthetic records", () => {
  it("matches case references, localized titles and statuses", () => {
    expect(filterCases(cases, " dg-02 ", "all", (record) => record.id)).toEqual(
      [cases[1]],
    );
    expect(filterCases(cases, "الحالة", "reviewed", () => "الحالة")).toEqual([
      cases[2],
    ]);
    expect(
      filterCases(cases, "dg-01", "reviewed", (record) => record.id),
    ).toEqual([]);
    expect(getCase("DG-03")).toEqual(cases[2]);
    expect(getCase("unknown")).toBeUndefined();
  });
});
