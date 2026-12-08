import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  ApiError,
  getSpecialtyVisibility,
  saveSpecialtyVisibility,
} from "../../api/demo";
import type { DemoSpecialty, TokenResponse } from "../../api/demo";
import { errorKey } from "./demo-errors";
import { specialties, SpecialtyChooser } from "./demo-specialties";

type Props = {
  session: TokenResponse;
  onExpired: () => void;
};

function useSpecialtyVisibility({ session, onExpired }: Props) {
  const key = ["demo", session.user.id, "specialty-visibility"];
  async function withSession<T>(operation: () => Promise<T>) {
    try {
      return await operation();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired();
      throw error;
    }
  }
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      withSession(() => getSpecialtyVisibility(session.access_token, signal)),
    refetchOnWindowFocus: true,
  });
  return { key, query, withSession };
}

function LoadError({ error, retry }: { error: Error; retry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="demo-error">
      <p role="alert">{t(errorKey(error))}</p>
      <button className="quiet-button" type="button" onClick={retry}>
        {t("demo.retry")}
      </button>
    </div>
  );
}

export function SignedInSpecialties(props: Props) {
  const { t } = useTranslation();
  const { query } = useSpecialtyVisibility(props);
  if (query.data)
    return <SpecialtyChooser hidden={query.data.hidden_specialties} />;
  if (query.error)
    return <LoadError error={query.error} retry={() => void query.refetch()} />;
  return <p role="status">{t("demo.loading")}</p>;
}

export function SpecialtyVisibilitySettings(props: Props) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { key, query, withSession } = useSpecialtyVisibility(props);
  const [draft, setDraft] = useState<DemoSpecialty[] | null>(null);
  const hidden = draft ?? query.data?.hidden_specialties ?? [];
  const save = useMutation({
    mutationFn: (hiddenSpecialties: DemoSpecialty[]) =>
      withSession(() =>
        saveSpecialtyVisibility(props.session.access_token, {
          hidden_specialties: hiddenSpecialties,
        }),
      ),
    onSuccess: (saved) => {
      client.setQueryData(key, saved);
      setDraft(null);
    },
  });

  return (
    <section
      className="register-panel demo-panel demo-clinic-admin"
      aria-labelledby="specialty-visibility"
    >
      <h2 id="specialty-visibility" tabIndex={-1}>
        {t("demo.visibility.title")}
      </h2>
      <p className="demo-context small-note">{t("demo.visibility.hint")}</p>
      {query.isPending && <p role="status">{t("demo.loading")}</p>}
      {query.error && (
        <LoadError error={query.error} retry={() => void query.refetch()} />
      )}
      {query.data && (
        <form
          className="demo-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (draft) save.mutate(draft);
          }}
        >
          <fieldset
            className="demo-fields demo-visibility-grid"
            disabled={save.isPending}
          >
            <legend className="visually-hidden">
              {t("demo.visibility.title")}
            </legend>
            {specialties.map((specialty) => (
              <label className="demo-assignment-row" key={specialty}>
                <input
                  type="checkbox"
                  checked={!hidden.includes(specialty)}
                  onChange={(event) => {
                    save.reset();
                    setDraft(
                      event.currentTarget.checked
                        ? hidden.filter((item) => item !== specialty)
                        : [...hidden, specialty],
                    );
                  }}
                />
                {t(`demo.specialties.names.${specialty}`)}
              </label>
            ))}
          </fieldset>
          <button
            className="primary-button"
            type="submit"
            disabled={draft === null || save.isPending}
          >
            {t(
              save.isPending
                ? "demo.visibility.saving"
                : "demo.visibility.save",
            )}
          </button>
          {save.error && <p role="alert">{t(errorKey(save.error))}</p>}
          {save.isSuccess && <p role="status">{t("demo.visibility.saved")}</p>}
        </form>
      )}
    </section>
  );
}
