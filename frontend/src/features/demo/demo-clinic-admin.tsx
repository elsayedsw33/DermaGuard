import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  ApiError,
  getClinicDoctors,
  setDoctorAssignment,
} from "../../api/demo";
import type { DemoSpecialty, TokenResponse } from "../../api/demo";
import { errorKey } from "./demo-errors";
import { isDemoSpecialty, specialties } from "./demo-specialties";

export function DemoClinicAdmin({
  session,
  onExpired,
}: {
  session: TokenResponse;
  onExpired: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [specialty, setSpecialty] = useState<DemoSpecialty>("skin");
  const queryKey = ["demo", session.user.id, "clinic-doctors"];

  async function withSession<T>(action: () => Promise<T>): Promise<T> {
    try {
      return await action();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired();
      throw error;
    }
  }

  const doctors = useQuery({
    queryKey,
    queryFn: ({ signal }) =>
      withSession(() => getClinicDoctors(session.access_token, signal)),
  });
  const save = useMutation({
    mutationFn: ({
      doctorId,
      specialty,
      assigned,
    }: {
      doctorId: string;
      specialty: DemoSpecialty;
      assigned: boolean;
    }) =>
      withSession(() =>
        setDoctorAssignment(
          session.access_token,
          doctorId,
          specialty,
          assigned,
        ),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey }),
  });

  return (
    <section
      className="register-panel demo-panel demo-clinic-admin"
      aria-labelledby="doctor-assignments"
    >
      <h2 id="doctor-assignments" tabIndex={-1}>
        {t("demo.admin.assignments")}
      </h2>
      <p className="demo-context small-note">{t("demo.admin.hint")}</p>
      <label className="demo-field demo-admin-specialty">
        <span>{t("demo.admin.specialty")}</span>
        <select
          value={specialty}
          disabled={save.isPending}
          onChange={(event) => {
            const value = event.currentTarget.value;
            if (isDemoSpecialty(value)) {
              setSpecialty(value);
              save.reset();
            }
          }}
        >
          {specialties.map((value) => (
            <option key={value} value={value}>
              {t(`demo.specialties.names.${value}`)}
            </option>
          ))}
        </select>
      </label>
      {doctors.isPending && <p role="status">{t("demo.loading")}</p>}
      {doctors.error && (
        <div className="demo-error">
          <p role="alert">
            {t(
              doctors.error instanceof ApiError && doctors.error.status === 403
                ? "demo.admin.denied"
                : errorKey(doctors.error),
            )}
          </p>
          <button
            type="button"
            className="quiet-button"
            onClick={() => void doctors.refetch()}
          >
            {t("demo.retry")}
          </button>
        </div>
      )}
      {doctors.data?.length === 0 && <p>{t("demo.admin.noDoctors")}</p>}
      {doctors.data && doctors.data.length > 0 && (
        <fieldset
          className="demo-fields demo-assignment-list"
          disabled={save.isPending}
        >
          <legend className="visually-hidden">{t("demo.admin.doctors")}</legend>
          {doctors.data.map((doctor) => (
            <label className="demo-assignment-row" key={doctor.id}>
              <input
                type="checkbox"
                checked={
                  save.isPending && save.variables.doctorId === doctor.id
                    ? save.variables.assigned
                    : doctor.specialties.includes(specialty)
                }
                onChange={(event) =>
                  save.mutate({
                    doctorId: doctor.id,
                    specialty,
                    assigned: event.currentTarget.checked,
                  })
                }
              />
              <bdi>{doctor.email}</bdi>
            </label>
          ))}
        </fieldset>
      )}
      {save.error && (
        <p role="alert">
          {t(
            save.error instanceof ApiError && save.error.status === 403
              ? "demo.admin.denied"
              : errorKey(save.error),
          )}
        </p>
      )}
      {save.isSuccess && !doctors.error && (
        <p role="status">{t("demo.admin.saved")}</p>
      )}
    </section>
  );
}
