import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, getBillingPreview, getPricingCatalog } from "../../api/demo";
import type { PricingPlan, TokenResponse } from "../../api/demo";
import { errorKey } from "./demo-errors";
import "./demo-billing.css";

const periods = ["monthly", "yearly"] as const;
type Period = (typeof periods)[number];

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

function PlanPrice({ plan, period }: { plan: PricingPlan; period: Period }) {
  const { t, i18n } = useTranslation();
  const price =
    period === "yearly" ? plan.yearly_piastres : plan.monthly_piastres;
  const currency = new Intl.NumberFormat(i18n.resolvedLanguage, {
    style: "currency",
    currency: "EGP",
    currencyDisplay: "code",
    maximumFractionDigits: 0,
  });
  return (
    <p className="billing-price">
      <strong dir="auto">
        {price == null
          ? t("demo.billing.customPrice")
          : currency.format(price / 100)}
      </strong>
      {price != null && price > 0 && (
        <span>{t(`demo.billing.perPeriod.${period}`)}</span>
      )}
    </p>
  );
}

function PlanCard({
  plan,
  period,
  freePhotoLimit,
}: {
  plan: PricingPlan;
  period: Period;
  freePhotoLimit: number;
}) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.resolvedLanguage);
  const name = t(`demo.billing.plans.${plan.code}`);
  const features = plan.model_predictions
    ? [
        t("demo.billing.modelFeature"),
        ...(plan.users == null
          ? []
          : [
              t("demo.billing.users", {
                count: plan.users,
                number: number.format(plan.users),
              }),
            ]),
        ...(plan.analyses_per_month == null
          ? []
          : [
              t("demo.billing.analyses", {
                number: number.format(plan.analyses_per_month),
              }),
            ]),
        ...(plan.storage_gb == null
          ? []
          : [
              t("demo.billing.storage", {
                number: number.format(plan.storage_gb),
              }),
            ]),
        ...(plan.code === "enterprise"
          ? [t("demo.billing.enterpriseFeature")]
          : []),
      ]
    : [
        t("demo.billing.savedPhotos", {
          count: freePhotoLimit,
          number: number.format(freePhotoLimit),
        }),
        t("demo.billing.records"),
        t("demo.billing.doctorReviews"),
        t("demo.billing.storageOnly"),
      ];
  return (
    <article
      className="billing-plan-card"
      aria-labelledby={`plan-${plan.code}`}
    >
      <h2 id={`plan-${plan.code}`}>{name}</h2>
      <PlanPrice plan={plan} period={period} />
      <ul className="billing-plan-features">
        {features.map((feature) => (
          <li key={feature}>
            <span className="billing-tick" aria-hidden="true" />
            <span>{feature}</span>
          </li>
        ))}
      </ul>
      <Link
        className="primary-button billing-plan-action"
        aria-label={t("demo.billing.previewNamedPlan", { plan: name })}
        to={`/app/billing?plan=${plan.code}&period=${period}`}
      >
        {t("demo.billing.previewPlan")}
      </Link>
    </article>
  );
}

export function PricingPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const period = params.get("period") === "yearly" ? "yearly" : "monthly";
  const catalog = usePricingCatalog();
  return (
    <section className="billing-pricing" aria-labelledby="pricing-title">
      <header className="billing-pricing-heading">
        <div>
          <h1 id="pricing-title">{t("demo.billing.pricing")}</h1>
          <p>{t("demo.billing.intro")}</p>
        </div>
        <div
          className="billing-period"
          role="group"
          aria-label={t("demo.billing.period")}
        >
          {periods.map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={value === period}
              onClick={() => setParams({ period: value }, { replace: true })}
            >
              {t(`demo.billing.periods.${value}`)}
            </button>
          ))}
        </div>
      </header>
      {catalog.isPending && <p role="status">{t("demo.loading")}</p>}
      {catalog.error && (
        <BillingError
          error={catalog.error}
          onRetry={() => void catalog.refetch()}
        />
      )}
      {catalog.data && (
        <>
          <div className="billing-plan-grid">
            {catalog.data.plans.map((plan) => (
              <PlanCard
                key={plan.code}
                plan={plan}
                period={period}
                freePhotoLimit={catalog.data.free_photo_limit}
              />
            ))}
          </div>
          <p className="billing-terms">
            {t("demo.billing.terms")} {t("demo.billing.provisionalLimit")}
          </p>
        </>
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
  const period = params.get("period") === "yearly" ? "yearly" : "monthly";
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
                {selected.code !== "free" && selected.code !== "enterprise" && (
                  <span>{t(`demo.billing.periods.${period}`)}</span>
                )}
              </div>
              <PlanPrice plan={selected} period={period} />
              <p>
                {t(
                  selected.code === "free"
                    ? "demo.billing.provisionalLimit"
                    : "demo.billing.terms",
                )}
              </p>
            </>
          )}
          {catalog.data && !selected && <p>{t("demo.billing.pickPlan")}</p>}
          <Link
            className="quiet-button billing-compare-link"
            to={`/pricing?period=${period}`}
          >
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
