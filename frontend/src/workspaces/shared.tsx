import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import { caseImage, statuses } from "./fixtures";
import type { CaseStatus, SampleCase } from "./fixtures";

export type OpenCase = (record: SampleCase) => void;

export function Arrow() {
  return (
    <span aria-hidden="true" className="flow-arrow">
      →
    </span>
  );
}

export function CaseDate({
  date,
  long = false,
}: {
  date: string;
  long?: boolean;
}) {
  const { i18n } = useTranslation();
  const formatter = new Intl.DateTimeFormat(i18n.resolvedLanguage, {
    day: "numeric",
    month: long ? "long" : "short",
    ...(long && { year: "numeric" }),
    timeZone: "UTC",
  });
  return <time dateTime={date}>{formatter.format(new Date(date))}</time>;
}

export function Status({ status }: { status: CaseStatus }) {
  const { t } = useTranslation();
  return (
    <span className={`case-status status-${status}`}>
      <i aria-hidden="true" />
      {t(`ui.${status}`)}
    </span>
  );
}

export function SampleImage({
  record,
  decorative = false,
}: {
  record: SampleCase;
  decorative?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <img
      src={caseImage(record)}
      alt={decorative ? "" : t("ui.imageAlt", { number: record.number })}
    />
  );
}

export function RecordDetails({ record }: { record: SampleCase }) {
  const { t } = useTranslation();
  return (
    <dl className="record-details">
      <div>
        <dt>{t("ui.id")}</dt>
        <dd>
          <bdi>{record.id}</bdi>
        </dd>
      </div>
      <div>
        <dt>{t("ui.status")}</dt>
        <dd>
          <Status status={record.status} />
        </dd>
      </div>
      <div>
        <dt>{t("ui.module")}</dt>
        <dd>{t("ui.skin")}</dd>
      </div>
      <div>
        <dt>{t("ui.date")}</dt>
        <dd>
          <CaseDate date={record.date} long />
        </dd>
      </div>
    </dl>
  );
}

export function DesignPreviewNotice() {
  const { t } = useTranslation();
  return <p className="record-notice">{t("ui.readOnly")}</p>;
}

export function RecordDialog({
  record,
  onClose,
}: {
  record: SampleCase | undefined;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDialogElement>(null);
  const open = Boolean(record);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="record-dialog"
      aria-labelledby="record-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      {record && (
        <>
          <div className="record-dialog-head">
            <h2 id="record-title">
              {t("ui.sample", { number: record.number })}
            </h2>
            <button type="button" className="quiet-button" onClick={onClose}>
              {t("ui.close")}
            </button>
          </div>
          <figure className="record-image">
            <SampleImage record={record} />
          </figure>
          <RecordDetails record={record} />
          <DesignPreviewNotice />
        </>
      )}
    </dialog>
  );
}

export function Search({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="case-search">
      <span className="search-glyph" aria-hidden="true" />
      <input
        type="search"
        aria-label={t("ui.search")}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={t("ui.search")}
      />
      {value && (
        <button
          type="button"
          className="erase-search"
          onClick={() => onChange("")}
          aria-label={t("ui.clear")}
        >
          ×
        </button>
      )}
    </div>
  );
}

export function StatusFilter({
  value,
  onChange,
}: {
  value: CaseStatus | "all";
  onChange: (value: CaseStatus | "all") => void;
}) {
  const { t } = useTranslation();
  return (
    <label className="select-control">
      <span>{t("ui.status")}</span>
      <select
        value={value}
        onChange={(event) => {
          const status = statuses.find((item) => item === event.target.value);
          onChange(status ?? "all");
        }}
      >
        <option value="all">{t("ui.all")}</option>
        {statuses.map((status) => (
          <option key={status} value={status}>
            {t(`ui.${status}`)}
          </option>
        ))}
      </select>
    </label>
  );
}
