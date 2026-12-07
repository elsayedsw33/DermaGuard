import { useState } from "react";
import { useTranslation } from "react-i18next";

import { cases, filterCases, statuses } from "./fixtures";
import type { CaseStatus, SampleCase } from "./fixtures";
import {
  Arrow,
  CaseDate,
  DesignPreviewNotice,
  Search,
  Status,
  StatusFilter,
} from "./shared";
import type { OpenCase } from "./shared";

export function FieldNotes({ open }: { open: OpenCase }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const matches = filterCases(cases, query, "all", (record) =>
    t("ui.sample", { number: record.number }),
  );
  const featured = cases[0];
  return (
    <main id="content" className="journal" tabIndex={-1}>
      <div className="journal-margin">
        <strong>{t("designs.field-notes.name")}</strong>
      </div>
      <section className="journal-list">
        <h1>{t("designs.field-notes.title")}</h1>
        <Search value={query} onChange={setQuery} />
        {matches.length === 0 && <p role="status">{t("ui.noMatches")}</p>}
        {matches.map((record) => (
          <button
            className="journal-entry"
            type="button"
            key={record.id}
            onClick={() => open(record)}
          >
            <span className="journal-art" aria-hidden="true" />
            <span>
              <CaseDate date={record.date} long />
              <strong>{t("ui.sample", { number: record.number })}</strong>
              <Status status={record.status} />
            </span>
            <Arrow />
          </button>
        ))}
      </section>
      <aside className="journal-feature">
        <p>{t("ui.featured")}</p>
        <h2>{t("ui.sample", { number: featured.number })}</h2>
        <Status status={featured.status} />
        <div className="journal-art" aria-hidden="true" />
        <DesignPreviewNotice />
        <button
          type="button"
          className="primary-button"
          onClick={() => open(featured)}
        >
          {t("ui.open")} <Arrow />
        </button>
      </aside>
    </main>
  );
}

export function Switchyard({ open }: { open: OpenCase }) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const matches = filterCases(cases, query, "all", (record) =>
    t("ui.sample", { number: record.number }),
  );
  const number = new Intl.NumberFormat(i18n.resolvedLanguage);
  return (
    <main id="content" className="switchyard-main" tabIndex={-1}>
      <div className="board-heading">
        <h1>{t("designs.switchyard.title")}</h1>
        <Search value={query} onChange={setQuery} />
      </div>
      <div className="board-lanes">
        {statuses.map((status) => {
          const lane = matches.filter((record) => record.status === status);
          return (
            <section
              className={`board-lane lane-${status}`}
              key={status}
              aria-label={t(`ui.${status}`)}
            >
              <h2>
                <Status status={status} />
                <span className="lane-count">{number.format(lane.length)}</span>
              </h2>
              {lane.map((record) => (
                <button
                  className="board-card"
                  key={record.id}
                  type="button"
                  onClick={() => open(record)}
                >
                  <span className="board-art" aria-hidden="true" />
                  <span>
                    <strong>{t("ui.sample", { number: record.number })}</strong>
                    <bdi>{record.id}</bdi>
                    <CaseDate date={record.date} />
                  </span>
                  <Arrow />
                </button>
              ))}
              {lane.length === 0 && (
                <p className="small-note">{t("ui.emptyLane")}</p>
              )}
            </section>
          );
        })}
      </div>
    </main>
  );
}

