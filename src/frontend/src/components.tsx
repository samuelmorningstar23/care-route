import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { AVAILABLE, useI18n, useTables } from "./i18n";
import { api, dirOf, fmtDate, fmtScore, langInfo, pick, pickList, type Lang, type RecordT, type L3, STOPS, type Stop } from "./lib";

/** Board languages (SPEC-INDIA.md): the page language when it is not Hindi or English, otherwise
 *  the state's language when it is not Hindi or English; then Hindi; then English. */
export function boardLangs(pageLang: string, stateLang?: string | null): string[] {
  const first = pageLang !== "hi" && pageLang !== "en" ? pageLang : stateLang && stateLang !== "hi" && stateLang !== "en" ? stateLang : null;
  return first ? [first, "hi", "en"] : ["hi", "en"];
}
/** Lines for the board from each language's interface file (key) or a text object (label). */
export function useBoardLines(codes: string[], key: string, label?: L3 | null): { text: string; lang: string }[] {
  const tables = useTables(codes);
  const out: { text: string; lang: string }[] = [];
  for (const c of codes) {
    const text = label ? (label[c] || "").trim() : (tables[c]?.[key] || "").trim();
    if (text) out.push({ text, lang: c });
  }
  if (!out.some((l) => l.lang === "en")) out.push({ text: label?.en || tables.en?.[key] || "CareRoute", lang: "en" });
  return out;
}

/* ---------- Top bar ---------- */
export function TopBar() {
  const { t } = useI18n();
  return (
    <header className="top">
      <a className="skip" href="#main">{t("skip")}</a>
      <div className="top-row">
        <nav className="topnav" aria-label="CareRoute">
          <Link to="/" state={{ fresh: Date.now() }} className="home-mark" aria-label="CareRoute">
            <svg viewBox="0 0 40 28" width="40" height="28" aria-hidden="true"><rect x="1" y="1" width="38" height="20" rx="3" fill="#FFCC00" /><rect x="3.5" y="3.5" width="33" height="15" rx="1.5" fill="none" stroke="#000" strokeWidth="1.5" /><rect x="8" y="21" width="3" height="6" fill="#FFCC00" /><rect x="29" y="21" width="3" height="6" fill="#FFCC00" /><path d="M11 11h18" stroke="#000" strokeWidth="3" /><circle cx="11" cy="11" r="3" /><circle cx="20" cy="11" r="3" /><circle cx="29" cy="11" r="3" /></svg>
            <span>CareRoute</span>
          </Link>
          <NavLink to="/records">{t("nav.records")}</NavLink>
          <NavLink to="/about">{t("nav.about")}</NavLink>
        </nav>
        <a className="sos" href="tel:108">{t("emergency")}</a>
      </div>
      <LangStrip />
    </header>
  );
}

