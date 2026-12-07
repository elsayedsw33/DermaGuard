import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { DemoSpecialty } from "../../api/demo";

const icons = {
  skin: "M2.5 8c3-3 6 3 9.5 0s6.5-3 9.5 0M2.5 12.5c3-3 6 3 9.5 0s6.5-3 9.5 0M2.5 17c3-3 6 3 9.5 0s6.5-3 9.5 0",
  brain_mri:
    "M12 5c-2-4-7-2-7 2-3 1-3 5-1 7-1 4 4 6 6 4l2-2m0-11c2-4 7-2 7 2 3 1 3 5 1 7 1 4-4 6-6 4l-2-2m0-11v11m-7-2c1-2 3-3 5-2m9 2c-1-2-3-3-5-2M7 7l1 2m9-2-1 2",
  chest:
    "M12 3v8m0 0-4 4m4-4 4 4M9 7c-1-2-3-1-4 1l-2 7c-1 4 1 6 4 5l3-1V8m5-1c1-2 3-1 4 1l2 7c1 4-1 6-4 5l-3-1V8",
  dental:
    "M12 5C8 1 3 4 4 9c0 2 2 4 2 7 0 4 2 6 3 3l2-5c.4-1 1.6-1 2 0l2 5c1 3 3 1 3-3 0-3 2-5 2-7 1-5-4-8-8-4Z",
  cardiology:
    "M20 5c-2-2-6-2-8 1-3-3-6-3-8-1-3 3-1 7 1 9l7 7 7-7c2-2 4-6 1-9ZM5 12h4l2-3 2 5 2-2h4",
  orthopedics:
    "M8 18 18 8a2.5 2.5 0 1 0 2-4 2.5 2.5 0 1 0-4 2L6 16a2.5 2.5 0 1 0-2 4 2.5 2.5 0 1 0 4-2Z",
  ophthalmology:
    "M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  ent: "M6 9a6 6 0 1 1 11 3c-1 2-4 3-4 6a2.5 2.5 0 0 1-5 0m1-9a3 3 0 1 1 6 0c0 2-3 2-3 4",
  gastroenterology:
    "M11 3v5c0 1 1 2 2 2 2 0 2-3 5-2 4 1 4 6 1 9-3 3-7 3-10 1-2-2-3-2-5-2v-3c3 0 5 1 6 2 1 1 3 0 3-1V8a2 2 0 0 1-2-2",
  womens_health:
    "M12 21v-5m0 0c0-3-4-3-4-7m4 7c0-3 4-3 4-7M8 9C8 4 3 4 3 7s3 4 5 2m8 0c0-5 5-5 5-2s-3 4-5 2M8 9h8",
  urology:
    "M9 14c-3 4-7 0-7-4 0-4 3-6 5-5 3 0 4 3 2 5-1 1-2 2 0 4Zm6 0c3 4 7 0 7-4 0-4-3-6-5-5-3 0-4 3-2 5 1 1 2 2 0 4Zm-5-2c1 2 2 2 2 4v4m2-8c-1 2-2 2-2 4",
  pediatrics:
    "M12 5c-1-3 3-4 3-1m5 9a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM9 12h.01M15 12h.01M9 15c1 3 5 3 6 0",
  endocrinology:
    "M11 11C10 7 8 4 5 5c-3 1-3 5-1 8 2 4 6 5 7 1m2-3c1-4 3-7 6-6 3 1 3 5 1 8-2 4-6 5-7 1m-2-3h2v3h-2Z",
  oncology:
    "M12 13c-5-4-6-7-4-9s6-2 8 0c3 3-1 8-4 11l-5 5-2-2 5-5m4 0 5 5-2 2-5-5M8 7c2-2 6-2 8 0",
  emergency: "M9 3h6v6h6v6h-6v6H9v-6H3V9h6V3Z",
  primary_care:
    "M4 3v7a4 4 0 0 0 8 0V3m-8 0h2m4 0h2m-4 11v2a5 5 0 0 0 10 0v-2m2-2a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
} satisfies Record<DemoSpecialty, string>;

export function isDemoSpecialty(value: string): value is DemoSpecialty {
  return Object.hasOwn(icons, value);
}

export function specialtyPath(specialty: DemoSpecialty) {
  return specialty === "skin" ? "/cases" : `/cases/${specialty}`;
}

export function SpecialtyChooser() {
  const { t } = useTranslation();
  return (
    <section className="specialty-chooser" aria-labelledby="specialty-title">
      <h1 id="specialty-title">{t("demo.specialties.title")}</h1>
      <ul className="specialty-grid">
        {(Object.keys(icons) as DemoSpecialty[]).map((specialty) => (
          <li key={specialty}>
            <Link className="specialty-tile" to={specialtyPath(specialty)}>
              <svg
                aria-hidden="true"
                className="specialty-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.65"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d={icons[specialty]} />
              </svg>
              <span className="specialty-label">
                <strong>{t(`demo.specialties.names.${specialty}`)}</strong>
                <span>
                  {t(
                    specialty === "skin"
                      ? "demo.specialties.prediction"
                      : "demo.specialties.records",
                  )}
                </span>
              </span>
              <span className="specialty-arrow" aria-hidden="true">
                →
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
