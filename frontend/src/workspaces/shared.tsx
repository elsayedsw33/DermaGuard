import { useTranslation } from "react-i18next";

export function Arrow() {
  return (
    <span aria-hidden="true" className="flow-arrow">
      →
    </span>
  );
}

export function CaseDate({
  date,
  long = false,
}: {
  date: string;
  long?: boolean;
}) {
  const { i18n } = useTranslation();
  const formatter = new Intl.DateTimeFormat(i18n.resolvedLanguage, {
    day: "numeric",
    month: long ? "long" : "short",
    ...(long && { year: "numeric" }),
    timeZone: "UTC",
  });
  return <time dateTime={date}>{formatter.format(new Date(date))}</time>;
}
