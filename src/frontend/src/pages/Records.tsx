import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useI18n, useTitle } from "../i18n";
import { useMeta } from "../meta";
import { api, fmtDate, pick, STOPS, TYPES, unwrapRecords, type RecordT } from "../lib";
import { boardLangs, Fit, Notice, StopMark, TranslationNote, Txt, useBoardLines } from "../components";
import { useStateOptions } from "./Home";
import { dirOf } from "../lib";

export function Records() {
  const { t, lang } = useI18n();
  const { meta } = useMeta();
  const [params, setParams] = useSearchParams();
  const [rows, setRows] = useState<RecordT[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [q, setQ] = useState(params.get("q") || "");
  useTitle(t("title.records"));

  const f = { state: params.get("state") || "", district: params.get("district") || "", need: params.get("need") || "", stop: params.get("stop") || "", type: params.get("type") || "", q: params.get("q") || "" };

  useEffect(() => {
    let live = true;
    setFailed(false);
    api.records(f).then((r) => {
      if (!live) return;
      if (r.ok) setRows(unwrapRecords(r.data)); else { setFailed(true); setRows(null); }
    });
    return () => { live = false; };
  }, [params.toString()]);

  useEffect(() => {
    const id = setTimeout(() => { if (q !== f.q) set("q", q); }, 300);
    return () => clearTimeout(id);
  }, [q]);

  function set(name: string, v: string) {
    const p = new URLSearchParams(params);
    if (v) p.set(name, v); else p.delete(name);
    if (name === "state") p.delete("district");
    setParams(p, { replace: true });
  }
  const stateObj = meta?.states.find((s) => s.id === f.state);
  const stateOptions = useStateOptions(meta);
  const any = Object.values(f).some(Boolean);
  const [mainLine, ...otherLines] = useBoardLines(boardLangs(lang), "list.title");

  // "All of India" first, then each state in the same order as the state list.
  const order = stateOptions.map((s) => s.id);
  const groups: { id: string; name: string; items: RecordT[] }[] = [];
  for (const r of rows || []) {
    let g = groups.find((x) => x.id === r.state);
    if (!g) { g = { id: r.state, name: r.state === "IN" ? t("rec.state.IN") : stateOptions.find((s) => s.id === r.state)?.name || r.state, items: [] }; groups.push(g); }
    g.items.push(r);
  }
  const rank = (id: string) => (order.indexOf(id) < 0 ? 999 : order.indexOf(id));
  groups.sort((a, b) => rank(a.id) - rank(b.id));

  /** The small name board: the state's own script, then Hindi, then English, like the wall on the home page. */
  const boardOf = (id: string) => {
    const s = meta?.states.find((x) => x.id === id);
    if (!s) return [];
    const codes = [...new Set([s.language === "en" ? "hi" : s.language || "hi", "hi", "en"])];
    return codes.filter((c) => s.name?.[c]).map((c) => ({ c, text: c === "en" ? (s.name.en || "").toUpperCase() : s.name[c] || "" }));
  };

  return (
    <div className="pg">
      <header className="band rl-band">
        <div className="band-in">
          <div className="band-name">
            <h1><Fit text={t("list.title")} lang={lang} /></h1>
            {otherLines.length > 0 && mainLine && (
              <p className="band-more" aria-hidden="true">
                {[mainLine, ...otherLines].filter((l) => l.lang !== lang).map((l) => <span key={l.lang} lang={l.lang} dir={dirOf(l.lang)}>{l.lang === "en" ? l.text.toUpperCase() : l.text}</span>)}
              </p>
            )}
            <div className="hero-foot">
              {rows ? <span className="rl-count" role="status">{t("list.count", { n: rows.length })}</span> : <span role="status">{failed ? "" : t("list.loading")}</span>}
              {meta?.dataset.checked_on ? <span>{t("board.checked", { date: fmtDate(meta.dataset.checked_on, lang) })}</span> : <span />}
            </div>
          </div>
          <form className="asked rl-find" onSubmit={(e) => e.preventDefault()} role="search">
            <label className="rl-q"><span className="asked-k">{t("list.q")}</span><input type="search" value={q} onChange={(e) => setQ(e.target.value)} /></label>
          </form>
        </div>
      </header>

      <div className="records-page">
        <div className="rl-filters" role="group" aria-label={t("filter.title")}>
          <div className="rl-stops" role="group" aria-label={t("filter.stop")}>
            {STOPS.map((s) => (
              <button key={s} type="button" aria-pressed={f.stop === s} onClick={() => set("stop", f.stop === s ? "" : s)}>
                <StopMark stop={s} i={0} /><span>{t("stop." + s)}</span>
              </button>
            ))}
          </div>
          <div className="rl-types" role="group" aria-label={t("filter.type")}>
            <button type="button" aria-pressed={!f.type} onClick={() => set("type", "")}>{t("filter.all")}</button>
            {TYPES.map((s) => <button key={s} type="button" aria-pressed={f.type === s} onClick={() => set("type", f.type === s ? "" : s)}>{t("type." + s)}</button>)}
          </div>
          <div className="rl-selects">
            <label className="rl-sel"><span>{t("q.state")}</span>
              <select value={f.state} onChange={(e) => set("state", e.target.value)}>
                <option value="">{t("filter.all")}</option>
                {stateOptions.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select></label>
            <label className="rl-sel"><span>{t("q.district")}</span>
              <select value={f.district} onChange={(e) => set("district", e.target.value)} disabled={!stateObj?.districts.length}>
                <option value="">{t("q.district.any")}</option>
                {(stateObj?.districts || []).map((d) => <option key={d.id} value={d.id}>{pick(d.name, lang).text}</option>)}
              </select></label>
            <label className="rl-sel"><span>{t("filter.need")}</span>
              <select value={f.need} onChange={(e) => set("need", e.target.value)}>
                <option value="">{t("filter.all")}</option>
                {(meta?.needs || []).map((n) => <option key={n.id} value={n.id}>{pick(n.label, lang).text}</option>)}
              </select></label>
            {any && <button type="button" className="btn-plain rl-clear" onClick={() => { setQ(""); setParams(new URLSearchParams(), { replace: true }); }}>{t("filter.clear")}</button>}
          </div>
        </div>

        {failed && <p className="state-panel err" role="alert">{t("list.error")}</p>}
        {!rows && !failed && <p className="muted">{t("list.loading")}</p>}
        {rows && rows.length === 0 && <p className="muted rl-none">{t("list.none")}</p>}

        {groups.length > 1 && (
          <nav className="rl-index" aria-label={t("q.state")}>
            <ul>{groups.map((g) => <li key={g.id}><a href={"#place-" + g.id}>{g.name} <span dir="ltr">{g.items.length.toLocaleString(lang)}</span></a></li>)}</ul>
          </nav>
        )}

        {groups.map((g) => {
          const board = boardOf(g.id);
          return (
            <section key={g.id} id={"place-" + g.id} className={"rl-group" + (g.id === "IN" ? " is-india" : "")} aria-labelledby={"place-h-" + g.id}>
              <h2 id={"place-h-" + g.id} className="rl-head">
                <span className="rl-board" aria-hidden={board.length > 0 && g.id !== "IN" ? "true" : undefined}>
                  {g.id === "IN" || !board.length
                    ? <span className="rl-b-loc">{g.name}</span>
                    : board.map((b) => <span key={b.c} lang={b.c} dir={dirOf(b.c)} className={b.c === "en" ? "rl-b-en" : "rl-b-loc"}>{b.text}</span>)}
                </span>
                {g.id !== "IN" && board.length > 0 && <span className="sr-only">{g.name}</span>}
                <span className="rl-n">{t("list.count", { n: g.items.length })}</span>
              </h2>
              <ul className="rec-list">
                {g.items.map((r) => {
                  const gv = pick(r.gives, lang);
                  return (
                    <li key={r.id} className={"row stop-" + r.stop}>
                      <StopMark stop={r.stop} i={0} />
                      <div className="row-main">
                        <p className="row-meta"><span>{t("stop." + r.stop)}</span><span>{t("type." + r.record_type)}</span></p>
                        <h3><Link to={"/record/" + r.id}><Txt v={r.title} /></Link></h3>
                        {gv.text && <p className="row-gives" lang={gv.lang} dir={dirOf(gv.lang)}><mark>{gv.text}</mark></p>}
                        <Txt v={r.summary} as="p" className="row-sum" />
                        <p className="row-src">{r.source?.url ? <a href={r.source.url} target="_blank" rel="noreferrer noopener">{r.source?.name || r.source.url}</a> : r.source?.name}{r.checked_on && <span className="source-d">{t("rec.checked", { date: fmtDate(r.checked_on, lang) })}</span>}</p>
                        <TranslationNote r={r} />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
        <Notice />
      </div>
    </div>
  );
}
