import { LANGUAGES } from "./languages.js";

// Each file maps the English text to its translation.
const files = import.meta.glob("./locales/*.json", { import: "default" });

let words = $state.raw({});
export const chosen = $state({ language: "en-IN" });

// Text without a translation stays in English.
export const t = (text, values = {}) => (words[text] ?? text).replaceAll("'", "’").replace(/\{(\w+)\}/g, (blank, name) => values[name] ?? blank);

export const level = (difficulty) => ({ easy: t("Easy"), medium: t("Medium"), hard: t("Hard") })[difficulty];

// Chrome has no month names in Odia or Punjabi, so those dates are only numbers.
export const day = (date, options) =>
  ["or-IN", "pa-IN"].includes(chosen.language)
    ? new Date(date).toLocaleDateString("en-IN")
    : new Date(date).toLocaleDateString(chosen.language, { ...options, numberingSystem: "latn" });

export async function speak(language) {
  chosen.language = language;
  // Its letters load alongside the words, instead of after them.
  const [name, script] = LANGUAGES[language];
  document.fonts.load(`1em ${getComputedStyle(document.documentElement).getPropertyValue(`--anek-${script}`)}`, name).catch(() => {});
  const found = (await files[`./locales/${language}.json`]?.().catch(() => {})) ?? {};
  if (chosen.language !== language) return;
  words = found;
  document.documentElement.lang = language;
}

export async function restoreLanguage() {
  const codes = Object.keys(LANGUAGES);
  await speak(codes.find((code) => code === localStorage.language) ?? codes.find((code) => code.startsWith(navigator.language.slice(0, 2))) ?? chosen.language);
  document.documentElement.classList.remove("waiting");
}
