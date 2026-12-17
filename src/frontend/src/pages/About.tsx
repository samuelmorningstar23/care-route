import { useEffect, useState } from "react";
import { useI18n, useTitle } from "../i18n";
import { useMeta } from "../meta";
import { api, dirOf, fmtDate, langInfo, ALL_LANGS } from "../lib";
import { boardLangs, Fit, Notice, useBoardLines } from "../components";

const NUM = (v: any) => typeof v === "number" && isFinite(v);
const isLang = (g: string) => ALL_LANGS.some((l) => l.code === g);
/** Metric names as evaluation/run_eval.py writes them (METRIC_LABELS). */
const METRIC: Record<string, string> = {
  top1: "Top-1 relevance", hit_at_3: "Hit rate at 3", recall_at_5: "Recall at 5",
  out_of_scope_turned_away: "Out of scope turned away", in_scope_wrongly_turned_away: "In scope wrongly turned away",
  n_scored: "Questions scored", n_in_scope: "In scope", n_out_of_scope: "Out of scope",
};
const RATE = (k: string) => !k.startsWith("n_");
function usePct(lang: string) {
  return (v: any, k = "top1") => (!NUM(v) ? "" : RATE(k) && v <= 1 ? Math.round(v * 100).toLocaleString(lang) + "%" : Number.isInteger(v) ? v.toLocaleString(lang) : v.toFixed(2));
}

