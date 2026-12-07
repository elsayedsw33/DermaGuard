import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { cases, statuses } from "./fixtures";
import type { CaseStatus, SampleCase } from "./fixtures";
import {
  Arrow,
  CaseDate,
  RecordDetails,
  DesignPreviewNotice,
  SampleImage,
  Status,
} from "./shared";
import type { OpenCase } from "./shared";

type DeskProps = { record: SampleCase; open: OpenCase };

function ImageCanvas({ record }: { record: SampleCase }) {
  const { t, i18n } = useTranslation();
  const [zoom, setZoom] = useState(1);
  const percentage = new Intl.NumberFormat(i18n.resolvedLanguage, {
    style: "percent",
  });
  return (
    <section className="image-canvas" aria-label={t("ui.sampleImage")}>
      <div className="viewer-tools">
        <button
          type="button"
          disabled={zoom === 1}
          onClick={() => setZoom(zoom - 0.25)}
          aria-label={t("ui.zoomOut")}
        >
          −
        </button>
        <button
          type="button"
          disabled={zoom === 2.5}
          onClick={() => setZoom(zoom + 0.25)}
          aria-label={t("ui.zoomIn")}
        >
          +
        </button>
        <button type="button" onClick={() => setZoom(1)}>
          {t("ui.fit")}
        </button>
        <output>{percentage.format(zoom)}</output>
      </div>
      <figure
        className="image-viewport"
        tabIndex={zoom > 1 ? 0 : undefined}
        aria-label={t("ui.sampleImage")}
      >
        <div style={{ inlineSize: `${zoom * 100}%` }}>
          <SampleImage record={record} />
        </div>
      </figure>
    </section>
  );
}

export function Glassplate({ record, open }: DeskProps) {
  const { t } = useTranslation();
  return (
    <main id="content" className="image-desk" tabIndex={-1}>
      <h1>{t("designs.glassplate.title")}</h1>
      <div className="image-desk-grid">
        <section className="filmstrip" aria-label={t("ui.cases")}>
          <h2>{t("ui.cases")}</h2>
          {cases.map((item) => (
            <button
              type="button"
              key={item.id}
              onClick={() => open(item)}
              aria-pressed={record.id === item.id}
            >
              <SampleImage record={item} decorative />
              <span>
                <strong>{t("ui.sample", { number: item.number })}</strong>
                <Status status={item.status} />
              </span>
            </button>
          ))}
        </section>
        <ImageCanvas key={record.id} record={record} />
        <aside className="glass-inspector" aria-label={t("ui.inspector")}>
          <h2>{t("ui.inspector")}</h2>
          <div aria-live="polite">
            <h3>{t("ui.sample", { number: record.number })}</h3>
            <RecordDetails record={record} />
          </div>
          <DesignPreviewNotice />
        </aside>
      </div>
    </main>
  );
}

const dates = [...new Set(cases.map((record) => record.date))].sort();

export function Daybook({ record, open }: DeskProps) {
  const { t } = useTranslation();
  const [newestFirst, setNewestFirst] = useState(true);
  return (
    <main id="content" className="timeline-main" tabIndex={-1}>
      <section className="timeline-body">
        <div className="timeline-heading">
          <h1>{t("designs.daybook.title")}</h1>
          <button
            type="button"
            className="quiet-button"
            onClick={() => setNewestFirst(!newestFirst)}
          >
            {t(newestFirst ? "ui.newest" : "ui.oldest")}
          </button>
        </div>
        <div className="timeline-groups">
          {(newestFirst ? [...dates].reverse() : dates).map((date) => (
            <section className="timeline-date" key={date}>
              <h2>
                <CaseDate date={date} />
              </h2>
              <ol>
                {cases
                  .filter((item) => item.date === date)
                  .map((item) => (
                    <li key={item.id}>
                      <button
                        type="button"
                        onClick={() => open(item)}
                        aria-pressed={record.id === item.id}
                      >
                        <span className="timeline-thumb" aria-hidden="true" />
                        <strong>
                          {t("ui.sample", { number: item.number })}
                        </strong>
                        <Status status={item.status} />
                      </button>
                    </li>
                  ))}
              </ol>
            </section>
          ))}
        </div>
      </section>
      <aside className="timeline-inspector" aria-live="polite">
        <h2>{t("ui.sample", { number: record.number })}</h2>
        <figure>
          <SampleImage record={record} />
        </figure>
        <DesignPreviewNotice />
        <RecordDetails record={record} />
      </aside>
    </main>
  );
}

