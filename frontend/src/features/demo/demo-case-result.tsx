import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { z } from "zod";

import {
  ApiError,
  archiveCase,
  getCaseDetail,
  getCaseImageUrl,
  submitReview,
  updateCaseVisitNotes,
} from "../../api/demo";
import type {
  CaseDetail,
  DemoSpecialty,
  PredictionSummary,
  ReviewCreate,
  TokenResponse,
} from "../../api/demo";
import { Arrow, CaseDate } from "../../workspaces/shared";
import { errorKey } from "./demo-errors";
import { caseWriteKey } from "./demo-query-keys";
import { specialtyPath } from "./demo-specialties";
import { DemoVisitPanel } from "./demo-visit-notes";

type WithSession = <T>(operation: (token: string) => Promise<T>) => Promise<T>;

function CasePhoto({
  caseId,
  imageId,
  withSession,
}: {
  caseId: string;
  imageId: string;
  withSession: WithSession;
}) {
  const { t } = useTranslation();
  const [failedUrl, setFailedUrl] = useState<string>();
  const image = useQuery({
    queryKey: ["demo", "case-image", caseId, imageId],
    queryFn: ({ signal }) =>
      withSession((token) => getCaseImageUrl(token, caseId, imageId, signal)),
  });
  const url = image.data?.url;
  if (image.isPending) return <p role="status">{t("demo.loading")}</p>;
  if (image.error || failedUrl === url)
    return (
      <div className="demo-error">
        <p role="alert">{t("demo.results.imageUnavailable")}</p>
        <button
          type="button"
          className="quiet-button"
          disabled={image.isFetching}
          onClick={() => {
            void image.refetch().then((result) => {
              if (result.isSuccess) setFailedUrl(undefined);
            });
          }}
        >
          {t("demo.retry")}
        </button>
      </div>
    );
  return (
    <img
      className="demo-result-photo"
      src={url}
      alt={t("demo.results.imageAlt")}
      referrerPolicy="no-referrer"
      onError={() => setFailedUrl(url)}
    />
  );
}

function Probabilities({
  entries,
  stage,
}: {
  entries: [string, number][];
  stage?: string;
}) {
  const { t, i18n } = useTranslation();
  const labelGroup =
    stage === "disease"
      ? "demo.results.diseaseGroups"
      : stage === "mri_slice"
        ? "demo.mri.classes"
        : undefined;
  const percent = new Intl.NumberFormat(i18n.resolvedLanguage, {
    style: "percent",
    maximumFractionDigits: 1,
  });
  return (
    <ul className="demo-probabilities">
      {[...entries]
        .sort((left, right) => right[1] - left[1])
        .map(([label, value]) => (
          <li key={label}>
            <bdi>
              {labelGroup
                ? t(`${labelGroup}.${label}`, {
                    defaultValue: label,
                  })
                : label}
            </bdi>
            <span>{percent.format(value)}</span>
            <span className="demo-probability-track" aria-hidden="true">
              <span style={{ inlineSize: `${value * 100}%` }} />
            </span>
          </li>
        ))}
    </ul>
  );
}

function ModelStages({ prediction }: { prediction: PredictionSummary }) {
  const { t } = useTranslation();
  const probabilities = Object.entries(prediction.probabilities ?? {});
  const details = prediction.details;
  if (!details)
    return (
      <section className="demo-model-stage">
        {prediction.model_version && (
          <p>
            <span>{t("demo.results.version")}</span>{" "}
            <bdi>{prediction.model_version}</bdi>
          </p>
        )}
        <Probabilities entries={probabilities} />
      </section>
    );
  return (
    <div className="demo-stage-list">
      {details.stages.map((stage) => {
        const version = details.model_versions[stage];
        const prefix = `${stage}.`;
        const entries = probabilities
          .filter(([label]) => label.startsWith(prefix))
          .map(([label, value]): [string, number] => [
            label.slice(prefix.length),
            value,
          ]);
        return (
          <section className="demo-model-stage" key={stage}>
            <h3>
              {t(`demo.results.stages.${stage}`, { defaultValue: stage })}
            </h3>
            {version ? (
              <>
                <p>
                  <span>{t("demo.results.version")}</span>{" "}
                  <bdi>{version.version}</bdi>
                </p>
                <Probabilities entries={entries} stage={stage} />
              </>
            ) : (
              <p>{t("demo.results.skipped")}</p>
            )}
          </section>
        );
      })}
    </div>
  );
}

