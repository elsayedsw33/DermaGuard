import { useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import type {
  DemoCaseOptions,
  DemoCaseInput,
  DemoCaseSubmission,
  DemoMetadataField,
  DemoPatientCreate,
  DemoSpecialty,
  PatientSummary,
} from "../../api/demo";
import {
  DemoPatientForm,
  patientName,
  patientReference,
} from "./demo-patients";

type CaseForm = {
  patient: string;
  sample: string;
  metadata: Record<string, string>;
  photo?: FileList;
  visitDate: string;
  examiningDoctor: string;
  visitSummary: string;
  prescription: string;
};

const blankForm: CaseForm = {
  patient: "",
  sample: "",
  metadata: {},
  visitDate: "",
  examiningDoctor: "",
  visitSummary: "",
  prescription: "",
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
  specialty,
  initialPatient,
  pending,
  onSave,
  addingPatientPending,
  onAddPatient,
}: {
  options: DemoCaseOptions;
  specialty: DemoSpecialty;
  initialPatient?: string;
  pending: boolean;
  onSave: (submission: DemoCaseInput) => Promise<boolean>;
  addingPatientPending: boolean;
  onAddPatient: (patient: DemoPatientCreate) => Promise<PatientSummary>;
}) {
  const { t, i18n } = useTranslation();
  const form = useForm<CaseForm>({
    defaultValues: { ...blankForm, patient: initialPatient ?? "" },
  });
  const [addingPatient, setAddingPatient] = useState(false);
  const patientId = useWatch({ control: form.control, name: "patient" });
  const uploadSelected =
    useWatch({ control: form.control, name: "sample" }) === "upload";
  const photoEnabled =
    options.max_photo_bytes > 0 && options.photo_slots_remaining !== 0;
  const photoRequired = options.image_required;
  const isMri = specialty === "brain_mri";
  const sampleRegistration = form.register("sample", {
    required: photoRequired && t("demo.chooseSample"),
    shouldUnregister: true,
  });
  const attempt = useRef<{
    signature: string;
    photo?: File;
    id: string;
  } | null>(null);
  const fields = Object.entries(options.metadata_schema.properties);
  const nameCounts = new Map<string, number>();
  for (const patient of options.patients) {
    const key = patientName(patient).toLowerCase();
    nameCounts.set(key, (nameCounts.get(key) ?? 0) + 1);
  }

  function closePatientForm() {
    setAddingPatient(false);
    form.setFocus("patient");
  }

  async function addPatient(input: DemoPatientCreate) {
    const patient = await onAddPatient(input);
    form.setValue("patient", patient.id, {
      shouldValidate: true,
      shouldDirty: true,
    });
    closePatientForm();
    return patient;
  }

  async function submit(values: CaseForm) {
    const choice = photoEnabled ? values.sample : undefined;
    const sampleId = options.sample_ids.find((id) => id === choice);
    const photo = choice === "upload" ? values.photo?.[0] : undefined;
    if (photoRequired && !photo && !sampleId) return;
    const metadata: NonNullable<DemoCaseSubmission["metadata"]> = {};
    for (const [name, field] of fields) {
      const value = values.metadata[name];
      if (value)
        metadata[name] = field.type === "string" ? value : Number(value);
    }
    const visitDetails = {
      visit_date: values.visitDate || undefined,
      examining_doctor: values.examiningDoctor.trim() || undefined,
      summary: values.visitSummary.trim() || undefined,
      prescription: values.prescription.trim() || undefined,
    };
    const visit = Object.values(visitDetails).some(Boolean)
      ? visitDetails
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
      form.reset({ ...blankForm, patient: initialPatient ?? "" });
    }
  }

  const caseForm = (
    <form className="demo-form" onSubmit={form.handleSubmit(submit)} noValidate>
      <fieldset
        className="demo-fields"
        disabled={pending || addingPatientPending}
      >
        <legend className="visually-hidden">{t("demo.newCase")}</legend>
        <div className="demo-field">
          <div className="demo-patient-field-heading">
            <label htmlFor="demo-patient-name">{t("demo.patient")}</label>
            {!addingPatient && (
              <button
                className="quiet-button"
                type="button"
                onClick={() => setAddingPatient(true)}
              >
                {t("demo.specialties.addPatient")}
              </button>
            )}
          </div>
          <select
            id="demo-patient-name"
            value={patientId}
            {...form.register("patient", {
              required: t("demo.choosePatient"),
            })}
            aria-describedby="demo-patient-hint"
            aria-invalid={Boolean(form.formState.errors.patient)}
            required
          >
            <option value="">{t("demo.choosePatient")}</option>
            {options.patients.map((patient) => {
              const name = patientName(patient);
              const duplicate = (nameCounts.get(name.toLowerCase()) ?? 0) > 1;
              return (
                <option key={patient.id} value={patient.id}>
                  {duplicate
                    ? t("demo.directory.nameAndReference", {
                        name,
                        reference: patientReference(patient),
                      })
                    : name}
                </option>
              );
            })}
          </select>
          <p className="small-note" id="demo-patient-hint">
            {t(
              options.patients.length ? "demo.patientHint" : "demo.noPatients",
            )}
          </p>
          {form.formState.errors.patient && (
            <span role="alert">{form.formState.errors.patient.message}</span>
          )}
        </div>

        {options.photo_slots_remaining != null && (
          <p className="demo-context small-note">
            {options.photo_slots_remaining === 0
              ? t("demo.billing.noMorePhotos")
              : t("demo.billing.photosRemaining", {
                  count: options.photo_slots_remaining,
                  number: new Intl.NumberFormat(i18n.resolvedLanguage).format(
                    options.photo_slots_remaining,
                  ),
                })}
          </p>
        )}
        {photoEnabled && (
          <fieldset
            className="demo-samples"
            aria-invalid={Boolean(form.formState.errors.sample)}
          >
            <legend>{t(isMri ? "demo.mri.image" : "demo.chooseSample")}</legend>
            <div className="demo-sample-options">
              <label className="demo-sample">
                <input
                  type="radio"
                  value="upload"
                  {...sampleRegistration}
                  required={photoRequired}
                />
                <span>{t(isMri ? "demo.mri.upload" : "demo.uploadPhoto")}</span>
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
                    {...sampleRegistration}
                    required={photoRequired}
                  />
                  <span>{t("demo.sample", { number: id })}</span>
                </label>
              ))}
              {!photoRequired && (
                <label className="demo-sample">
                  <input
                    type="radio"
                    value="skip-photo"
                    {...sampleRegistration}
                  />
                  <span>
                    {t(isMri ? "demo.mri.skip" : "demo.billing.noPhoto")}
                  </span>
                </label>
              )}
            </div>
            {uploadSelected && (
              <div className="demo-feedback">
                <label className="demo-field">
                  <span>{t(isMri ? "demo.mri.file" : "demo.photoFile")}</span>
                  <input
                    type="file"
                    accept={options.image_mime_types.join(",")}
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
                  {t(isMri ? "demo.mri.hint" : "demo.photoHint")}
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
            <label className="demo-field demo-visit-note-field">
              <span>{t("demo.visit.summary")}</span>
              <textarea
                dir="auto"
                rows={3}
                maxLength={1000}
                {...form.register("visitSummary")}
              />
            </label>
            <label className="demo-field demo-visit-note-field">
              <span>{t("demo.visit.prescription")}</span>
              <textarea
                dir="auto"
                rows={3}
                maxLength={1500}
                {...form.register("prescription")}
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

        <button
          type="submit"
          className="primary-button demo-submit"
          disabled={addingPatient}
        >
          {t(pending ? "demo.saving" : "demo.save")}
        </button>
      </fieldset>
    </form>
  );

  return (
    <>
      {addingPatient && (
        <div className="demo-inline-patient">
          <DemoPatientForm
            pending={addingPatientPending}
            onAdd={addPatient}
            onCancel={closePatientForm}
          />
        </div>
      )}
      {caseForm}
    </>
  );
}
