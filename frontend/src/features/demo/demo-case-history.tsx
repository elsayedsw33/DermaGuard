import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { CaseHistoryEntry } from "../../api/demo";
import { CaseDate } from "../../workspaces/shared";

const statuses = [
  "all",
  "draft",
  "processing",
  "awaiting_review",
  "reviewed",
  "archived",
] as const satisfies readonly ("all" | CaseHistoryEntry["status"])[];
const overview = ["all", "processing", "awaiting_review", "reviewed"] as const;

export type HistoryStatus = (typeof statuses)[number];

export function DemoCaseHistory({
  records,
  search,
  status,
  savedId,
  canPredict,
  onSearch,
  onStatus,
  onClear,
}: {
  records: CaseHistoryEntry[];
  search: string;
  status: HistoryStatus;
  savedId: string | undefined;
  canPredict: boolean;
  onSearch: (value: string) => void;
  onStatus: (value: HistoryStatus) => void;
  onClear: () => void;
}) {
  const { t, i18n } = useTranslation();
  const formatCount = new Intl.NumberFormat(i18n.resolvedLanguage);
  const statusLabel = (value: HistoryStatus) =>
    t(
      value === "all"
        ? "demo.history.active"
        : value === "draft" && !canPredict
          ? "demo.specialties.savedStatus"
          : `demo.status.${value}`,
    );
  const totals: Record<CaseHistoryEntry["status"], number> = {
    draft: 0,
    processing: 0,
    awaiting_review: 0,
    reviewed: 0,
    archived: 0,
  };
  for (const record of records) totals[record.status] += 1;
  const activeCount = records.length - totals.archived;
  const total = status === "archived" ? totals.archived : activeCount;

  const term = search.trim().toLowerCase();
  const matches = records.filter(
    (record) =>
      (status === "all"
        ? record.status !== "archived"
        : record.status === status) &&
      (record.id.toLowerCase().includes(term) ||
        record.patient_name.toLowerCase().includes(term) ||
        record.patient_reference.toLowerCase().includes(term)),
  );

  return (
    <>
      <section className="demo-overview" aria-labelledby="demo-overview-title">
        <h2 id="demo-overview-title">{t("demo.history.overview")}</h2>
        <div className="demo-overview-metrics">
          {overview
            .filter((value) => canPredict || value === "all")
            .map((value) => (
              <button
                key={value}
                className="demo-metric"
                type="button"
                aria-pressed={status === value}
                aria-controls="demo-history"
                onClick={() => onStatus(value)}
              >
                <span>
                  {t(
                    value === "all"
                      ? "demo.savedCases"
                      : `demo.status.${value}`,
                  )}
                </span>
                <strong>
                  {formatCount.format(
                    value === "all" ? activeCount : totals[value],
                  )}
                </strong>
              </button>
            ))}
        </div>
      </section>
      <section
        id="demo-history"
        className="register-panel demo-panel demo-history"
        aria-labelledby="demo-history-title"
      >
        <h2 id="demo-history-title">{t("demo.history.title")}</h2>
        <div
          className="demo-history-filters"
          role="search"
          aria-label={t("demo.history.title")}
        >
          <div className="demo-field">
            <label htmlFor="demo-history-search">{t("ui.search")}</label>
            <div className="case-search">
              <span className="search-glyph" aria-hidden="true" />
              <input
                id="demo-history-search"
                type="search"
                autoComplete="off"
                value={search}
                placeholder={t("demo.history.searchHint")}
                onChange={(event) => onSearch(event.target.value)}
              />
            </div>
          </div>
          <label className="demo-field">
            <span>{t("ui.status")}</span>
            <select
              value={status}
              onChange={(event) =>
                onStatus(
                  statuses.find((value) => value === event.target.value) ??
                    "all",
                )
              }
            >
              {statuses
                .filter(
                  (value) =>
                    canPredict ||
                    value === "all" ||
                    value === "draft" ||
                    value === "reviewed" ||
                    value === "archived",
                )
                .map((value) => (
                  <option key={value} value={value}>
                    {statusLabel(value)}
                  </option>
                ))}
            </select>
          </label>
          {(search || status !== "all") && (
            <button className="quiet-button" type="button" onClick={onClear}>
              {t("demo.history.clearFilters")}
            </button>
          )}
        </div>
        {matches.length > 0 && (
          <table
            className="demo-saved-table"
            aria-labelledby="demo-history-title"
          >
            <thead>
              <tr>
                <th scope="col">{t("demo.patient")}</th>
                <th scope="col">{t("ui.status")}</th>
              </tr>
            </thead>
            <tbody>
              {matches.map((record) => {
                return (
                  <tr key={record.id} data-recent={record.id === savedId}>
                    <th scope="row">
                      <span className="demo-saved-meta">
                        <Link
                          to={`?case=${encodeURIComponent(record.id)}`}
                          aria-label={t("demo.history.openPatientCase", {
                            name: record.patient_name,
                          })}
                        >
                          <bdi>{record.patient_name}</bdi>
                        </Link>
                        <CaseDate date={record.created_at} long />
                      </span>
                    </th>
                    <td>
                      <span className={`case-status status-${record.status}`}>
                        <i aria-hidden="true" />
                        {statusLabel(record.status)}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        <p className="demo-history-count" role="status">
          {matches.length
            ? t("demo.history.count", {
                shown: formatCount.format(matches.length),
                total: formatCount.format(total),
              })
            : t(total ? "demo.history.noMatches" : "demo.empty")}
        </p>
      </section>
    </>
  );
}