export function Dispatch({ open }: { open: OpenCase }) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<CaseStatus | "all">("all");
  const [newestFirst, setNewestFirst] = useState(true);
  const matches = filterCases(cases, query, status, (record) =>
    t("ui.sample", { number: record.number }),
  );
  const records = newestFirst ? matches : [...matches].reverse();
  const count = new Intl.NumberFormat(i18n.resolvedLanguage).format(
    records.length,
  );

  return (
    <main id="content" className="register" tabIndex={-1}>
      <header className="register-title">
        <div>
          <h1>{t("designs.dispatch.title")}</h1>
          <p>{t("ui.preview")}</p>
        </div>
        <div className="register-art" aria-hidden="true">
          <span />
          <span />
          <i />
        </div>
      </header>

      <section className="register-panel" aria-label={t("ui.cases")}>
        <div className="register-toolbar">
          <div
            className="register-statuses"
            role="group"
            aria-label={t("ui.status")}
          >
            {(["all", ...statuses] as const).map((choice) => (
              <button
                key={choice}
                type="button"
                aria-pressed={status === choice}
                onClick={() => setStatus(choice)}
              >
                {t(`ui.${choice}`)}
              </button>
            ))}
          </div>
          <div className="register-filters">
            <Search value={query} onChange={setQuery} />
            <label className="select-control">
              <span className="visually-hidden">{t("ui.sort")}</span>
              <select
                value={newestFirst ? "newest" : "oldest"}
                onChange={(event) =>
                  setNewestFirst(event.target.value === "newest")
                }
              >
                <option value="newest">{t("ui.newest")}</option>
                <option value="oldest">{t("ui.oldest")}</option>
              </select>
            </label>
          </div>
        </div>

        <table>
          <thead>
            <tr>
              <th scope="col" className="register-ref">
                {t("ui.id")}
              </th>
              <th scope="col">{t("ui.name")}</th>
              <th scope="col">{t("ui.status")}</th>
              <th
                scope="col"
                className="register-date"
                aria-sort={newestFirst ? "descending" : "ascending"}
              >
                {t("ui.date")}
              </th>
              <th scope="col" className="register-action">
                <span className="visually-hidden">{t("ui.open")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {records.map((record) => (
              <tr key={record.id}>
                <td className="register-ref">
                  <bdi>{record.id}</bdi>
                </td>
                <th scope="row">
                  <button
                    type="button"
                    className="table-name"
                    onClick={() => open(record)}
                  >
                    {t("ui.sample", { number: record.number })}
                  </button>
                  <span className="register-compact-details">
                    <bdi>{record.id}</bdi>
                    <span aria-hidden="true">·</span>
                    <CaseDate date={record.date} />
                  </span>
                </th>
                <td>
                  <Status status={record.status} />
                </td>
                <td className="register-date">
                  <CaseDate date={record.date} />
                </td>
                <td className="register-action">
                  <button
                    className="table-open"
                    type="button"
                    onClick={() => open(record)}
                    aria-label={t("ui.openCaseByReference", {
                      reference: record.id,
                    })}
                  >
                    <Arrow />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <p className="register-summary" role="status">
          {records.length
            ? t("ui.recordCount", { total: count })
            : t("ui.noMatches")}
        </p>
      </section>
    </main>
  );
}

export function Atlas({ open }: { open: OpenCase }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<CaseStatus | "all">("all");
  const [newestFirst, setNewestFirst] = useState(true);
  const matches = filterCases(cases, query, status, (record) =>
    t("ui.sample", { number: record.number }),
  );
  const records = newestFirst ? matches : [...matches].reverse();
  return (
    <main id="content" className="atlas-main" tabIndex={-1}>
      <div className="atlas-heading">
        <h1>{t("designs.atlas.title")}</h1>
        <span aria-hidden="true" />
      </div>
      <div className="atlas-content">
        <div className="atlas-filters">
          <Search value={query} onChange={setQuery} />
          <StatusFilter value={status} onChange={setStatus} />
          <label className="select-control">
            <span>{t("ui.sort")}</span>
            <select
              value={newestFirst ? "newest" : "oldest"}
              onChange={(event) =>
                setNewestFirst(event.target.value === "newest")
              }
            >
              <option value="newest">{t("ui.newest")}</option>
              <option value="oldest">{t("ui.oldest")}</option>
            </select>
          </label>
        </div>
        <div className="atlas-grid">
          {records.map((record) => (
            <button
              type="button"
              key={record.id}
              onClick={() => open(record)}
              className="atlas-card"
            >
              <span
                className={`atlas-art atlas-art-${record.number}`}
                aria-hidden="true"
              />
              <span className="atlas-label">
                <strong>{t("ui.sample", { number: record.number })}</strong>
                <span>
                  <Status status={record.status} />
                  <Arrow />
                </span>
              </span>
            </button>
          ))}
        </div>
        {records.length === 0 && <p role="status">{t("ui.noMatches")}</p>}
      </div>
    </main>
  );
}

export function Signal({ open }: { open: OpenCase }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const matches = filterCases(
    cases,
    query,
    "all",
    (record: SampleCase) =>
      `${t("ui.sample", { number: record.number })} ${t(`ui.${record.status}`)}`,
  );
  return (
    <main id="content" className="signal-main" tabIndex={-1}>
      <div className="signal-stripes" aria-hidden="true" />
      <div className="signal-content">
        <h1>{t("designs.signal.title")}</h1>
        <form
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            if (matches[0]) open(matches[0]);
          }}
        >
          <Search value={query} onChange={setQuery} />
          <button
            type="submit"
            disabled={!matches.length}
            aria-label={t("ui.open")}
          >
            <Arrow />
          </button>
        </form>
        <DesignPreviewNotice />
        {matches.length === 0 && <p role="status">{t("ui.noMatches")}</p>}
        {matches.map((record) => (
          <button
            type="button"
            className="signal-result"
            key={record.id}
            onClick={() => open(record)}
          >
            <span className="signal-number" aria-hidden="true">
              {record.number}
            </span>
            <span className="signal-tile" aria-hidden="true" />
            <strong>{t("ui.sample", { number: record.number })}</strong>
            <Status status={record.status} />
            <Arrow />
          </button>
        ))}
      </div>
    </main>
  );
}
