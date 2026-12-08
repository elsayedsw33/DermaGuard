import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";

import type { DemoPatientCreate, PatientSummary } from "../../api/demo";
import { errorKey } from "./demo-errors";

export function clinicPatientsKey(userId: string) {
  return ["demo", userId, "clinic-patients"];
}

export function patientName(patient: PatientSummary) {
  return patient.display_name ?? patient.display_label;
}

export function patientReference(patient: PatientSummary) {
  return patient.display_label.length > 16
    ? patient.display_label.slice(-8)
    : patient.display_label;
}

export function DemoPatientForm({
  pending,
  onAdd,
  onCancel,
}: {
  pending: boolean;
  onAdd: (patient: DemoPatientCreate) => Promise<PatientSummary>;
  onCancel?: () => void;
}) {
  const { t } = useTranslation();
  const form = useForm<{ name: string }>({ defaultValues: { name: "" } });
  const { setFocus } = form;
  const focusName = Boolean(onCancel);
  const [error, setError] = useState<unknown>(null);
  const attempt = useRef<DemoPatientCreate | null>(null);

  useEffect(() => {
    if (focusName) setFocus("name");
  }, [focusName, setFocus]);

  async function add({ name }: { name: string }) {
    const display_name = name.trim();
    if (attempt.current?.display_name !== display_name) {
      attempt.current = { display_name, submission_id: crypto.randomUUID() };
    }
    setError(null);
    try {
      await onAdd(attempt.current);
      attempt.current = null;
      form.reset();
    } catch (error) {
      setError(error);
    }
  }

  return (
    <form className="demo-form" onSubmit={form.handleSubmit(add)} noValidate>
      <label className="demo-field">
        <span>{t("demo.specialties.fictionalName")}</span>
        <input
          disabled={pending}
          maxLength={100}
          autoComplete="off"
          aria-invalid={Boolean(form.formState.errors.name)}
          {...form.register("name", {
            validate: (value) =>
              Boolean(value.trim()) || t("demo.specialties.nameRequired"),
          })}
        />
      </label>
      {form.formState.errors.name && (
        <p role="alert">{form.formState.errors.name.message}</p>
      )}
      {error !== null && <p role="alert">{t(errorKey(error))}</p>}
      <div className="demo-session-actions">
        <button type="submit" className="primary-button" disabled={pending}>
          {t(
            pending
              ? "demo.specialties.savingPatient"
              : "demo.specialties.addPatient",
          )}
        </button>
        {onCancel && (
          <button
            type="button"
            className="quiet-button"
            disabled={pending}
            onClick={onCancel}
          >
            {t("demo.specialties.cancelAddPatient")}
          </button>
        )}
      </div>
    </form>
  );
}

export function DemoPatients({
  patients,
  pending,
  onAdd,
}: {
  patients: PatientSummary[];
  pending: boolean;
  onAdd: (patient: DemoPatientCreate) => Promise<PatientSummary>;
}) {
  const { t } = useTranslation();
  return (
    <section
      className="register-panel demo-panel demo-patient-directory"
      aria-labelledby="demo-patients"
    >
      <h2 id="demo-patients">{t("demo.specialties.patients")}</h2>
      {patients.length > 0 && (
        <ul className="demo-patient-list">
          {patients.map((patient) => (
            <li key={patient.id}>
              <bdi>{patient.display_name ?? patient.display_label}</bdi>
            </li>
          ))}
        </ul>
      )}
      <DemoPatientForm pending={pending} onAdd={onAdd} />
    </section>
  );
}
