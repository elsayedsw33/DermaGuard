import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, getBillingPreview, getPricingCatalog } from "../../api/demo";
import type { PricingPlan, TokenResponse } from "../../api/demo";
import { errorKey } from "./demo-errors";
import "./demo-billing.css";

function usePricingCatalog() {
  return useQuery({
    queryKey: ["pricing-catalog"],
    queryFn: ({ signal }) => getPricingCatalog(signal),
    staleTime: 60_000,
  });
}

function BillingError({
  error,
  onRetry,
}: {
  error: Error;
  onRetry: () => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="demo-error billing-error">
      <p role="alert">{t(errorKey(error))}</p>
      <button className="quiet-button" type="button" onClick={onRetry}>
        {t("demo.retry")}
      </button>
    </div>
  );
}

function PlanDetails({ plan }: { plan: PricingPlan }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.resolvedLanguage);
  const currency = new Intl.NumberFormat(i18n.resolvedLanguage, {
    style: "currency",
    currency: "EGP",
    currencyDisplay: "code",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
  const price = plan.price_piastres / 100;
  const storage =
    plan.storage_gb == null
      ? t(
          plan.code === "max"
            ? "demo.billing.customStorage"
            : "demo.billing.privateStorage",
        )
      : t("demo.billing.storage", { number: number.format(plan.storage_gb) });
  return (
    <>
      <p className="billing-price">
        <strong dir="auto">{currency.format(price)}</strong>
      </p>
      <ul className="billing-plan-features" role="list">
        <li>
          {t("demo.billing.scans", {
            count: plan.scans,
            number: number.format(plan.scans),
          })}
        </li>
        <li>{storage}</li>
        {plan.users != null && (
          <li>
            {t("demo.billing.users", { number: number.format(plan.users) })}
          </li>
        )}
        <li>{t("demo.billing.modelFeature")}</li>
        <li>{t("demo.billing.records")}</li>
        <li>{t("demo.billing.doctorReviews")}</li>
        {plan.code === "max" && <li>{t("demo.billing.enterpriseFeature")}</li>}
      </ul>
    </>
  );
}

function PlanCard({ plan }: { plan: PricingPlan }) {
  const { t } = useTranslation();
  const name = t(`demo.billing.plans.${plan.code}`);
  return (
    <article
      className="billing-plan-card"
      aria-labelledby={`plan-${plan.code}`}
    >
      <h2 id={`plan-${plan.code}`}>{name}</h2>
      <PlanDetails plan={plan} />
      <Link
        className="primary-button billing-plan-action"
        aria-label={t("demo.billing.previewNamedPlan", { plan: name })}
        to={`/app/billing?plan=${plan.code}`}
      >
        {t("demo.billing.previewPlan")}
      </Link>
    </article>
  );
}

export function PricingPage() {
  const { t } = useTranslation();
  const catalog = usePricingCatalog();
  return (
    <section className="billing-pricing" aria-labelledby="pricing-title">
      <header className="billing-pricing-heading">
        <h1 id="pricing-title">{t("demo.billing.pricing")}</h1>
        <p>{t("demo.billing.intro")}</p>
      </header>
      {catalog.isPending && <p role="status">{t("demo.loading")}</p>}
      {catalog.error && (
        <BillingError
          error={catalog.error}
          onRetry={() => void catalog.refetch()}
        />
      )}
      {catalog.data && (
        <div className="billing-plan-grid">
          {catalog.data.plans.map((plan) => (
            <PlanCard key={plan.code} plan={plan} />
          ))}
        </div>
      )}
    </section>
  );
}

export function SubscriptionPage({
  session,
  onExpired,
}: {
  session: TokenResponse;
  onExpired: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [params] = useSearchParams();
  const catalog = usePricingCatalog();
  const selected = catalog.data?.plans.find(
    (plan) => plan.code === params.get("plan"),
  );
  const number = new Intl.NumberFormat(i18n.resolvedLanguage);
  const current = useQuery({
    queryKey: ["demo", session.user.id, "billing-status"],
    queryFn: async ({ signal }) => {
      try {
        return await getBillingPreview(session.access_token, signal);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) onExpired();
        throw error;
      }
    },
  });
  return (
    <div className="billing-subscription">
      <div className="billing-subscription-grid">
        <section
          className="billing-current billing-panel"
          aria-labelledby="billing-current-title"
        >
          <h2 id="billing-current-title">{t("demo.billing.currentAccess")}</h2>
          {current.isPending && <p role="status">{t("demo.loading")}</p>}
          {current.error && (
            <BillingError
              error={current.error}
              onRetry={() => void current.refetch()}
            />
          )}
          {current.data && (
            <ul className="billing-current-features">
              <li>
                <strong>
                  {t(
                    current.data.access_plan === "free"
                      ? "demo.billing.freeAccess"
                      : "demo.billing.paidDemoAccess",
                  )}
                </strong>
              </li>
              <li>
                {t(
                  current.data.model_predictions
                    ? "demo.billing.modelsEnabled"
                    : "demo.billing.modelsPaid",
                )}
              </li>
              {current.data.photo_limit != null && (
                <li>
                  {t("demo.billing.photoUsage", {
                    used: number.format(current.data.photos_used ?? 0),
                    limit: number.format(current.data.photo_limit),
                  })}
                </li>
              )}
            </ul>
          )}
          <p className="billing-current-note">
            {t("demo.billing.pendingSetup")}
          </p>
        </section>
        <section
          className="billing-panel billing-selection"
          aria-labelledby="billing-preview-title"
        >
          <h2 id="billing-preview-title">{t("demo.billing.planPreview")}</h2>
          {catalog.isPending && <p role="status">{t("demo.loading")}</p>}
          {catalog.error && (
            <BillingError
              error={catalog.error}
              onRetry={() => void catalog.refetch()}
            />
          )}
          {selected && (
            <>
              <div className="billing-selection-labels">
                <strong>{t(`demo.billing.plans.${selected.code}`)}</strong>
              </div>
              <PlanDetails plan={selected} />
            </>
          )}
          {catalog.data && !selected && <p>{t("demo.billing.pickPlan")}</p>}
          <Link className="quiet-button billing-compare-link" to="/pricing">
            {t("demo.billing.comparePlans")}
          </Link>
        </section>
      </div>
      <section
        className="billing-panel billing-invoices"
        aria-labelledby="billing-invoices-title"
      >
        <h2 id="billing-invoices-title">{t("demo.billing.invoices")}</h2>
        <p>{t("demo.billing.emptyInvoices")}</p>
      </section>
    </div>
  );
}
