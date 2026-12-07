export const designs = [
  "field-notes",
  "switchyard",
  "glassplate",
  "dispatch",
  "atlas",
  "daybook",
  "relay",
  "signal",
  "ledger",
  "pulse",
] as const;

export type Design = (typeof designs)[number];

export function findDesign(
  value: string | null | undefined,
): Design | undefined {
  return designs.find(
    (design, index) =>
      value === design || value === String(index + 1).padStart(2, "0"),
  );
}

const preferenceKey = "dermaguard-ui-choice";

export function readDesignPreference() {
  try {
    return findDesign(window.localStorage.getItem(preferenceKey));
  } catch {
    return undefined;
  }
}

export function writeDesignPreference(design: Design | undefined) {
  try {
    if (design) {
      window.localStorage.setItem(preferenceKey, design);
    } else {
      window.localStorage.removeItem(preferenceKey);
    }
  } catch {
    // The current tab can still use the preference when browser storage is unavailable.
  }
}