/* ---------- Every language, always in view, each in its own script ---------- */
function LangStrip() {
  const { t, lang, setLang } = useI18n();
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    // Measure after the page direction has flipped (Urdu, Kashmiri), so the chosen language stays in view.
    const id = requestAnimationFrame(() => {
      const ul = list.current, el = ul?.querySelector<HTMLElement>('[aria-current="true"]');
      if (!ul || !el) return;
      const u = ul.getBoundingClientRect(), e = el.getBoundingClientRect();
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      ul.scrollBy({ left: e.left - u.left - (u.width - e.width) / 2, behavior: still ? "auto" : "smooth" });
    });
    return () => cancelAnimationFrame(id);
  }, [lang]);
  function arrows(e: KeyboardEvent<HTMLUListElement>) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const all = Array.from(list.current?.querySelectorAll<HTMLButtonElement>("button") || []);
    const i = all.indexOf(document.activeElement as HTMLButtonElement);
    const step = (e.key === "ArrowRight") === (document.documentElement.dir !== "rtl") ? 1 : -1;
    all[(i + step + all.length) % all.length]?.focus();
    e.preventDefault();
  }
  return (
    <nav className="strip" aria-label={t("lang.pick")}>
      <ul ref={list} onKeyDown={arrows}>
        {AVAILABLE.map((l) => (
          <li key={l.code}>
            <button type="button" lang={l.code} dir={l.dir} aria-current={l.code === lang ? "true" : undefined} onClick={() => setLang(l.code)}>{l.name}</button>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/* ---------- One line of text that shrinks until it fits ---------- */
export function Fit({ text, lang, className }: { text: string; lang: string; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const el = ref.current, box = el?.parentElement;
    if (!el || !box) return;
    const fit = () => {
      el.style.fontSize = "";
      const cs = getComputedStyle(box);
      const w = el.scrollWidth, room = box.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      if (w > room && room > 0) el.style.fontSize = Math.floor((parseFloat(getComputedStyle(el).fontSize) * room * 0.97) / w) + "px";
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(box);
    document.fonts?.addEventListener?.("loadingdone", fit);
    return () => { ro.disconnect(); document.fonts?.removeEventListener?.("loadingdone", fit); };
  }, [text, lang]);
  return <span ref={ref} lang={lang} dir={dirOf(lang)} className={"fit " + (className || "")}>{text}</span>;
}

export function Notice() {
  const { t, lang } = useI18n();
  return <p className="notice" lang={lang}>{t("notice")}</p>;
}

/* ---------- Text helpers ---------- */
/** Inside a record, "Read it in English" switches the record's own text to English. */
export const ShowEnglish = createContext(false);
/** The language record text is read in: the page language, or English when asked for. */
export function useRecLang(): Lang {
  const { lang } = useI18n();
  return useContext(ShowEnglish) ? "en" : lang;
}

export function Txt({ v, as = "span", className }: { v: L3 | undefined; as?: any; className?: string }) {
  const lang = useRecLang();
  const p = pick(v, lang);
  if (!p.text) return null;
  const As = as;
  return <As lang={p.lang} dir={dirOf(p.lang)} className={className}>{p.text}</As>;
}

const REVIEWED = /^(checked|reviewed|human|verified|official)/i;
/** Fallback note, unchecked-translation note and the "Read it in English" control for one record. */
export function TranslationNote({ r, showEn, setShowEn }: { r: RecordT; showEn?: boolean; setShowEn?: (b: boolean) => void }) {
  const { t, lang } = useI18n();
  if (lang === "en") return null;
  const name = langInfo(lang).name;
  const p = pick(r.title, lang);
  const st = (r.translation_status as any)?.[p.lang];
  const note = showEn ? null
    : p.fallback ? t("rec.tr.fallback", { lang: name, shown: langInfo(p.lang).name })
    : p.lang !== "en" && !(st && REVIEWED.test(st)) ? t("rec.tr.unchecked", { lang: langInfo(p.lang).name })
    : null;
  const canEn = !!setShowEn && !!r.title?.en && p.lang !== "en";
  if (!note && !canEn) return null;
  return (
    <div className="tr-note">
      {note && <p>{note}</p>}
      {canEn && <button type="button" className="tr-en" lang="en" aria-pressed={!!showEn} onClick={() => setShowEn!(!showEn)}>{t("rec.english")}</button>}
    </div>
  );
}

export function SourceLine({ r }: { r: RecordT }) {
  const { t, lang } = useI18n();
  const s = r.source || {};
  const hasSource = !!(s.url || s.name);
  // A record with neither a source nor a date shows nothing, never a bare "Source:" label.
  if (!hasSource && !r.checked_on) return null;
  return (
    <p className="source">
      {hasSource && <><span className="source-k">{t("rec.source")}:</span>{" "}</>}
      {s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener">{s.name || s.url}</a> : s.name ? <span>{s.name}</span> : null}
      {r.checked_on && <span className={hasSource ? "source-d" : undefined}>{t("rec.checked", { date: fmtDate(r.checked_on, lang) })}</span>}
    </p>
  );
}

/* ---------- Feedback ---------- */
export function Feedback({ recordId, queryId }: { recordId: string | null; queryId: string | null }) {
  const { t } = useI18n();
  const [state, setState] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const [chosen, setChosen] = useState<boolean | null>(null);
  async function send(useful: boolean) {
    setChosen(useful);
    setState("saving");
    const r = await api.feedback({ record_id: recordId, query_id: queryId, useful });
    setState(r.ok ? "saved" : "failed");
  }
  return (
    <div className="feedback" role="group" aria-label={t("fb.ask")}>
      <span className="fb-q">{t("fb.ask")}</span>
      <button type="button" className="chip" aria-pressed={chosen === true} disabled={state === "saving" || state === "saved"} onClick={() => send(true)}>{t("fb.yes")}</button>
      <button type="button" className="chip" aria-pressed={chosen === false} disabled={state === "saving" || state === "saved"} onClick={() => send(false)}>{t("fb.no")}</button>
      <span className={"fb-status" + (state === "saved" ? " ok" : state === "failed" ? " bad" : "")} role="status" aria-live="polite">
        {state === "saved" ? t("fb.saved") : state === "failed" ? t("fb.failed") : ""}
      </span>
    </div>
  );
}

export function Checklist() {
  const { t } = useI18n();
  return (
    <section className="confirm" aria-labelledby="confirm-h">
      <h2 id="confirm-h">{t("confirm.title")}</h2>
      <ul>
        {[1, 2, 3, 4].map((i) => (
          <li key={i}><label><input type="checkbox" /> <span>{t("confirm." + i)}</span></label></li>
        ))}
      </ul>
    </section>
  );
}

export function CarryList({ r, idPrefix }: { r: RecordT; idPrefix: string }) {
  const { t } = useI18n();
  const lang = useRecLang();
  const c = pickList(r.carry, lang);
  const [packed, setPacked] = useState<Record<number, boolean>>({});
  if (!c.items.length) return <p className="muted">{t("rec.carry.none")}</p>;
  const n = c.items.filter((_, i) => packed[i]).length;
  return (
    <div className={"slip" + (n === c.items.length ? " is-done" : "")}>
      <p className="slip-n" dir="ltr" aria-hidden="true">{n} / {c.items.length}</p>
      <ul className="carry" lang={c.lang} dir={dirOf(c.lang)}>
        {c.items.map((it, i) => (
          <li key={i}><label><input type="checkbox" id={`${idPrefix}-c${i}`} checked={!!packed[i]} onChange={(e) => setPacked({ ...packed, [i]: e.target.checked })} /> <span>{it}</span></label></li>
        ))}
      </ul>
    </div>
  );
}

export function PhoneBig({ phone }: { phone: string }) {
  const { t } = useI18n();
  const digits = phone.replace(/[^\d+]/g, "");
  return <a className="phone-big" dir="ltr" href={"tel:" + digits} aria-label={t("rec.call", { phone })}>{phone}</a>;
}

/* ---------- The route line ---------- */
const SIGN: Record<Stop, ReactNode> = {
  pay: <path d="M15 12h14M15 18h14M19 12c9 0 9 11 0 11h-4l11 10" />,
  go: <path d="M12 33V15h20v18M19 33v-6h6v6M22 17.500v6M19 20.500h6" />,
  carry: <path d="M15 11h9l6 6v16H15zM24 11v6h6M19 22.500h7M19 27.500h7" />,
  call: <path d="M16 12l4 5-2 3c1 2.500 3.500 5 6 6l3-2 5 4c-1 4-5 5-9 3-5-2-9-6-10-11-1-4 0-7 3-8z" />,
};
export function StopMark({ stop }: { stop: Stop; i?: number }) {
  return (
    <svg className="stop-mark" viewBox="0 0 44 44" width="44" height="44" aria-hidden="true">
      <circle cx="22" cy="22" r="19.500" fill="#fff" stroke="currentColor" strokeWidth="5" />
      <g fill="none" stroke="#000" strokeWidth="2.600" strokeLinecap="round" strokeLinejoin="round">{SIGN[stop]}</g>
    </svg>
  );
}

export const stopKey = (s: string) => "stop." + s;
export { STOPS, fmtScore };