/** Per-language results from evaluation/results.json: systems.<name>.<language>.<metric>. */
function LangTable({ data }: { data: any }) {
  const { t, lang } = useI18n();
  const pct = usePct(lang);
  const systems = data && typeof data.systems === "object" ? data.systems : null;
  const main = systems?.careroute;
  if (!main || typeof main !== "object") return null;
  const groups = Object.keys(main).filter((g) => main[g] && typeof main[g] === "object");
  const metrics = Array.from(new Set(groups.flatMap((g) => Object.keys(main[g]).filter((k) => NUM(main[g][k])))));
  if (!groups.length || !metrics.length) return null;
  const others = Object.keys(systems).filter((k) => k !== "careroute" && systems[k]?.all && NUM(systems[k].all.top1));
  const label = (g: string) => g === "all" ? t("filter.all") : isLang(g) ? langInfo(g).name : g;
  const all = main.all || {};
  const heads = ["top1", "hit_at_3", "out_of_scope_turned_away"].filter((k) => NUM(all[k]));
  return (
    <>
      {heads.length > 0 && (
        <ul className="ab-big">
          {heads.map((k) => <li key={k}><span className="ab-num" dir="ltr">{pct(all[k], k)}</span><span className="ab-lab" lang="en" dir="ltr">{METRIC[k] || k}</span></li>)}
        </ul>
      )}
      <div className="eval-wrap">
        <table className="eval eval-lang ab-table">
          <thead><tr><th scope="col"></th>{metrics.map((m) => <th key={m} scope="col" lang="en">{METRIC[m] || m}</th>)}{others.map((o) => <th key={o} scope="col" lang="en">{o} top1</th>)}</tr></thead>
          <tbody>
            {groups.map((g) => (
              <tr key={g} className={g === "all" ? "is-all" : undefined}>
                <th scope="row" lang={isLang(g) ? g : undefined} dir={isLang(g) ? dirOf(g) : undefined}>{label(g)}</th>
                {metrics.map((m) => <td key={m} dir="ltr" data-k={METRIC[m] || m}>{pct(main[g]?.[m], m)}</td>)}
                {others.map((o) => <td key={o} dir="ltr" data-k={o + " top1"}>{pct(systems[o]?.[g]?.top1)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** One row per language file: evaluation/results.json languages.rows. */
function LangRows({ data }: { data: any }) {
  const { lang } = useI18n();
  const pct = usePct(lang);
  const rows: any[] = Array.isArray(data?.languages?.rows) ? data.languages.rows : [];
  if (!rows.length) return null;
  const best = Math.max(...rows.map((r) => (NUM(r.careroute?.top1) ? r.careroute.top1 : 0)), 0.0001);
  return (
    <ul className="ab-langs">
      {rows.map((r) => {
        const c = r.careroute || {}, e = r.bm25_en || {}, a = r.bm25_all || {};
        const code = String(r.code || "");
        const own = isLang(code) ? langInfo(code).name : r.name;
        return (
          <li key={code}>
            <p className="ab-l-name"><span lang={isLang(code) ? code : undefined} dir={isLang(code) ? dirOf(code) : undefined}>{own}</span>{r.name && r.name !== own && <span className="ab-l-en" lang="en">{r.name}</span>}</p>
            <p className="ab-l-bar" aria-hidden="true"><i style={{ width: (NUM(c.top1) ? Math.max(2, (c.top1 / best) * 100) : 0) + "%" }} /></p>
            <dl dir="ltr" lang="en">
              <div className="ab-l-main"><dt>{METRIC.top1}</dt><dd>{pct(c.top1)}</dd></div>
              <div><dt>{METRIC.hit_at_3}</dt><dd>{pct(c.hit_at_3, "hit_at_3")}</dd></div>
              <div><dt>{METRIC.out_of_scope_turned_away}</dt><dd>{pct(c.out_of_scope_turned_away, "x")}</dd></div>
              <div><dt>BM25 en top1</dt><dd>{pct(e.top1)}</dd></div>
              <div><dt>BM25 all top1</dt><dd>{pct(a.top1)}</dd></div>
              <div><dt>Questions</dt><dd>{NUM(r.questions) ? r.questions.toLocaleString(lang) : ""}{NUM(r.answered_live) && r.answered_live !== r.questions ? " / " + r.answered_live.toLocaleString(lang) : ""}</dd></div>
            </dl>
          </li>
        );
      })}
    </ul>
  );
}

function flatten(o: any, prefix = "", out: [string, string][] = [], depth = 0): [string, string][] {
  if (out.length > 80 || depth > 3) return out;
  for (const [k, v] of Object.entries(o || {})) {
    const key = prefix ? prefix + " / " + k : k;
    if (v === null || v === undefined) continue;
    if (typeof v === "number") out.push([key, Number.isInteger(v) ? String(v) : v.toFixed(3)]);
    else if (typeof v === "string" && v.length < 80) out.push([key, v]);
    else if (Array.isArray(v)) out.push([key, String(v.length)]);
    else if (typeof v === "object") flatten(v, key, out, depth + 1);
  }
  return out;
}

export function About() {
  const { t, lang } = useI18n();
  const { meta } = useMeta();
  const [health, setHealth] = useState<any>(null);
  const [evalData, setEval] = useState<any>(undefined);
  useTitle(t("title.about"));
  useEffect(() => {
    api.health().then((r) => setHealth(r.ok ? r.data : null));
    api.evaluation().then((r) => setEval(r.ok ? r.data : null));
  }, []);
  const rows = evalData ? flatten(Object.fromEntries(Object.entries(evalData).filter(([k]) => k !== "systems").map(([k, v]: [string, any]) => (k === "languages" && v && typeof v === "object" ? [k, { ...v, rows: undefined }] : [k, v])))) : [];
  const m = health?.model;
  const lines = useBoardLines(boardLangs(lang), "about.title").filter((l) => l.lang !== lang);
  return (
    <div className="pg">
      <header className="band ab-band">
        <div className="band-in">
          <div className="band-name">
            <h1><Fit text={t("about.title")} lang={lang} /></h1>
            {lines.length > 0 && <p className="band-more" aria-hidden="true">{lines.map((l) => <span key={l.lang} lang={l.lang} dir={dirOf(l.lang)}>{l.lang === "en" ? l.text.toUpperCase() : l.text}</span>)}</p>}
            {meta && meta.dataset.records > 0 && (
              <div className="hero-foot"><span>{t("board.records", { n: meta.dataset.records })}</span><span>{t("board.checked", { date: fmtDate(meta.dataset.checked_on, lang) })}</span></div>
            )}
          </div>
        </div>
      </header>
      <div className="about">
        <section><h2>{t("about.what.h")}</h2><p className="ab-lead">{t("about.what.p1")}</p><p>{t("about.what.p2")}</p></section>
        <section><h2>{t("about.not.h")}</h2><p>{t("about.not.p1")}</p><p>{t("about.not.p2")}</p></section>
        <section><h2>{t("about.data.h")}</h2><p>{t("about.data.p1")}</p><p>{t("about.data.scope")}</p><p>{t("about.data.p2")}</p>
          {meta && meta.dataset.records > 0 && <p className="fact">{t("about.data.count", { records: meta.dataset.records, sources: meta.dataset.sources, date: fmtDate(meta.dataset.checked_on, lang) })}</p>}
        </section>
        <section><h2>{t("about.model.h")}</h2><p>{t("about.model.p1")}</p>
          <ol className="calls rp-line">{[t("about.model.c1"), t("about.model.c2")].map((c, i) => <li key={i}><span className="rp-dot" aria-hidden="true">{(i + 1).toLocaleString(lang)}</span><span className="rp-txt">{c}</span></li>)}</ol>
          <p>{t("about.model.p2")}</p>
          {health && m ? <p className="fact">{t("about.model.status", { model: m.model || "Param 2 Embedding", mode: m.mode || "", dims: m.dimensions || "" })}{health.model_ready === false ? " " + t("about.model.down") : ""}</p> : health === null ? <p className="fact">{t("about.model.down")}</p> : null}
        </section>
        <section className="ab-eval"><h2>{t("about.eval.h")}</h2>
          {evalData === undefined && <p className="muted">{t("list.loading")}</p>}
          {evalData === null && <p className="fact">{t("about.eval.none")}</p>}
          {evalData && (
            <>
              <p>{t("about.eval.p")}</p>
              <LangTable data={evalData} />
              <LangRows data={evalData} />
              {rows.length > 0 && (
                <details className="ab-more">
                  <summary>{t("about.eval.h")}</summary>
                  <table className="eval"><tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row" lang="en">{k}</th><td dir="ltr">{v}</td></tr>)}</tbody></table>
                </details>
              )}
            </>
          )}
        </section>
        <section><h2>{t("about.feedback.h")}</h2><p>{t("about.feedback.p")}</p></section>
        <Notice />
      </div>
    </div>
  );
}
