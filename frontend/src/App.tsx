import { lazy, Suspense, useEffect } from "react";
import {
  Link,
  matchPath,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { useTranslation } from "react-i18next";

import { isDemoSpecialty } from "./features/demo/demo-specialties";

const DemoWorkspace = lazy(() => import("./features/demo/demo-workspace"));

function Header() {
  const { t, i18n } = useTranslation();
  const arabic = i18n.resolvedLanguage === "ar";

  return (
    <>
      <a className="skip-link" href="#content">
        {t("ui.skip")}
      </a>
      <header className="masthead">
        <Link className="wordmark" to="/">
          <span aria-hidden="true" />
          {t("ui.app")}
        </Link>
        <div className="masthead-actions">
          <Link className="quiet-button billing-nav-link" to="/pricing">
            {t("demo.billing.pricing")}
          </Link>
          <button
            className="quiet-button language-button"
            type="button"
            aria-label={t(arabic ? "ui.switchEnglish" : "ui.switchArabic")}
            onClick={() => void i18n.changeLanguage(arabic ? "en" : "ar")}
          >
            <span lang={arabic ? "en" : "ar"}>
              {arabic ? "English" : "العربية"}
            </span>
          </button>
        </div>
      </header>
    </>
  );
}

function MissingPage() {
  const { t } = useTranslation();
  useEffect(() => {
    document.title = `${t("ui.unknown")} · ${t("ui.app")}`;
  }, [t]);
  return (
    <div className="workspace theme-dispatch">
      <Header />
      <main id="content" className="missing-page" tabIndex={-1}>
        <h1>{t("ui.unknown")}</h1>
        <Link to="/">{t("demo.specialties.title")}</Link>
      </main>
    </div>
  );
}

function DemoEntry() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const page =
    pathname === "/clinic-admin"
      ? "admin"
      : pathname === "/patients"
        ? "patients"
        : pathname === "/pricing"
          ? "pricing"
          : pathname === "/app/billing"
            ? "billing"
            : pathname === "/register"
              ? "register"
              : undefined;
  const match = matchPath("/cases/:specialty?", pathname);
  const specialty = match ? (match.params.specialty ?? "skin") : undefined;
  if (
    (pathname !== "/" && !match && !page) ||
    (specialty && !isDemoSpecialty(specialty))
  ) {
    return <MissingPage />;
  }

  return (
    <Suspense fallback={<p role="status">{t("demo.loading")}</p>}>
      <DemoWorkspace
        header={<Header />}
        page={page}
        specialty={
          specialty && isDemoSpecialty(specialty) ? specialty : undefined
        }
      />
    </Suspense>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="designs/*" element={<Navigate replace to="/cases" />} />
      <Route path="*" element={<DemoEntry />} />
    </Routes>
  );
}
