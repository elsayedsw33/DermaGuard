import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import ar from "./locales/ar.json";
import en from "./locales/en.json";

const languageKey = "dermaguard-language";

function readLanguage() {
  try {
    return window.localStorage.getItem(languageKey) === "ar" ? "ar" : "en";
  } catch {
    return "en";
  }
}

const initialLanguage = readLanguage();

void i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    ar: { translation: ar },
  },
  lng: initialLanguage,
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

function applyLanguage(language: string) {
  const normalizedLanguage = language.startsWith("ar") ? "ar" : "en";
  document.documentElement.lang = normalizedLanguage;
  document.documentElement.dir = normalizedLanguage === "ar" ? "rtl" : "ltr";
  try {
    window.localStorage.setItem(languageKey, normalizedLanguage);
  } catch {
    // Changing the document language does not require browser storage.
  }
}

applyLanguage(initialLanguage);
i18n.on("languageChanged", applyLanguage);

export default i18n;
