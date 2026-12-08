import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigationType } from "react-router-dom";

export function DemoRegisterPreview() {
  const { t } = useTranslation();
  const navigationType = useNavigationType();
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (navigationType === "PUSH")
      title.current?.focus({ preventScroll: true });
  }, [navigationType]);

  return (
    <>
      <header className="demo-heading">
        <h1 ref={title} tabIndex={-1} id="demo-register-title">
          {t("demo.register.title")}
        </h1>
      </header>
      <section
        className="register-panel demo-register-card"
        aria-labelledby="demo-register-title"
        aria-describedby="demo-register-notice"
      >
        <p id="demo-register-notice" className="demo-register-notice">
          {t("demo.register.preview")}
        </p>
        <fieldset className="demo-fields" disabled>
          <legend className="visually-hidden">
            {t("demo.register.title")}
          </legend>
          <label className="demo-field">
            <span>{t("demo.register.clinicName")}</span>
            <input
              type="text"
              value={t("demo.register.exampleClinic")}
              dir="auto"
              readOnly
            />
          </label>
          <label className="demo-field">
            <span>{t("demo.register.ownerName")}</span>
            <input
              type="text"
              value={t("demo.register.exampleOwner")}
              dir="auto"
              readOnly
            />
          </label>
          <label className="demo-field">
            <span>{t("demo.register.workEmail")}</span>
            <input type="email" defaultValue="owner@example.com" dir="ltr" />
          </label>
          <div className="demo-metadata-fields">
            <label className="demo-field">
              <span>{t("demo.password")}</span>
              <input
                type="password"
                placeholder="••••••••••"
                aria-describedby="demo-register-password-hint"
              />
              <span className="small-note" id="demo-register-password-hint">
                {t("demo.register.passwordHint")}
              </span>
            </label>
            <label className="demo-field">
              <span>{t("demo.register.confirmPassword")}</span>
              <input type="password" placeholder="••••••••••" />
            </label>
          </div>
          <label className="demo-register-terms">
            <input type="checkbox" />
            <span>{t("demo.register.terms")}</span>
          </label>
          <button type="button" className="primary-button demo-register-submit">
            {t("demo.register.createAccount")}
          </button>
        </fieldset>
        <p className="demo-auth-switch">
          {t("demo.register.haveAccount")}{" "}
          <Link to="/">{t("demo.signIn")}</Link>
        </p>
      </section>
    </>
  );
}
