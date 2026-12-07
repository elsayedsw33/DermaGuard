import { useRef } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import type {
  DemoCaseOptions,
  DemoCaseInput,
  DemoCaseSubmission,
  DemoMetadataField,
} from "../../api/demo";

type CaseForm = {
  patient: string;
  sample: string;
  metadata: Record<string, string>;
  photo?: FileList;
  visitDate: string;
  examiningDoctor: string;
};

const blankForm: CaseForm = {
  patient: "",
  sample: "",
  metadata: {},
  visitDate: "",
  examiningDoctor: "",
};

function fieldSchema(field: DemoMetadataField) {
  if (field.type === "string") return z.enum(field.enum ?? []);
  let value = field.type === "integer" ? z.number().int() : z.number();
  if (field.minimum != null) value = value.min(field.minimum);
  if (field.maximum != null) value = value.max(field.maximum);
  if (field.exclusiveMinimum != null) value = value.gt(field.exclusiveMinimum);
  return value;
}

export function DemoCaseForm({
  options,
  pending,
  onSave,
}: {
  options: DemoCaseOptions;
  pending: boolean;
  onSave: (submission: DemoCaseInput) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const form = useForm<CaseForm>({ defaultValues: blankForm });
  const uploadSelected =
    useWatch({ control: form.control, name: "sample" }) === "upload";
  const photoEnabled = options.max_photo_bytes > 0;
  const attempt = useRef<{
    signature: string;
    photo?: File;
    id: string;
  } | null>(null);
  const fields = Object.entries(options.metadata_schema.properties);

  async function submit(values: CaseForm) {
    const sampleId = options.sample_ids.find((id) => id === values.sample);
    const photo = values.sample === "upload" ? values.photo?.[0] : undefined;
    if (photoEnabled && !photo && !sampleId) return;
    const metadata: NonNullable<DemoCaseSubmission["metadata"]> = {};
    for (const [name, field] of fields) {
      const value = values.metadata[name];
      if (value)
        metadata[name] = field.type === "string" ? value : Number(value);
    }
    const doctor = values.examiningDoctor.trim();
    const visit =
      values.visitDate || doctor
        ? {
            visit_date: values.visitDate || undefined,
            examining_doctor: doctor || undefined,
          }
        : undefined;
    const input = {
      patient_id: values.patient,
      sample_id: sampleId,
      metadata,
      visit,
    };
    const signature = JSON.stringify(input);
    if (
      attempt.current?.signature !== signature ||
      attempt.current.photo !== photo
    ) {
      attempt.current = { signature, photo, id: crypto.randomUUID() };
    }
    const submission = {
      patient_id: values.patient,
      metadata,
      visit,
      submission_id: attempt.current.id,
    };
    const saved = photo
      ? await onSave({ ...submission, photo })
      : await onSave(
          sampleId ? { ...submission, sample_id: sampleId } : submission,
        );
    if (saved) {
      attempt.current = null;
      form.reset(blankForm);
    }
  }

  return (
    <form className="demo-form" onSubmit={form.handleSubmit(submit)} noValidate>
      <fieldset className="demo-fields" disabled={pending}>
        <legend className="visually-hidden">{t("demo.newCase")}</legend>
        <div className="demo-field">
          <label htmlFor="demo-patient-name">{t("demo.patient")}</label>
          <select
            id="demo-patient-name"
            {...form.register("patient", { required: t("demo.choosePatient") })}
            aria-describedby="demo-patient-hint"
            aria-invalid={Boolean(form.formState.errors.patient)}
            required
          >
            <option value="">{t("demo.choosePatient")}</option>
            {options.patients.map((patient) => {
              const name = patient.display_name ?? patient.display_label;
              const duplicate = options.patients.some(
                (other) =>
                  other.id !== patient.id &&
                  (other.display_name ?? other.display_label).toLowerCase() ===
                    name.toLowerCase(),
              );
              return (
                <option key={patient.id} value={patient.id}>
                  {duplicate
                    ? `${name} (${patient.display_label.slice(-6)})`
                    : name}
                </option>
              );
            })}
          </select>
          <p className="small-note" id="demo-patient-hint">
            {t("demo.patientHint")}
          </p>
          {form.formState.errors.patient && (
            <span role="alert">{form.formState.errors.patient.message}</span>
          )}
        </div>

        {photoEnabled && (
          <fieldset
            className="demo-samples"
            aria-invalid={Boolean(form.formState.errors.sample)}
          >
            <legend>{t("demo.chooseSample")}</legend>
            <div className="demo-sample-options">
              <label className="demo-sample">
                <input
                  type="radio"
                  value="upload"
                  {...form.register("sample", {
                    required: t("demo.chooseSample"),
                  })}
                  required
                />
                <span>{t("demo.uploadPhoto")}</span>
              </label>
              {options.sample_ids.map((id) => (
                <label key={id} className="demo-sample">
                  <img
                    src={`${import.meta.env.BASE_URL}samples/synthetic-lesion-example-${id}.png`}
                    alt=""
                    width="56"
                    height="56"
                  />
                  <input
                    type="radio"
                    value={id}
                    {...form.register("sample", {
                      required: t("demo.chooseSample"),
                    })}
                    required
                  />
                  <span>{t("demo.sample", { number: id })}</span>
                </label>
              ))}
            </div>
            {uploadSelected && (
              <div className="demo-feedback">
                <label className="demo-field">
                  <span>{t("demo.photoFile")}</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    aria-describedby="demo-photo-hint"
                    aria-invalid={Boolean(form.formState.errors.photo)}
                    {...form.register("photo", {
                      shouldUnregister: true,
                      validate: (files) => {
                        const file = files?.[0];
                        if (!file?.size) return t("demo.choosePhoto");
                        return (
                          file.size <= options.max_photo_bytes ||
                          t("demo.photoTooLarge")
                        );
                      },
                    })}
                  />
                </label>
                <p className="small-note" id="demo-photo-hint">
                  {t("demo.photoHint")}
                </p>
                {form.formState.errors.photo && (
                  <p role="alert">{form.formState.errors.photo.message}</p>
                )}
              </div>
            )}
            {form.formState.errors.sample && (
              <span role="alert">{form.formState.errors.sample.message}</span>
            )}
          </fieldset>
        )}

        <fieldset className="demo-metadata">
          <legend>{t("demo.visit.title")}</legend>
          <p className="demo-context small-note">{t("demo.visit.hint")}</p>
          <div className="demo-metadata-fields">
            <label className="demo-field">
              <span>{t("demo.visit.date")}</span>
              <input type="date" {...form.register("visitDate")} />
            </label>
            <label className="demo-field">
              <span>{t("demo.visit.doctor")}</span>
              <input
                type="text"
                maxLength={100}
                {...form.register("examiningDoctor")}
              />
            </label>
          </div>
        </fieldset>

        {fields.length > 0 && (
          <fieldset className="demo-metadata">
            <legend>{t("demo.metadata")}</legend>
            <p className="demo-context small-note">
              {t("demo.metadataContext")}
            </p>
            <div className="demo-metadata-fields">
              {fields.map(([name, field]) => {
                const schema = fieldSchema(field);
                const fieldId = `demo-metadata-${name}`;
                const error = form.formState.errors.metadata?.[name];
                const registration = form.register(`metadata.${name}`, {
                  validate: (input) =>
                    !input ||
                    schema.safeParse(
                      field.type === "string" ? input : Number(input),
                    ).success ||
                    t("demo.invalidField"),
                });
                return (
                  <div key={name} className="demo-field">
                    <label htmlFor={fieldId}>{t(`demo.fields.${name}`)}</label>
                    {field.type === "string" ? (
                      <select
                        id={fieldId}
                        {...registration}
                        aria-invalid={Boolean(error)}
                      >
                        <option value="">{t("demo.optional")}</option>
                        {field.enum?.map((value) => (
                          <option value={value} key={value}>
                            {t(`demo.values.${value}`)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        id={fieldId}
                        {...registration}
                        type="number"
                        step={field.type === "integer" ? 1 : "any"}
                        min={field.minimum ?? undefined}
                        max={field.maximum ?? undefined}
                        aria-invalid={Boolean(error)}
                        aria-describedby={
                          name === "lesion_size_mm"
                            ? "demo-lesion-size-hint"
                            : undefined
                        }
                      />
                    )}
                    {name === "lesion_size_mm" && (
                      <span className="small-note" id="demo-lesion-size-hint">
                        {t("demo.lesionSizeHint")}
                      </span>
                    )}
                    {error && <span role="alert">{error.message}</span>}
                  </div>
                );
              })}
            </div>
          </fieldset>
        )}

        <button type="submit" className="primary-button demo-submit">
          {t(pending ? "demo.saving" : "demo.save")}
        </button>
      </fieldset>
    </form>
  );
}