const caseDecisions = ["accept", "decline"] as const;
const aiDecisions = [
  ...caseDecisions,
  "confirm",
  "override",
  "inconclusive",
] as const;
const diagnosis = z.string().trim().min(1).max(160);
const comments = z.string().trim().max(4000);
const visitDetails = z.object({
  visit_date: z.iso.date().nullish(),
  examining_doctor: z.string().trim().min(1).max(100).nullish(),
  summary: z.string().nullish(),
  prescription: z.string().nullish(),
});
type ReviewFormValues = {
  decision: ReviewCreate["decision"] | "";
  diagnosis: string;
  comments: string;
};

function ReviewForm({
  predictionId,
  pending,
  error,
  onSubmit,
}: {
  predictionId?: string;
  pending: boolean;
  error: Error | null;
  onSubmit: (input: ReviewCreate) => void;
}) {
  const { t } = useTranslation();
  const form = useForm<ReviewFormValues>({
    defaultValues: { decision: "", diagnosis: "", comments: "" },
    shouldUnregister: true,
  });
  const decision = useWatch({ control: form.control, name: "decision" });
  function save(values: ReviewFormValues) {
    if (!values.decision) return;
    const input: ReviewCreate = {
      prediction_id: predictionId,
      decision: values.decision,
    };
    if (values.decision === "override")
      input.final_diagnosis = values.diagnosis.trim();
    if (values.comments.trim()) input.comments = values.comments.trim();
    onSubmit(input);
  }
  return (
    <form className="demo-form" onSubmit={form.handleSubmit(save)} noValidate>
      <fieldset className="demo-fields" disabled={pending}>
        <legend className="visually-hidden">{t("demo.results.review")}</legend>
        <label className="demo-field">
          <span>{t("demo.results.decision")}</span>
          <select
            {...form.register("decision", {
              required: t("demo.results.chooseDecision"),
            })}
            required
            aria-invalid={Boolean(form.formState.errors.decision)}
          >
            <option value="">{t("demo.results.chooseDecision")}</option>
            {(predictionId ? aiDecisions : caseDecisions).map((choice) => (
              <option key={choice} value={choice}>
                {t(`demo.results.decisions.${choice}`)}
              </option>
            ))}
          </select>
          {form.formState.errors.decision && (
            <span role="alert">{form.formState.errors.decision.message}</span>
          )}
        </label>
        {decision === "override" && (
          <label className="demo-field">
            <span>{t("demo.results.diagnosis")}</span>
            <input
              type="text"
              maxLength={160}
              {...form.register("diagnosis", {
                validate: (value) =>
                  diagnosis.safeParse(value).success ||
                  t("demo.results.diagnosisRequired"),
              })}
              required
              aria-invalid={Boolean(form.formState.errors.diagnosis)}
            />
            {form.formState.errors.diagnosis && (
              <span role="alert">
                {form.formState.errors.diagnosis.message}
              </span>
            )}
          </label>
        )}
        <label className="demo-field">
          <span>{t("demo.results.comments")}</span>
          <textarea
            rows={3}
            maxLength={4000}
            {...form.register("comments", {
              validate: (value) =>
                comments.safeParse(value).success || t("demo.invalidField"),
            })}
          />
          {form.formState.errors.comments && (
            <span role="alert">{form.formState.errors.comments.message}</span>
          )}
        </label>
        {error && (
          <p role="alert">
            {t(
              error instanceof ApiError && error.status === 409
                ? "demo.results.alreadyReviewed"
                : errorKey(error),
            )}
          </p>
        )}
        <button className="primary-button demo-submit" type="submit">
          {t(pending ? "demo.saving" : "demo.results.saveReview")}
        </button>
      </fieldset>
    </form>
  );
}

