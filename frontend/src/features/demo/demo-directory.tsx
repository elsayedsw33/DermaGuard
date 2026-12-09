import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import {
  addClinicPatient,
  ApiError,
  getClinicPatients,
  getPatientTimeline,
} from "../../api/demo";
import type {
  DemoPatientCreate,
  DemoSpecialty,
  PatientTimeline,
  TokenResponse,
} from "../../api/demo";
import { CaseDate } from "../../workspaces/shared";
import { errorKey } from "./demo-errors";
import {
  clinicPatientsKey,
  DemoPatientForm,
  patientName,
  patientReference,
} from "./demo-patients";
import {
  isDemoSpecialty,
  specialties,
  specialtyPath,
} from "./demo-specialties";
import { DemoVisitNotes } from "./demo-visit-notes";

function DirectoryError({ error, retry }: { error: Error; retry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="demo-error">
      <p role="alert">
        {t(
          error instanceof ApiError && error.status === 404
            ? "demo.directory.unavailable"
            : errorKey(error),
        )}
      </p>
      <button className="quiet-button" type="button" onClick={retry}>
        {t("demo.retry")}
      </button>
    </div>
  );
}

function Timeline({ timeline }: { timeline: PatientTimeline }) {
  const { t } = useTranslation();
  const [specialty, setSpecialty] = useState<DemoSpecialty | "">("");
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    title.current?.focus();
  }, [timeline.patient.id]);

  return (
    <section
      className="register-panel demo-panel demo-directory"
      aria-labelledby="patient-timeline"
    >
      <Link className="demo-specialty-back" to="/patients">
        {t("demo.directory.back")}
      </Link>
      <header className="demo-directory-header">
        <div>
          <h2 id="patient-timeline" tabIndex={-1} ref={title}>
            <bdi>{patientName(timeline.patient)}</bdi>
          </h2>
          <p className="small-note">
            {t("demo.directory.recordReference", {
              reference: patientReference(timeline.patient),
            })}
          </p>
        </div>
        <div className="demo-directory-visit-action">
          <label className="demo-field">
            <span>{t("demo.directory.visitSpecialty")}</span>
            <select
              value={specialty}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setSpecialty(isDemoSpecialty(value) ? value : "");
              }}
            >
              <option value="">{t("demo.directory.chooseSpecialty")}</option>
              {specialties.map((value) => (
                <option key={value} value={value}>
                  {t(`demo.specialties.names.${value}`)}
                </option>
              ))}
            </select>
          </label>
          {specialty && (
            <Link
              className="primary-button billing-nav-link"
              to={`${specialtyPath(specialty)}?patient=${encodeURIComponent(timeline.patient.id)}`}
            >
              {t("demo.newCase")}
            </Link>
          )}
        </div>
      </header>
      <h3>{t("demo.directory.history")}</h3>
      {timeline.visits.length ? (
        <ol className="demo-directory-rows">
          {timeline.visits.map((record) => {
            const moduleCode = record.module_code;
            const title = isDemoSpecialty(moduleCode)
              ? t(`demo.specialties.names.${moduleCode}`)
              : moduleCode;
            return (
              <li className="demo-directory-row" key={record.id}>
                <div>
                  <strong>{title}</strong>
                  <p className="small-note">
                    <CaseDate
                      date={record.visit?.visit_date ?? record.created_at}
                      long
                    />
                    {record.visit?.examining_doctor && (
                      <>
                        {" "}
                        · <bdi>{record.visit.examining_doctor}</bdi>
                      </>
                    )}
                  </p>
                  {record.visit &&
                    (record.visit.summary || record.visit.prescription) && (
                      <details className="demo-directory-visit-notes">
                        <summary>{t("demo.visit.notes")}</summary>
                        <dl className="demo-review-details">
                          <DemoVisitNotes visit={record.visit} />
                        </dl>
                      </details>
                    )}
                </div>
                <span className="small-note">
                  {t(`demo.status.${record.status}`)}
                </span>
                {isDemoSpecialty(moduleCode) && (
                  <Link
                    className="quiet-button billing-nav-link"
                    to={`${specialtyPath(moduleCode)}?case=${encodeURIComponent(record.id)}`}
                  >
                    {t("demo.directory.openCase")}
                  </Link>
                )}
              </li>
            );
          })}
        </ol>
      ) : (
        <p>{t("demo.directory.noVisits")}</p>
      )}
    </section>
  );
}

