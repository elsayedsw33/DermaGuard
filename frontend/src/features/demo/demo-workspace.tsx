import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";

import {
  ApiError,
  createDemoPatient,
  getCaseHistory,
  getCaseOptions,
  signIn,
  signOut,
  submitCase,
} from "../../api/demo";
import type {
  DemoCaseInput,
  DemoPatientCreate,
  DemoSpecialty,
  LoginRequest,
  TokenResponse,
} from "../../api/demo";
import { DemoCaseForm } from "./demo-case-form";
import { DemoCaseHistory } from "./demo-case-history";
import type { HistoryStatus } from "./demo-case-history";
import { DemoCaseResult } from "./demo-case-result";
import { DemoPatients } from "./demo-patients";
import { errorKey } from "./demo-errors";
import { SpecialtyChooser } from "./demo-specialties";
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
    </section>
  );
}

function DemoSession({
  session,
  onSignOut,
  busy,
  children,
}: {
  session: TokenResponse;
  onSignOut: () => void;
  busy?: boolean;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const logout = useMutation({
    mutationFn: () => signOut(session),
    onSuccess: onSignOut,
  });
  return (
    <div className="demo-session">
      <span>{session.user.organization_name}</span>
      <div className="demo-session-actions">
        {children}
        <button
          type="button"
          className="quiet-button"
          disabled={logout.isPending || busy}
          onClick={() => logout.mutate()}
        >
          {t("demo.signOut")}
        </button>
      </div>
      {logout.error && <p role="alert">{t(errorKey(logout.error))}</p>}
    </div>
  );
}

function SignedInWorkspace({
  session,
  specialty,
  onExit,
}: {
  session: TokenResponse;
  specialty: DemoSpecialty;
  onExit: (expired: boolean) => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [searchParams] = useSearchParams();
  const selectedCase = searchParams.get("case");
  const [savedId, setSavedId] = useState<string>();
  const [intakeOpen, setIntakeOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [historyStatus, setHistoryStatus] = useState<HistoryStatus>("all");
  const historyKey = ["demo", session.user.id, specialty, "history"];
  const optionsKey = ["demo", session.user.id, specialty, "options"];
  const canPredict = specialty === "skin";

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
    mutationFn: (input: DemoCaseInput) =>
      withSession((token) => submitCase(token, specialty, input)),
    onSuccess: async (record) => {
      setSavedId(record.id);
      clearHistoryFilters();
      await client.invalidateQueries({ queryKey: historyKey });
    },
  });
  const addPatient = useMutation({
    mutationFn: (input: DemoPatientCreate) =>
      withSession((token) => createDemoPatient(token, specialty, input)),
    onSuccess: () => client.invalidateQueries({ queryKey: optionsKey }),
  });
  async function saveCase(input: DemoCaseInput) {
    try {
      await save.mutateAsync(input);
      return true;
    } catch {
      return false;
    }
  }

  async function savePatient(input: DemoPatientCreate) {
    try {
      await addPatient.mutateAsync(input);
      return true;
    } catch {
      return false;
    }
  }

  return (
    <>
      <DemoSession
        session={session}
        onSignOut={() => onExit(false)}
        busy={save.isPending || addPatient.isPending}
      >
        {!selectedCase && (
          <button
            type="button"
            className="primary-button"
            aria-expanded={intakeOpen}
            aria-controls="demo-intake"
            disabled={save.isPending}
            onClick={() => setIntakeOpen(!intakeOpen)}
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
          withSession={withSession}
          onReview={() =>
            void client.invalidateQueries({ queryKey: historyKey })
          }
        />
      ) : (
        <>
          {!canPredict && (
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
            {options.data &&
              (options.data.patients.length ? (
                <DemoCaseForm
                  options={options.data}
                  pending={save.isPending}
                  onSave={saveCase}
                />
              ) : (
                <p>{t("demo.noPatients")}</p>
              ))}
            {save.error && (
              <p className="demo-feedback" role="alert">
                {t(errorKey(save.error))}
              </p>
            )}
            {savedId && !save.isPending && !save.error && (
              <p className="demo-feedback" role="status">
                {t(canPredict ? "demo.saved" : "demo.specialties.savedRecord")}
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
              pending={addPatient.isPending}
              error={addPatient.error}
              onAdd={savePatient}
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
}: {
  header: ReactNode;
  specialty?: DemoSpecialty;
}) {
  const { t } = useTranslation();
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
  const workspaceTitle = specialty
    ? t("demo.specialties.workspace", {
        name: t(`demo.specialties.names.${specialty}`),
      })
    : t("demo.specialties.title");
  const pageTitle = session ? workspaceTitle : t("demo.signIn");
  const appName = t("ui.app");
  useEffect(() => {
    document.title = `${pageTitle} · ${appName}`;
  }, [pageTitle, appName]);

  function exitSession(sessionExpired: boolean) {
    client.clear();
    setSession(null);
    setExpired(sessionExpired);
  }

  return (
    <QueryClientProvider client={client}>
      <div className="workspace theme-dispatch">
        {header}
        <main id="content" className="register demo-workspace" tabIndex={-1}>
          {!session ? (
            <>
              <header className="demo-heading">
                <h1>{t("demo.workspace")}</h1>
                <p>{t("ui.preview")}</p>
              </header>
              <SignInForm expired={expired} onSignIn={setSession} />
            </>
          ) : specialty ? (
            <>
              <header className="demo-heading">
                <Link className="demo-specialty-back" to="/">
                  {t("demo.specialties.all")}
                </Link>
                <h1>{workspaceTitle}</h1>
                <p>{t("ui.preview")}</p>
              </header>
              <SignedInWorkspace
                key={specialty}
                session={session}
                specialty={specialty}
                onExit={exitSession}
              />
            </>
          ) : (
            <>
              <DemoSession
                session={session}
                onSignOut={() => exitSession(false)}
              />
              <SpecialtyChooser />
            </>
          )}
        </main>
      </div>
    </QueryClientProvider>
  );
}
