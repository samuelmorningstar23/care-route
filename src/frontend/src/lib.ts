export type Lang = string;
export interface LangInfo { code: string; name: string; dir: "ltr" | "rtl" }
// The 22 official languages and English, each named in its own script (SPEC-INDIA.md).
export const ALL_LANGS: LangInfo[] = [
  ["as", "অসমীয়া"], ["bn", "বাংলা"], ["brx", "बड़ो"], ["doi", "डोगरी"], ["en", "English"], ["gu", "ગુજરાતી"],
  ["hi", "हिन्दी"], ["kn", "ಕನ್ನಡ"], ["ks", "کٲشُر", "rtl"], ["kok", "कोंकणी"], ["mai", "मैथिली"], ["ml", "മലയാളം"],
  ["mni", "ꯃꯩꯇꯩꯂꯣꯟ"], ["mr", "मराठी"], ["ne", "नेपाली"], ["or", "ଓଡ଼ିଆ"], ["pa", "ਪੰਜਾਬੀ"], ["sa", "संस्कृतम्"],
  ["sat", "ᱥᱟᱱᱛᱟᱲᱤ"], ["sd", "सिन्धी"], ["ta", "தமிழ்"], ["te", "తెలుగు"], ["ur", "اردو", "rtl"],
].map(([code, name, dir]) => ({ code, name, dir: (dir || "ltr") as "ltr" | "rtl" }));
export const LANGS: Lang[] = ALL_LANGS.map((l) => l.code);
export function langInfo(code: string | undefined | null): LangInfo {
  return ALL_LANGS.find((l) => l.code === code) || { code: code || "en", name: code || "English", dir: "ltr" };
}
export const dirOf = (code: string | undefined | null) => langInfo(code).dir;
export const STOPS = ["pay", "go", "carry", "call"] as const;
export type Stop = (typeof STOPS)[number];
export const TYPES = ["scheme", "coverage", "cash_support", "service", "facility", "documents", "helpline"];
export type L3 = Record<string, string | undefined>;
export type L3List = Record<string, string[] | undefined>;

export interface RecordT {
  id: string;
  stop: Stop;
  record_type: string;
  scheme_name?: string;
  state: string;
  districts?: string[];
  needs?: string[];
  service_tags?: string[];
  title: L3;
  summary?: L3;
  gives?: L3;
  who?: L3;
  steps?: L3List;
  carry?: L3List;
  caveat?: L3;
  contact?: { phone?: string | null; url?: string | null };
  source?: { name?: string; url?: string; published?: string | null; language?: string };
  checked_on?: string;
  related_ids?: string[];
  translation_status?: Record<string, string>;
}
export interface RouteItem { id: string; score: number | null; via: "match" | "linked"; linked_from: string | null; record: RecordT }
/** Words copied from an official page or document, shown exactly as they are there. */
export interface Passage { id: string; text: string; title: string; publisher: string; url: string; kind: string; score: number; opened_on: string | null }
export interface SearchResp {
  query_id: string;
  mode: "live" | "recorded";
  recorded_at: string | null;
  match: "found" | "none";
  need: { id: string; label: L3 } | null;
  route: { stop: Stop; records: RouteItem[] }[];
  results: { rank: number; id: string; score: number; record: RecordT }[];
  nearest: { rank?: number; id: string; score: number; record: RecordT }[];
  passages?: Passage[];
  cutoff: number | null;
  removed_personal_details: boolean;
  timing_ms?: { model: number; rank: number };
}
export interface Place { id: string; name: L3; language?: string; districts: { id: string; name: L3 }[] }
export interface Meta {
  states: Place[];
  needs: { id: string; label: L3 }[];
  examples: { text: string; lang: Lang; state?: string }[];
  languages: LangInfo[];
  dataset: { records: number; sources: number; checked_on: string | null; by_state: Record<string, number> | null };
}
export interface ApiError { code: string; message: string; status: number }
export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError };

async function call<T>(path: string, init?: RequestInit): Promise<ApiResult<T>> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers || {}) } });
  } catch {
    return { ok: false, error: { code: "network", message: "", status: 0 } };
  }
  if (res.status === 204) return { ok: true, data: undefined as T };
  let body: any = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) {
    const e = body && body.error ? body.error : {};
    const code = typeof e === "string" ? "error" : e.code || (res.status >= 500 ? "model_unavailable" : "error");
    const message = typeof e === "string" ? e : e.message || "";
    return { ok: false, error: { code, message, status: res.status } };
  }
  return { ok: true, data: body as T };
}

export const api = {
  meta: () => call<any>("/api/meta"),
  health: () => call<any>("/api/health"),
  search: (body: object) => call<SearchResp>("/api/search", { method: "POST", body: JSON.stringify(body) }),
  records: (params: Record<string, string>) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    return call<any>("/api/records" + (q ? "?" + q : ""));
  },
  record: (id: string) => call<any>("/api/records/" + encodeURIComponent(id)),
  feedback: (body: object) => call<void>("/api/feedback", { method: "POST", body: JSON.stringify(body) }),
  evaluation: () => call<any>("/api/evaluation"),
};

export const OFFLINE_CODES = new Set(["network", "model_not_configured", "model_unavailable", "vectors_missing"]);

