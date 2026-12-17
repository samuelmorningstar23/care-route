/// <reference types="vite/client" />
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import en from "./i18n/en.json";
import { ALL_LANGS, dirOf, type Lang } from "./lib";

type Table = Record<string, string>;
// One file per language. Only English is in the main bundle; every other file is its own
// small chunk, fetched when that language is chosen (or needed for a line on the board).
const loaders = import.meta.glob<{ default: Table }>(["./i18n/*.json", "!./i18n/en.json"]);
const codeOf = (path: string) => (path.match(/\/([a-z]+)\.json$/) || [])[1] || "";
const FILES = new Set(["en", ...Object.keys(loaders).map(codeOf)]);
/** Languages offered in the picker: those in the SPEC-INDIA table whose interface file is in the build. */
export const AVAILABLE = ALL_LANGS.filter((l) => FILES.has(l.code));
const cache: Record<string, Table> = { en: en as Table };
const inflight: Record<string, Promise<Table | null>> = {};

export function loadTable(code: string): Promise<Table | null> {
  if (cache[code]) return Promise.resolve(cache[code]);
  const l = loaders[`./i18n/${code}.json`];
  if (!l) return Promise.resolve(null);
  if (!inflight[code]) inflight[code] = l().then((m) => (cache[code] = m.default), () => null);
  return inflight[code];
}
export const tableNow = (code: string): Table | null => cache[code] || null;

/** Interface tables for a few languages at once (board lines). Missing files give null. */
export function useTables(codes: string[]): Record<string, Table | null> {
  const key = codes.join(",");
  const [, bump] = useState(0);
  useEffect(() => {
    let live = true;
    Promise.all(codes.map(loadTable)).then(() => { if (live) bump((n) => n + 1); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const out: Record<string, Table | null> = {};
  for (const c of codes) out[c] = tableNow(c);
  return out;
}

type Ctx = { lang: Lang; setLang: (l: Lang) => void; followLang: (l: Lang | null) => void; t: (k: string, vars?: Record<string, string | number>) => string };
const I18n = createContext<Ctx>(null as unknown as Ctx);

// Only a language someone picks from the strip is remembered. One the page turned to by itself is not.
const KEY = "careroute.language";
export function initialLang(): Lang {
  try {
    const s = localStorage.getItem(KEY);
    if (s && FILES.has(s)) return s;
  } catch {}
  return browserLangs()[0] || "en";
}
/** Languages set in this person's browser or phone that the page is written in, best first. */
function browserLangs(): Lang[] {
  const list = typeof navigator === "undefined" ? [] : navigator.languages?.length ? navigator.languages : [navigator.language || ""];
  return [...new Set(list.map((l) => l.toLowerCase().split("-")[0]))].filter((c) => FILES.has(c));
}

// Which languages are written in each script, most widely read first.
const SHARED: [RegExp, Lang[]][] = [
  [/[\u0900-\u097F]/, ["hi", "mr", "ne", "mai", "kok", "doi", "brx", "sd", "sa"]], [/[\u0980-\u09FF]/, ["bn", "as"]],
  [/[\u0600-\u06FF]/, ["ur", "ks"]], [/[\u0C00-\u0C7F]/, ["te"]], [/[\u0B80-\u0BFF]/, ["ta"]], [/[\u0C80-\u0CFF]/, ["kn"]],
  [/[\u0D00-\u0D7F]/, ["ml"]], [/[\u0A80-\u0AFF]/, ["gu"]], [/[\u0A00-\u0A7F]/, ["pa"]], [/[\u0B00-\u0B7F]/, ["or"]],
  [/[\uABC0-\uABFF]/, ["mni"]], [/[\u1C50-\u1C7F]/, ["sat"]],
];
// Letters and small words that give a language away where a script is shared. Ordinary pattern matching, no model.
const SIGNS: [Lang, RegExp][] = [
  ["as", /[\u09F0\u09F1]/], ["ks", /[\u0672\u06C4\u06C6\u0620]/], ["mr", /(आहे|नाही|पाहिजे|झाल|माझ|आणि|\u0933)/], ["ne", /(छैन|छन्|पर्छ|लाई|भयो|हुन्छ)/],
  ["mai", /(अछि|केँ|छथि|छै)/], ["kok", /(आसा|जाय|म्हज|खंय)/],
];
/** The language a question is most likely written in, or null to leave the page as it is. */
export function guessLang(text: string, current: Lang): Lang | null {
  const found = SHARED.find(([re]) => (text.match(new RegExp(re.source, "g")) || []).length >= 3);
  if (!found) return null; // English letters may be Hindi or Telugu typed in Roman, so do not switch
  const options = found[1].filter((c) => FILES.has(c));
  const sign = SIGNS.find(([c, re]) => options.includes(c) && re.test(text));
  const best = sign ? sign[0] : options.includes(current) ? current : browserLangs().find((c) => options.includes(c)) || options[0];
  return best && best !== current ? best : null;
}

export function I18nProvider({ children, initial }: { children: ReactNode; initial: Lang }) {
  const [lang, setLangState] = useState<Lang>(cache[initial] ? initial : "en");
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dirOf(lang);
  }, [lang]);
  const value = useMemo<Ctx>(() => ({
    lang,
    // Switch only once the file has arrived, so the page never flashes half translated.
    setLang: (l: Lang) => {
      try { localStorage.setItem(KEY, l); } catch {}
      loadTable(l).then((tb) => { if (tb) setLangState(l); });
    },
    // Follow the language of a question for now, or go back to the person's own with null.
    followLang: (l: Lang | null) => { const to = l || initialLang(); loadTable(to).then((tb) => { if (tb) setLangState(to); }); },
    t: (k, vars) => {
      let s = cache[lang]?.[k] ?? (en as Table)[k] ?? k;
      if (vars) for (const [name, v] of Object.entries(vars)) s = s.split("{" + name + "}").join(String(v));
      return s;
    },
  }), [lang]);
  return <I18n.Provider value={value}>{children}</I18n.Provider>;
}
export const useI18n = () => useContext(I18n);

export function useTitle(title: string) {
  useEffect(() => { document.title = title; }, [title]);
}