export function DemoCaseResult({
  caseId,
  specialty,
  user,
  canManageClinic,
  withSession,
  onCaseChange,
}: {
  caseId: string;
  specialty: DemoSpecialty;
  user: TokenResponse["user"];
  canManageClinic: boolean;
  withSession: WithSession;
  onCaseChange: () => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const detailKey = ["demo", user.id, specialty, "case", caseId];
  const result = useQuery({
    queryKey: detailKey,
    queryFn: ({ signal }) =>
      withSession((token) => getCaseDetail(token, caseId, specialty, signal)),
    refetchInterval: (query) =>
      query.state.data?.status === "processing" && !query.state.error
        ? 3500
        : false,
  });
  const review = useMutation({
    mutationFn: (input: ReviewCreate) =>
      withSession((token) => submitReview(token, caseId, input)),
    onSuccess: (savedReview) => {
      client.setQueryData<CaseDetail>(
        detailKey,
        (current) =>
          current && {
            ...current,
            status: "reviewed",
            review: savedReview,
            can_review: false,
          },
      );
      onCaseChange();
    },
    onError: (error) => {
      if (error instanceof ApiError && [403, 409].includes(error.status))
        void client.invalidateQueries({ queryKey: detailKey });
    },
  });
  const archive = useMutation({
    mutationKey: caseWriteKey,
    mutationFn: () => withSession((token) => archiveCase(token, caseId)),
    onSuccess: () => {
      client.setQueryData<CaseDetail>(
        detailKey,
        (current) =>
          current && {
            ...current,
            status: "archived",
            can_review: false,
            can_edit_visit_notes: false,
          },
      );
      onCaseChange();
      resultHeading.current?.focus();
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        void client.invalidateQueries({ queryKey: detailKey });
    },
  });
  const record = result.data;
  const canPredict =
    specialty === "skin" ||
    Boolean(record?.images.length || record?.predictions.length);
  const visit = visitDetails.safeParse(record?.metadata?.visit).data;
  const resultHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (record?.id) resultHeading.current?.focus();
  }, [record?.id]);
  const prediction =
    record?.predictions.find(
      (item) => item.id === record.review?.prediction_id,
    ) ?? record?.predictions.at(-1);
  const completedPrediction = record?.predictions
    .filter((item) => item.status === "completed")
    .at(-1);
  const image =
    record?.images.find((item) => item.id === prediction?.image_id) ??
    record?.images[0];
  return (
    <div className="demo-case-result">
      <Link to={specialtyPath(specialty)} className="demo-results-back">
        <span className="demo-reverse-arrow">
          <Arrow />
        </span>
        {t("demo.results.back")}
      </Link>
      {result.isPending && <p role="status">{t("demo.loading")}</p>}
      {result.error && (
        <div className="demo-error">
          <p role="alert">
            {t(
              result.error instanceof ApiError && result.error.status === 404
                ? "demo.results.caseUnavailable"
                : errorKey(result.error),
            )}
          </p>
          <button
            className="quiet-button"
            type="button"
            onClick={() => void result.refetch()}
          >
            {t("demo.retry")}
          </button>
        </div>
      )}
      {record && (
        <>
          <header className="demo-result-title">
            <h2 ref={resultHeading} tabIndex={-1}>
              {t(
                canPredict
                  ? "demo.results.title"
                  : "demo.specialties.recordTitle",
              )}
            </h2>
            <bdi>
              {record.patient.display_name ?? record.patient.display_label}
            </bdi>
          </header>
          {record.status === "archived" ? (
            <p className="demo-context" role="status">
              {t("demo.archive.saved")}
            </p>
          ) : canManageClinic ? (
            <button
              className="quiet-button demo-archive-button"
              type="button"
              disabled={archive.isPending || record.status === "processing"}
              onClick={() => {
                if (window.confirm(t("demo.archive.confirm"))) archive.mutate();
              }}
            >
              {t(
                archive.isPending
                  ? "demo.archive.pending"
                  : "demo.archive.action",
              )}
            </button>
          ) : null}
          {archive.error && <p role="alert">{t(errorKey(archive.error))}</p>}
          <Link
            className="demo-specialty-back"
            to={`/patients?patient=${encodeURIComponent(record.patient.id)}`}
          >
            {t("demo.directory.viewHistory")}
          </Link>
          {canPredict && <p className="record-notice">{t("ui.disclaimer")}</p>}
          {canPredict && prediction?.details?.high_risk_alert && (
            <p className="demo-risk" role="status">
              <strong>{t("demo.results.demoAlert")}</strong>{" "}
              {t("demo.results.urgent")}
            </p>
          )}
          <DemoVisitPanel
            visit={visit}
            canEdit={record.can_edit_visit_notes}
            saveNotes={(notes) =>
              withSession((token) => updateCaseVisitNotes(token, caseId, notes))
            }
            onSaved={(notes) => {
              client.setQueryData<CaseDetail>(
                detailKey,
                (current) =>
                  current && {
                    ...current,
                    metadata: {
                      ...current.metadata,
                      visit: { ...visit, ...notes },
                    },
                  },
              );
              void client.invalidateQueries({ queryKey: detailKey });
              onCaseChange();
            }}
            onRefresh={() =>
              void client.invalidateQueries({ queryKey: detailKey })
            }
          />
          {canPredict && (
            <div className="demo-result-grid">
              <section
                className="register-panel demo-panel"
                aria-labelledby="original-image"
              >
                <h2 id="original-image">{t("demo.results.image")}</h2>
                {image ? (
                  <CasePhoto
                    key={image.id}
                    caseId={record.id}
                    imageId={image.id}
                    withSession={withSession}
                  />
                ) : (
                  <p>{t("demo.results.imageUnavailable")}</p>
                )}
              </section>
              <section
                className="register-panel demo-panel"
                aria-labelledby="model-output"
              >
                <h2 id="model-output">{t("demo.results.output")}</h2>
                {record.status === "processing" &&
                  record.model_predictions_enabled && (
                    <p role="status">{t("demo.results.processing")}</p>
                  )}
                {((!prediction && record.status !== "processing") ||
                  (!record.model_predictions_enabled &&
                    prediction?.status !== "completed")) && (
                  <p>
                    {t(
                      record.model_predictions_enabled
                        ? "demo.results.empty"
                        : "demo.billing.modelsPaid",
                    )}
                  </p>
                )}
                {prediction?.status === "failed" && (
                  <p role="alert">{t("demo.results.failed")}</p>
                )}
                {prediction?.status === "completed" && (
                  <>
                    <div className="demo-context small-note">
                      <p>{t("demo.results.scoreContext")}</p>
                      <p>
                        {t(
                          specialty === "brain_mri"
                            ? "demo.mri.limitations"
                            : "demo.results.limitations",
                        )}
                      </p>
                    </div>
                    {prediction.needs_specialist !== null && (
                      <p className="demo-uncertainty">
                        {t("demo.results.uncertainty")}{" "}
                        <strong>
                          {t(
                            prediction.needs_specialist
                              ? "demo.results.needsSpecialist"
                              : "demo.results.flagClear",
                          )}
                        </strong>
                      </p>
                    )}
                    <ModelStages prediction={prediction} />
                  </>
                )}
              </section>
            </div>
          )}
          {(record.review ||
            record.can_review ||
            (record.status !== "archived" && completedPrediction) ||
            record.status === "draft") && (
            <section
              className="register-panel demo-panel demo-review"
              aria-labelledby="clinician-review"
              aria-live="polite"
            >
              <h2 id="clinician-review">{t("demo.results.review")}</h2>
              <p className="demo-context small-note">
                {t("demo.results.reviewContext")}
              </p>
              {record.review ? (
                <dl className="demo-review-details">
                  <div>
                    <dt>{t("demo.results.decision")}</dt>
                    <dd>
                      {t(`demo.results.decisions.${record.review.decision}`)}
                    </dd>
                  </div>
                  <div>
                    <dt>{t("demo.results.reviewedAt")}</dt>
                    <dd>
                      <CaseDate date={record.review.reviewed_at} long />
                    </dd>
                  </div>
                  {record.review.final_diagnosis && (
                    <div>
                      <dt>{t("demo.results.diagnosis")}</dt>
                      <dd>{record.review.final_diagnosis}</dd>
                    </div>
                  )}
                  {record.review.comments && (
                    <div>
                      <dt>{t("demo.results.comments")}</dt>
                      <dd>{record.review.comments}</dd>
                    </div>
                  )}
                </dl>
              ) : record.can_review ? (
                <ReviewForm
                  predictionId={completedPrediction?.id}
                  pending={review.isPending}
                  error={review.error}
                  onSubmit={(input) => review.mutate(input)}
                />
              ) : (
                <p>{t("demo.results.assignedDoctorOnly")}</p>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