// Pick text for the chosen language. If it is missing: Hindi when the chosen language is not
// English and Hindi exists, otherwise English (SPEC-INDIA.md). `fallback` says the rule was used.
const has = (x: any) => typeof x === "string" ? !!x.trim() : Array.isArray(x) && x.length > 0;
function order(v: any, lang: Lang): string[] {
  const o = [lang];
  if (lang !== "en") o.push("hi");
  o.push("en");
  for (const k of Object.keys(v || {})) if (!o.includes(k)) o.push(k);
  return o;
}
export function pick(v: L3 | undefined, lang: Lang): { text: string; lang: Lang; fallback: boolean } {
  if (!v || typeof v !== "object") return { text: typeof v === "string" ? v : "", lang: "en", fallback: false };
  for (const c of order(v, lang)) if (has((v as any)[c])) return { text: String((v as any)[c]), lang: c, fallback: c !== lang };
  return { text: "", lang: "en", fallback: false };
}
export function pickList(v: L3List | undefined, lang: Lang): { items: string[]; lang: Lang; fallback: boolean } {
  if (!v || typeof v !== "object") return { items: [], lang: "en", fallback: false };
  for (const c of order(v, lang)) if (has((v as any)[c])) return { items: (v as any)[c], lang: c, fallback: c !== lang };
  return { items: [], lang: "en", fallback: false };
}

function asL3(x: any): L3 {
  if (!x) return { en: "" };
  if (typeof x === "string") return { en: x };
  return x;
}

// The meta endpoint shape is loose in the spec, so accept a few forms.
export function normaliseMeta(raw: any): Meta {
  const statesRaw = Array.isArray(raw?.states) ? raw.states : raw?.states && typeof raw.states === "object" ? Object.entries(raw.states).map(([id, v]: any) => ({ id, ...(v || {}) })) : [];
  const states: Place[] = statesRaw.map((s: any) => ({
    id: s.id || s.code || s.state || "",
    name: asL3(s.name || s.label || s.id || s.code),
    language: s.language || s.lang || undefined,
    districts: (s.districts || []).map((d: any) => (typeof d === "string" ? { id: d, name: { en: d } } : { id: d.id || d.name?.en || d.name, name: asL3(d.name || d.label || d.id) })),
  }));
  const needs = (raw?.needs || []).map((n: any) => (typeof n === "string" ? { id: n, label: { en: n } } : { id: n.id, label: asL3(n.label || n.name || n.id) }));
  const exRaw = raw?.examples || [];
  const examples: Meta["examples"] = [];
  for (const e of exRaw) {
    if (typeof e === "string") examples.push({ text: e, lang: detectLang(e) });
    else if (e && typeof e.text === "string") examples.push({ text: e.text, lang: (e.lang || detectLang(e.text)) as Lang, state: e.state });
    else if (e && typeof e.query === "string") examples.push({ text: e.query, lang: (e.lang || detectLang(e.query)) as Lang, state: e.state });
    else if (e && (e.en || e.te || e.hi)) for (const l of LANGS) if (e[l]) examples.push({ text: e[l], lang: l });
  }
  const ds = raw?.dataset || {};
  const languages: LangInfo[] = Array.isArray(raw?.languages) ? raw.languages.filter((l: any) => l && l.code).map((l: any) => ({ code: l.code, name: l.name || langInfo(l.code).name, dir: l.dir === "rtl" ? "rtl" : "ltr" })) : ALL_LANGS;
  const bs = ds.by_state && typeof ds.by_state === "object" ? ds.by_state : null;
  return { states, needs, examples, languages, dataset: { records: Number(ds.records) || 0, sources: Number(ds.sources) || 0, checked_on: ds.checked_on || null, by_state: bs } };
}

// Script of a piece of text, for its lang and dir attributes. Scripts shared by several
// languages map to the most widely read one (Bengali script -> bn, Devanagari -> hi, Arabic -> ur).
const SCRIPTS: [RegExp, Lang][] = [
  [/[\u0C00-\u0C7F]/, "te"], [/[\u0900-\u097F]/, "hi"], [/[\u0980-\u09FF]/, "bn"], [/[\u0A00-\u0A7F]/, "pa"],
  [/[\u0A80-\u0AFF]/, "gu"], [/[\u0B00-\u0B7F]/, "or"], [/[\u0B80-\u0BFF]/, "ta"], [/[\u0C80-\u0CFF]/, "kn"],
  [/[\u0D00-\u0D7F]/, "ml"], [/[\u0600-\u06FF]/, "ur"], [/[\uABC0-\uABFF]/, "mni"], [/[\u1C50-\u1C7F]/, "sat"],
];
export function detectLang(s: string): Lang {
  for (const [re, code] of SCRIPTS) if (re.test(s)) return code;
  return "en";
}
export function fmtDate(iso: string | null | undefined, lang: Lang, withTime = false): string {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
  if (isNaN(d.getTime())) return iso;
  const opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };
  if (withTime) Object.assign(opts, { hour: "numeric", minute: "2-digit" });
  // Digits stay Latin so dates read the same everywhere; month names follow the page language.
  for (const loc of [lang + "-IN-u-nu-latn", "en-IN"]) {
    try { return d.toLocaleString(loc, opts); } catch {}
  }
  return iso;
}
export function fmtScore(s: number | null | undefined) {
  return typeof s === "number" ? s.toFixed(2) : "";
}
export function unwrapRecords(raw: any): RecordT[] {
  if (Array.isArray(raw)) return raw;
  if (raw && Array.isArray(raw.records)) return raw.records;
  if (raw && Array.isArray(raw.items)) return raw.items;
  return [];
}
