import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";

import { ApiError } from "../../api/demo";
import type {
  DemoVisitDetails,
  VisitNotes,
  VisitNotesUpdate,
} from "../../api/demo";
import { CaseDate } from "../../workspaces/shared";
import { errorKey } from "./demo-errors";
import { caseWriteKey } from "./demo-query-keys";

export function DemoVisitNotes({ visit }: { visit: DemoVisitDetails }) {
  const { t } = useTranslation();
  return (
    <>
      {visit.summary && (
        <div>
          <dt>{t("demo.visit.summary")}</dt>
          <dd dir="auto">{visit.summary}</dd>
        </div>
      )}
      {visit.prescription && (
        <div>
          <dt>{t("demo.visit.prescription")}</dt>
          <dd dir="auto">{visit.prescription}</dd>
        </div>
      )}
    </>
  );
}

function VisitNotesForm({
  previous,
  pending,
  onSave,
}: {
  previous: VisitNotes;
  pending: boolean;
  onSave: (input: VisitNotesUpdate) => void;
}) {
  const { t } = useTranslation();
  const { handleSubmit, register, setFocus, formState } = useForm({
    defaultValues: {
      summary: previous.summary ?? "",
      prescription: previous.prescription ?? "",
    },
  });
  useEffect(() => setFocus("summary"), [setFocus]);

  return (
    <form
      id="case-visit-notes-form"
      className="demo-form"
      onSubmit={handleSubmit((values) =>
        onSave({
          previous,
          notes: {
            summary: values.summary.trim() || null,
            prescription: values.prescription.trim() || null,
          },
        }),
      )}
    >
      <fieldset className="demo-fields" disabled={pending}>
        <legend className="visually-hidden">{t("demo.visit.edit")}</legend>
        <label className="demo-field">
          <span>{t("demo.visit.summary")}</span>
          <textarea
            rows={3}
            dir="auto"
            maxLength={1000}
            {...register("summary")}
          />
        </label>
        <label className="demo-field">
          <span>{t("demo.visit.prescription")}</span>
          <textarea
            rows={3}
            dir="auto"
            maxLength={1500}
            {...register("prescription")}
          />
        </label>
      </fieldset>
      <button
        type="submit"
        className="primary-button demo-submit"
        disabled={pending || !formState.isDirty}
      >
        {t(pending ? "demo.visit.saving" : "demo.visit.save")}
      </button>
    </form>
  );
}

export function DemoVisitPanel({
  visit,
  canEdit,
  saveNotes,
  onSaved,
  onRefresh,
}: {
  visit?: DemoVisitDetails;
  canEdit: boolean;
  saveNotes: (input: VisitNotesUpdate) => Promise<VisitNotes>;
  onSaved: (notes: VisitNotes) => void;
  onRefresh: () => void;
}) {
  const { t } = useTranslation();
  const [previous, setPrevious] = useState<VisitNotes | null>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const save = useMutation({
    mutationKey: caseWriteKey,
    mutationFn: saveNotes,
    onSuccess: (notes) => {
      onSaved(notes);
      setPrevious(null);
    },
    onError: (error) => {
      if (error instanceof ApiError && [403, 409].includes(error.status))
        onRefresh();
    },
  });
  const saved = save.isSuccess;
  useEffect(() => {
    if (saved) editButton.current?.focus();
  }, [saved]);
  const editing = canEdit && previous !== null;
  const showReadout =
    visit &&
    (visit.visit_date ||
      visit.examining_doctor ||
      (!editing && (visit.summary || visit.prescription)));
  if (!showReadout && !canEdit && !save.error) return null;

  function toggleEditing() {
    save.reset();
    setPrevious(
      editing
        ? null
        : {
            summary: visit?.summary ?? null,
            prescription: visit?.prescription ?? null,
          },
    );
  }

  return (
    <section className="register-panel demo-panel" aria-labelledby="case-visit">
      <div className="demo-visit-panel-header">
        <h2 id="case-visit">{t("demo.visit.title")}</h2>
        {canEdit && (
          <button
            ref={editButton}
            type="button"
            className="quiet-button"
            disabled={save.isPending}
            aria-expanded={editing}
            aria-controls={editing ? "case-visit-notes-form" : undefined}
            onClick={toggleEditing}
          >
            {t(editing ? "demo.visit.cancelEdit" : "demo.visit.edit")}
          </button>
        )}
      </div>
      {showReadout && (
        <dl className="demo-review-details">
          {visit.visit_date && (
            <div>
              <dt>{t("demo.visit.date")}</dt>
              <dd>
                <CaseDate date={visit.visit_date} long />
              </dd>
            </div>
          )}
          {visit.examining_doctor && (
            <div>
              <dt>{t("demo.visit.doctor")}</dt>
              <dd>
                <bdi>{visit.examining_doctor}</bdi>
              </dd>
            </div>
          )}
          {!editing && <DemoVisitNotes visit={visit} />}
        </dl>
      )}
      {editing && (
        <VisitNotesForm
          previous={previous}
          pending={save.isPending}
          onSave={save.mutate}
        />
      )}
      {save.error && <p role="alert">{t(errorKey(save.error))}</p>}
      {saved && <p role="status">{t("demo.visit.saved")}</p>}
    </section>
  );
}
