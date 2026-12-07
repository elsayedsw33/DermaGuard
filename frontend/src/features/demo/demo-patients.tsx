import { useRef } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";

import type { DemoPatientCreate, PatientSummary } from "../../api/demo";
import { errorKey } from "./demo-errors";

export function DemoPatients({
  patients,
  pending,
  error,
  onAdd,
}: {
  patients: PatientSummary[];
  pending: boolean;
  error: Error | null;
  onAdd: (patient: DemoPatientCreate) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const form = useForm<{ name: string }>({ defaultValues: { name: "" } });
  const attempt = useRef<DemoPatientCreate | null>(null);

  async function add({ name }: { name: string }) {
    const display_name = name.trim();
    if (attempt.current?.display_name !== display_name) {
      attempt.current = { display_name, submission_id: crypto.randomUUID() };
    }
    if (await onAdd(attempt.current)) {
      attempt.current = null;
      form.reset();
    }
  }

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
        {error && <p role="alert">{t(errorKey(error))}</p>}
        <button
          type="submit"
          className="quiet-button demo-submit"
          disabled={pending}
        >
          {t(pending ? "demo.saving" : "demo.specialties.addPatient")}
        </button>
      </form>
    </section>
  );
}
