import {
  QueryClient,
  QueryClientProvider,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { z } from "zod";

import {
  ApiError,
  createDemoPatient,
  getCaseHistory,
  getCaseOptions,
  getClinicPatients,
  getReviewAdminAccess,
  signIn,
  signOut,
  submitCase,
} from "../../api/demo";
import type {
  DemoCaseInput,
  DemoCaseOptions,
  DemoPatientCreate,
  DemoSpecialty,
  LoginRequest,
  PatientSummary,
  TokenResponse,
} from "../../api/demo";
import { DemoCaseForm } from "./demo-case-form";
import { PricingPage, SubscriptionPage } from "./demo-billing";
import { DemoCaseHistory } from "./demo-case-history";
import type { HistoryStatus } from "./demo-case-history";
import { DemoCaseResult } from "./demo-case-result";
import { DemoClinicAdmin } from "./demo-clinic-admin";
import { ClinicPatientDirectory } from "./demo-directory";
import { clinicPatientsKey, DemoPatients } from "./demo-patients";
import { errorKey } from "./demo-errors";
import { caseWriteKey } from "./demo-query-keys";
import { DemoRegisterPreview } from "./demo-register-preview";
import { DemoSidebar } from "./demo-sidebar";
import type { DemoSignOutAction } from "./demo-sidebar";
import {
  SignedInSpecialties,
  SpecialtyVisibilitySettings,
} from "./demo-specialty-visibility";
import "./demo-workspace.css";

const email = z.string().trim().email().max(254);
const password = z.string().min(1).max(1024);

function SignInForm({
  expired,
  onSignIn,
}: {
  expired: boolean;
  onSignIn: (session: TokenResponse) => void;
}) {
  const { t } = useTranslation();
  const form = useForm<LoginRequest>();
  const login = useMutation({
    mutationFn: signIn,
    onSuccess: onSignIn,
    gcTime: 0,
  });
  return (
    <section
      className="register-panel demo-login"
      aria-labelledby="demo-sign-in"
    >
      <h2 id="demo-sign-in">{t("demo.signIn")}</h2>
      {expired && <p role="status">{t("demo.expired")}</p>}
      <form
        className="demo-form"
        noValidate
        onSubmit={form.handleSubmit((values) => login.mutate(values))}
      >
        <label className="demo-field">
          <span>{t("demo.email")}</span>
          <input
            type="email"
            autoComplete="username"
            dir="ltr"
            aria-invalid={Boolean(form.formState.errors.email)}
            {...form.register("email", {
              validate: (value) =>
                email.safeParse(value).success || t("demo.invalidEmail"),
            })}
          />
          {form.formState.errors.email && (
            <span role="alert">{form.formState.errors.email.message}</span>
          )}
        </label>
        <label className="demo-field">
          <span>{t("demo.password")}</span>
          <input
            type="password"
            autoComplete="current-password"
            aria-invalid={Boolean(form.formState.errors.password)}
            {...form.register("password", {
              validate: (value) =>
                password.safeParse(value).success || t("demo.invalidPassword"),
            })}
          />
          {form.formState.errors.password && (
            <span role="alert">{form.formState.errors.password.message}</span>
          )}
        </label>
        {login.error && <p role="alert">{t(errorKey(login.error, true))}</p>}
        <button
          type="submit"
          className="primary-button demo-submit"
          disabled={login.isPending}
        >
          {t(login.isPending ? "demo.signingIn" : "demo.signIn")}
        </button>
      </form>
      <p className="demo-auth-switch">
        {t("demo.register.newClinic")}{" "}
        <Link to="/register">{t("demo.register.signUp")}</Link>
      </p>
    </section>
  );
}

function DemoSession({
  session,
  children,
}: {
  session: TokenResponse;
  children?: ReactNode;
}) {
  return (
    <div className="demo-session">
      <span>{session.user.organization_name}</span>
      {children && <div className="demo-session-actions">{children}</div>}
    </div>
  );
}

function SignedInWorkspace({
  session,
  specialty,
  canManageClinic,
  onExit,
}: {
  session: TokenResponse;
  specialty: DemoSpecialty;
  canManageClinic: boolean;
  onExit: (expired: boolean) => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [searchParams] = useSearchParams();
  const selectedCase = searchParams.get("case");
  const requestedPatient = searchParams.get("patient");
  const [savedId, setSavedId] = useState<string>();
  const [intakeState, setIntakeState] = useState<
    "unopened" | "open" | "closed"
  >(requestedPatient ? "open" : "unopened");
  const intakeOpen = intakeState === "open";
  const [search, setSearch] = useState("");
  const [historyStatus, setHistoryStatus] = useState<HistoryStatus>("all");
  const historyKey = ["demo", session.user.id, specialty, "history"];
  const optionsKey = ["demo", session.user.id, specialty, "options"];
  const sharedPatientsKey = clinicPatientsKey(session.user.id);

  function clearHistoryFilters() {
    setSearch("");
    setHistoryStatus("all");
  }

  async function withSession<T>(
    operation: (token: string) => Promise<T>,
  ): Promise<T> {
    try {
      return await operation(session.access_token);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExit(true);
      throw error;
    }
  }

  const options = useQuery({
    queryKey: optionsKey,
    enabled: !selectedCase,
    queryFn: ({ signal }) =>
      withSession((token) => getCaseOptions(token, specialty, signal)),
  });
  const canPredict = Boolean(options.data?.max_photo_bytes);
  const sharedPatients = useQuery({
    queryKey: sharedPatientsKey,
    enabled: !selectedCase,
    queryFn: ({ signal }) =>
      withSession((token) => getClinicPatients(token, signal)),
  });
  const history = useQuery({
    queryKey: historyKey,
    enabled: !selectedCase,
    queryFn: ({ signal }) =>
      withSession((token) => getCaseHistory(token, specialty, signal)),
    refetchOnWindowFocus: true,
    refetchInterval: (query) =>
      query.state.data?.some((record) => record.status === "processing")
        ? 5000
        : false,
  });
  const save = useMutation({
    mutationKey: caseWriteKey,
    mutationFn: (input: DemoCaseInput) =>
      withSession((token) => submitCase(token, specialty, input)),
    onSuccess: async (record) => {
      setSavedId(record.id);
      clearHistoryFilters();
      await Promise.all([
        client.invalidateQueries({ queryKey: historyKey }),
        client.invalidateQueries({ queryKey: optionsKey }),
        client.invalidateQueries({
          queryKey: [
            "demo",
            session.user.id,
            "patient-timeline",
            record.patient_id,
          ],
        }),
        client.invalidateQueries({
          queryKey: ["demo", session.user.id, "billing-status"],
        }),
      ]);
    },
    onError: (error) => {
      if (
        error instanceof ApiError &&
        error.problemType === "urn:dermaguard:photo-limit"
      )
        void client.invalidateQueries({ queryKey: optionsKey });
    },
  });
  const addPatient = useMutation({
    mutationKey: caseWriteKey,
    mutationFn: (input: DemoPatientCreate) =>
      withSession((token) => createDemoPatient(token, specialty, input)),
    onSuccess: (patient) => {
      client.setQueryData<DemoCaseOptions>(optionsKey, (current) => {
        if (!current || current.patients.some((item) => item.id === patient.id))
          return current;
        return { ...current, patients: [...current.patients, patient] };
      });
      client.setQueryData<PatientSummary[]>(sharedPatientsKey, (current) =>
        current && !current.some((item) => item.id === patient.id)
          ? [...current, patient]
          : current,
      );
      return Promise.all([
        client.invalidateQueries({ queryKey: optionsKey }),
        client.invalidateQueries({ queryKey: sharedPatientsKey }),
      ]);
    },
  });
  async function saveCase(input: DemoCaseInput) {
    try {
      await save.mutateAsync(input);
      return true;
    } catch {
      return false;
    }
  }

  return (
    <>
      <DemoSession session={session}>
        {!selectedCase && (
          <button
            type="button"
            className="primary-button"
            aria-expanded={intakeOpen}
            aria-controls="demo-intake"
            disabled={save.isPending}
            onClick={() => setIntakeState(intakeOpen ? "closed" : "open")}
          >
            {t(intakeOpen ? "demo.history.hideIntake" : "demo.newCase")}
          </button>
        )}
      </DemoSession>
      {selectedCase ? (
        <DemoCaseResult
          key={selectedCase}
          caseId={selectedCase}
          specialty={specialty}
          user={session.user}
          canManageClinic={canManageClinic}
          withSession={withSession}
          onCaseChange={() => {
            void client.invalidateQueries({ queryKey: historyKey });
            void client.invalidateQueries({
              queryKey: ["demo", session.user.id, "patient-timeline"],
            });
          }}
        />
      ) : (
        <>
          {options.data && !canPredict && (
            <p className="demo-context small-note">
              {t("demo.specialties.recordsOnly")}
            </p>
          )}
          <section
            id="demo-intake"
            className="register-panel demo-panel demo-intake"
            aria-labelledby="demo-new-case"
            hidden={!intakeOpen}
          >
            <h2 id="demo-new-case">{t("demo.newCase")}</h2>
            {options.isPending && <p role="status">{t("demo.loading")}</p>}
            {options.error && (
              <div className="demo-error">
                <p role="alert">{t(errorKey(options.error))}</p>
                <button
                  className="quiet-button"
                  type="button"
                  onClick={() => void options.refetch()}
                >
                  {t("demo.retry")}
                </button>
              </div>
            )}
            {intakeOpen && sharedPatients.isPending && !options.isPending && (
              <p role="status">{t("demo.loading")}</p>
            )}
            {intakeOpen && sharedPatients.error && (
              <div className="demo-error">
                <p role="alert">{t(errorKey(sharedPatients.error))}</p>
                <button
                  className="quiet-button"
                  type="button"
                  onClick={() => void sharedPatients.refetch()}
                >
                  {t("demo.retry")}
                </button>
              </div>
            )}
            {intakeState !== "unopened" &&
              options.data &&
              sharedPatients.data && (
                <DemoCaseForm
                  options={{ ...options.data, patients: sharedPatients.data }}
                  specialty={specialty}
                  initialPatient={
                    sharedPatients.data.some(
                      (patient) => patient.id === requestedPatient,
                    )
                      ? (requestedPatient ?? undefined)
                      : undefined
                  }
                  pending={save.isPending}
                  onSave={saveCase}
                  addingPatientPending={addPatient.isPending}
                  onAddPatient={addPatient.mutateAsync}
                />
              )}
            {save.error && (
              <p className="demo-feedback" role="alert">
                {t(errorKey(save.error))}
              </p>
            )}
            {savedId && !save.isPending && !save.error && (
              <p className="demo-feedback" role="status">
                {t(
                  save.data?.status === "processing"
                    ? "demo.saved"
                    : "demo.specialties.savedRecord",
                )}
              </p>
            )}
          </section>
          {history.data && (
            <DemoCaseHistory
              records={history.data}
              search={search}
              status={historyStatus}
              savedId={savedId}
              canPredict={canPredict}
              onSearch={setSearch}
              onStatus={setHistoryStatus}
              onClear={clearHistoryFilters}
            />
          )}
          {history.isPending && (
            <p className="demo-feedback" role="status">
              {t("demo.loading")}
            </p>
          )}
          {history.error && (
            <div className="register-panel demo-panel demo-error">
              <p role="alert">{t(errorKey(history.error))}</p>
              <button
                className="quiet-button"
                type="button"
                onClick={() => void history.refetch()}
              >
                {t("demo.retry")}
              </button>
            </div>
          )}
          {options.data && (
            <DemoPatients
              patients={options.data.patients}
              knownPatients={sharedPatients.data ?? options.data.patients}
              pending={addPatient.isPending}
              onAdd={addPatient.mutateAsync}
            />
          )}
        </>
      )}
    </>
  );
}

export default function DemoWorkspace({
  header,
  specialty,
  page,
}: {
  header: ReactNode;
  specialty?: DemoSpecialty;
  page?: "admin" | "pricing" | "billing" | "patients" | "register";
}) {
  const { t } = useTranslation();
  const { hash, key: locationKey } = useLocation();
  const pricingPage = page === "pricing";
  const registerPage = page === "register";
  const publicPage = pricingPage || registerPage;
  const billingPage = page === "billing";
  const adminPage = page === "admin";
  const patientsPage = page === "patients";
  const [session, setSession] = useState<TokenResponse | null>(null);
  const [expired, setExpired] = useState(false);
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: false, refetchOnWindowFocus: false },
        },
      }),
  );
  const logout = useMutation(
    { mutationFn: signOut, onSuccess: () => exitSession(false) },
    client,
  );
  const caseWrites = useIsMutating({ mutationKey: caseWriteKey }, client);
  const signOutAction: DemoSignOutAction = {
    run: () => {
      if (session) logout.mutate(session);
    },
    disabled: logout.isPending || caseWrites > 0,
    error: logout.error,
  };
  const adminAccess = useQuery(
    {
      queryKey: ["demo", session?.user.id, "review-admin-access"],
      enabled: session !== null && !publicPage,
      queryFn: async ({ signal }) => {
        if (!session) return { allowed: false };
        try {
          return await getReviewAdminAccess(session.access_token, signal);
        } catch (error) {
          if (error instanceof ApiError && error.status === 401)
            exitSession(true);
          throw error;
        }
      },
    },
    client,
  );
  const workspaceTitle = billingPage
    ? t("demo.billing.subscription")
    : adminPage
      ? t("demo.admin.title")
      : patientsPage
        ? t("demo.directory.title")
        : specialty
          ? t("demo.specialties.workspace", {
              name: t(`demo.specialties.names.${specialty}`),
            })
          : t("demo.specialties.title");
  const pageTitle = registerPage
    ? t("demo.register.title")
    : pricingPage
      ? t("demo.billing.pricing")
      : session
        ? workspaceTitle
        : t("demo.signIn");
  const appName = t("ui.app");
  useEffect(() => {
    document.title = `${pageTitle} · ${appName}`;
  }, [pageTitle, appName]);
  const canManageClinic = adminAccess.data?.allowed === true;
  useEffect(() => {
    if (!adminPage || !canManageClinic || !hash) return;
    const section = document.getElementById(hash.slice(1));
    if (!section?.closest(".demo-clinic-admin")) return;
    section.focus({ preventScroll: true });
    section.scrollIntoView({ block: "start" });
  }, [adminPage, canManageClinic, hash, locationKey]);

  function exitSession(sessionExpired: boolean) {
    logout.reset();
    client.clear();
    setSession(null);
    setExpired(sessionExpired);
  }

  return (
    <QueryClientProvider client={client}>
      <div className="workspace theme-dispatch">
        <div
          className="demo-shell"
          data-signed-in={session !== null && !publicPage}
        >
          {header}
          {session && !publicPage && (
            <DemoSidebar
              canManageClinic={canManageClinic}
              signOutAction={signOutAction}
            />
          )}
          <main id="content" className="register demo-workspace" tabIndex={-1}>
            {!publicPage && logout.error && (
              <p id="demo-signout-error" role="alert">
                {t(errorKey(logout.error))}
              </p>
            )}
            {registerPage ? (
              <DemoRegisterPreview />
            ) : pricingPage ? (
              <PricingPage />
            ) : !session ? (
              <>
                <header className="demo-heading">
                  <h1>{t("demo.workspace")}</h1>
                  <p>{t("ui.preview")}</p>
                </header>
                <SignInForm expired={expired} onSignIn={setSession} />
              </>
            ) : billingPage ? (
              <>
                <header className="demo-heading">
                  <h1>{workspaceTitle}</h1>
                </header>
                <div className="billing-session">
                  <DemoSession session={session} />
                </div>
                <SubscriptionPage
                  session={session}
                  onExpired={() => exitSession(true)}
                />
              </>
            ) : patientsPage ? (
              <>
                <header className="demo-heading">
                  <h1>{workspaceTitle}</h1>
                  <p>{t("ui.preview")}</p>
                </header>
                <DemoSession session={session} />
                <ClinicPatientDirectory
                  session={session}
                  onExpired={() => exitSession(true)}
                />
              </>
            ) : adminPage ? (
              <>
                <header className="demo-heading">
                  <h1>{workspaceTitle}</h1>
                </header>
                <DemoSession session={session} />
                {adminAccess.isPending && (
                  <p role="status">{t("demo.loading")}</p>
                )}
                {adminAccess.error && (
                  <div className="demo-error">
                    <p role="alert">{t(errorKey(adminAccess.error))}</p>
                    <button
                      className="quiet-button"
                      type="button"
                      onClick={() => void adminAccess.refetch()}
                    >
                      {t("demo.retry")}
                    </button>
                  </div>
                )}
                {adminAccess.data?.allowed === false && (
                  <p role="alert">{t("demo.admin.denied")}</p>
                )}
                {adminAccess.data?.allowed && (
                  <>
                    <SpecialtyVisibilitySettings
                      session={session}
                      onExpired={() => exitSession(true)}
                    />
                    <DemoClinicAdmin
                      session={session}
                      onExpired={() => exitSession(true)}
                    />
                  </>
                )}
              </>
            ) : specialty ? (
              <>
                <header className="demo-heading">
                  <h1>{workspaceTitle}</h1>
                  <p>{t("ui.preview")}</p>
                </header>
                <SignedInWorkspace
                  key={specialty}
                  session={session}
                  specialty={specialty}
                  canManageClinic={canManageClinic}
                  onExit={exitSession}
                />
              </>
            ) : (
              <>
                <DemoSession session={session} />
                <SignedInSpecialties
                  session={session}
                  onExpired={() => exitSession(true)}
                />
              </>
            )}
          </main>
        </div>
      </div>
    </QueryClientProvider>
  );
}