export function ClinicPatientDirectory({
  session,
  onExpired,
}: {
  session: TokenResponse;
  onExpired: () => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const selected = searchParams.get("patient");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const key = clinicPatientsKey(session.user.id);

  async function withSession<T>(operation: () => Promise<T>) {
    try {
      return await operation();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired();
      throw error;
    }
  }

  const patients = useQuery({
    queryKey: key,
    enabled: !selected,
    queryFn: ({ signal }) =>
      withSession(() => getClinicPatients(session.access_token, signal)),
  });
  const timeline = useQuery({
    queryKey: ["demo", session.user.id, "patient-timeline", selected],
    enabled: Boolean(selected),
    queryFn: ({ signal }) =>
      withSession(() =>
        getPatientTimeline(session.access_token, selected ?? "", signal),
      ),
    refetchOnWindowFocus: true,
    refetchInterval: (query) =>
      query.state.data?.visits.some((visit) => visit.status === "processing")
        ? 5000
        : false,
  });
  const add = useMutation({
    mutationFn: (patient: DemoPatientCreate) =>
      withSession(() => addClinicPatient(session.access_token, patient)),
    onSuccess: (patient) => {
      setAdding(false);
      setSearchParams({ patient: patient.id });
      void client.invalidateQueries({ queryKey: key });
    },
  });

  if (selected) {
    if (timeline.data)
      return <Timeline key={selected} timeline={timeline.data} />;
    if (timeline.error) {
      return (
        <>
          <Link className="demo-specialty-back" to="/patients">
            {t("demo.directory.back")}
          </Link>
          <DirectoryError
            error={timeline.error}
            retry={() => void timeline.refetch()}
          />
        </>
      );
    }
    return <p role="status">{t("demo.loading")}</p>;
  }

  const term = search.trim().toLowerCase();
  const visible = patients.data?.filter(
    (patient) =>
      patientName(patient).toLowerCase().includes(term) ||
      patientReference(patient).toLowerCase().includes(term),
  );
  return (
    <section
      className="register-panel demo-panel demo-directory"
      aria-labelledby="clinic-directory"
    >
      <header className="demo-directory-header">
        <h2 id="clinic-directory">{t("demo.directory.allPatients")}</h2>
        {!adding && (
          <button
            type="button"
            className="primary-button"
            onClick={() => setAdding(true)}
          >
            {t("demo.specialties.addPatient")}
          </button>
        )}
      </header>
      {adding && (
        <div className="demo-inline-patient">
          <DemoPatientForm
            knownPatients={patients.data ?? []}
            pending={add.isPending}
            onAdd={add.mutateAsync}
            onCancel={() => setAdding(false)}
          />
        </div>
      )}
      <label className="demo-field demo-directory-search">
        <span>{t("demo.directory.search")}</span>
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.currentTarget.value)}
        />
      </label>
      {patients.isPending && <p role="status">{t("demo.loading")}</p>}
      {patients.error && (
        <DirectoryError
          error={patients.error}
          retry={() => void patients.refetch()}
        />
      )}
      {visible?.length === 0 && (
        <p>{t(term ? "demo.directory.noMatches" : "demo.directory.empty")}</p>
      )}
      {visible && visible.length > 0 && (
        <ul className="demo-directory-rows">
          {visible.map((patient) => (
            <li key={patient.id}>
              <Link
                className="demo-directory-row demo-directory-patient"
                to={`/patients?patient=${encodeURIComponent(patient.id)}`}
              >
                <strong>
                  <bdi>{patientName(patient)}</bdi>
                </strong>
                <span className="small-note">
                  <bdi>{patientReference(patient)}</bdi>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
