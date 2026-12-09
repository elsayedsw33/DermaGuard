# Billing preview

The pricing page shows five scan bundles with EGP totals, scan counts, storage, user seats where specified, and clinic features. Choose a bundle to see its details in Subscription after signing in. Checkout, trial activation, and automatic price increases are deferred. [Pricing page](http://127.0.0.1:4173/pricing) · [Subscription](http://127.0.0.1:4173/app/billing)

`DEMO_ACCESS_PLAN=free` enables normal clinic records and a provisional allowance of saved photos. `DEMO_FREE_PHOTO_LIMIT` controls the total per clinic and defaults to `3`. Uploaded photos and saved sample photos count toward the allowance. Free clinics can keep saving visits without a photo. The model worker skips inference in Free mode. `DEMO_ACCESS_PLAN=paid_demo` in the local API and worker enables photo prediction for demonstrations. These settings configure synthetic demo access. Merchant checkout and recurring billing are pending.

Set the same access mode for the local API and worker when testing a plan. Use a fresh synthetic clinic database for an empty Free allowance.

## Egyptian payment gateways

**Paymob Accept** is the first integration candidate in the PRD. Its Egyptian product documents hosted checkout and subscription APIs. Confirm merchant account enablement for recurring billing, supported billing intervals, EGP settlement, fees, refunds, and sandbox credentials with Paymob before configuring checkout. [Paymob developer overview](https://developers.paymob.com/paymob-docs/getting-started/overview) · [Paymob subscription APIs](https://github.com/PaymobAccept/API-Postman-Collections) · [Paymob onboarding planner](https://wizard.paymob.com/src/react/media/)

**Kashier** supports tokenized recurring payments. Its developer documentation places scheduling and subscription lifecycle in the merchant's own billing system. [Kashier recurring payments](https://developers.kashier.io/docs/accept-payments/recurring)

**FawryPay** documents saved-card charges through tokenization. Ask Fawry to confirm the workflow and account requirements for unattended renewals. [FawryPay card tokenization](https://developer.fawrystaging.com/docs/card-tokens/card-tokenization-overview)