export function Relay() {
  const { t } = useTranslation();
  const [caseId, setCaseId] = useState<string>(cases[0].id);
  const [step, setStep] = useState(0);
  const record = cases.find((item) => item.id === caseId) ?? cases[0];
  const heading = useRef<HTMLHeadingElement>(null);
  const previousStep = useRef(step);
  useEffect(() => {
    if (previousStep.current !== step) heading.current?.focus();
    previousStep.current = step;
  }, [step]);
  const steps = ["ui.choose", "ui.inspect", "ui.finish"] as const;
  return (
    <main id="content" className="walkthrough" tabIndex={-1}>
      <h1>{t("designs.relay.title")}</h1>
      <ol className="relay-steps">
        {steps.map((label, index) => (
          <li
            key={label}
            aria-current={index === step ? "step" : undefined}
            data-passed={index < step}
          >
            <span aria-hidden="true">{index < step ? "✓" : index + 1}</span>
            {t(label)}
          </li>
        ))}
      </ol>
      <section className="relay-card">
        <h2 tabIndex={-1} ref={heading}>
          {t(step === 2 ? "ui.complete" : (steps[step] ?? "ui.choose"))}
        </h2>
        {step === 0 && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setStep(1);
            }}
          >
            <fieldset>
              <legend className="visually-hidden">{t("ui.choose")}</legend>
              {cases.map((item) => (
                <label key={item.id} className="relay-option">
                  <input
                    type="radio"
                    name="demo-case"
                    checked={record.id === item.id}
                    onChange={() => setCaseId(item.id)}
                  />
                  <bdi>{item.id}</bdi>
                  <strong>{t("ui.sample", { number: item.number })}</strong>
                  <Status status={item.status} />
                </label>
              ))}
            </fieldset>
            <div className="relay-actions">
              <DesignPreviewNotice />
              <button type="submit" className="primary-button">
                {t("ui.inspect")} <Arrow />
              </button>
            </div>
          </form>
        )}
        {step === 1 && (
          <>
            <div className="relay-record">
              <figure>
                <SampleImage record={record} />
              </figure>
              <div>
                <h3>{t("ui.sample", { number: record.number })}</h3>
                <RecordDetails record={record} />
              </div>
            </div>
            <DesignPreviewNotice />
            <div className="relay-actions">
              <button
                type="button"
                className="quiet-button"
                onClick={() => setStep(0)}
              >
                {t("ui.back")}
              </button>
              <button
                type="button"
                className="primary-button"
                onClick={() => setStep(2)}
              >
                {t("ui.finish")} <Arrow />
              </button>
            </div>
          </>
        )}
        {step === 2 && (
          <>
            <p>
              {t("ui.walkthroughDone", {
                caseName: t("ui.sample", { number: record.number }),
              })}
            </p>
            <button
              type="button"
              className="primary-button"
              onClick={() => setStep(0)}
            >
              {t("ui.again")}
            </button>
          </>
        )}
      </section>
    </main>
  );
}

export function Ledger({ record, open }: DeskProps) {
  const { t } = useTranslation();
  return (
    <main id="content" className="ledger-main" tabIndex={-1}>
      <section className="ledger-index">
        <h1>{t("designs.ledger.title")}</h1>
        <h2>{t("ui.fileIndex")}</h2>
        {cases.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={record.id === item.id}
            onClick={() => open(item)}
          >
            <bdi>{item.id}</bdi>
            <strong>{t("ui.sample", { number: item.number })}</strong>
            <Arrow />
          </button>
        ))}
      </section>
      <article className="ledger-sheet" aria-live="polite">
        <div className="ledger-sheet-heading">
          <span>{t("ui.record")}</span>
          <bdi>{record.id}</bdi>
        </div>
        <h2>{t("ui.sample", { number: record.number })}</h2>
        <RecordDetails record={record} />
        <figure>
          <SampleImage record={record} />
          <figcaption>{t("ui.sampleImage")}</figcaption>
        </figure>
        <DesignPreviewNotice />
      </article>
    </main>
  );
}

export function Pulse({ open }: { open: OpenCase }) {
  const { t, i18n } = useTranslation();
  const [filter, setFilter] = useState<CaseStatus | "all">("all");
  const number = new Intl.NumberFormat(i18n.resolvedLanguage);
  const metrics = ["all", ...statuses] as const;
  const visible =
    filter === "all"
      ? cases
      : cases.filter((record) => record.status === filter);
  const dayCounts = dates.map((date) => ({
    date,
    count: cases.filter((record) => record.date === date).length,
  }));
  const highest = Math.max(...dayCounts.map(({ count }) => count));
  return (
    <main id="content" className="pulse-main" tabIndex={-1}>
      <h1>{t("designs.pulse.title")}</h1>
      <div className="pulse-metrics">
        {metrics.map((status) => (
          <button
            type="button"
            key={status}
            className={`metric metric-${status}`}
            aria-controls="pulse-recent"
            aria-pressed={filter === status}
            onClick={() => setFilter(status)}
          >
            <span>{t(status === "all" ? "ui.total" : `ui.${status}`)}</span>
            <strong>
              {number.format(
                status === "all"
                  ? cases.length
                  : cases.filter((record) => record.status === status).length,
              )}
            </strong>
          </button>
        ))}
      </div>
      <div className="pulse-bottom">
        <section className="pulse-activity">
          <h2>{t("ui.byDay")}</h2>
          <ul>
            {dayCounts.map(({ date, count }) => (
              <li key={date}>
                <CaseDate date={date} />
                <span className="pulse-track" aria-hidden="true">
                  <span style={{ blockSize: `${(count / highest) * 100}%` }} />
                </span>
                <strong>{number.format(count)}</strong>
              </li>
            ))}
          </ul>
        </section>
        <section className="pulse-recent" id="pulse-recent">
          <h2>{t("ui.recent")}</h2>
          <ul>
            {visible.map((record) => (
              <li key={record.id}>
                <button type="button" onClick={() => open(record)}>
                  <span>
                    <strong>{t("ui.sample", { number: record.number })}</strong>
                    <Status status={record.status} />
                  </span>
                  <Arrow />
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
