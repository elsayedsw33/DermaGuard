export const statuses = ["awaiting_review", "processing", "reviewed"] as const;
export type CaseStatus = (typeof statuses)[number];

export type SampleCase = {
  id: string;
  number: string;
  date: string;
  status: CaseStatus;
  image: 1 | 2;
};

export const cases = [
  {
    id: "DG-01",
    number: "01",
    date: "2026-06-09",
    status: "awaiting_review",
    image: 1,
  },
  {
    id: "DG-02",
    number: "02",
    date: "2026-06-08",
    status: "processing",
    image: 2,
  },
  {
    id: "DG-03",
    number: "03",
    date: "2026-06-08",
    status: "reviewed",
    image: 1,
  },
] as const satisfies readonly [SampleCase, ...SampleCase[]];

export function getCase(id: string | null) {
  return cases.find((record) => record.id === id);
}

export function filterCases(
  records: readonly SampleCase[],
  query: string,
  status: CaseStatus | "all",
  getText: (record: SampleCase) => string,
) {
  const term = query.trim().toLowerCase();
  return records.filter(
    (record) =>
      (status === "all" || record.status === status) &&
      `${record.id} ${getText(record)}`.toLowerCase().includes(term),
  );
}

export function caseImage(record: SampleCase) {
  return `${import.meta.env.BASE_URL}samples/synthetic-lesion-example-0${record.image}.png`;
}
