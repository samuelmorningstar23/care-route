import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import headlines from "virtual:headlines";
import { guessLang, useI18n, useTitle } from "../i18n";
import { useMeta } from "../meta";
import { api, detectLang, dirOf, fmtDate, fmtScore, langInfo, OFFLINE_CODES, pick, TYPES, STOPS, type Lang, type Passage, type SearchResp, type ApiError, type Meta, type Place } from "../lib";
import { boardLangs, Fit, Notice, STOPS as STOP_IDS, StopMark, useBoardLines } from "../components";
import { RouteLine } from "./RouteLine";

/** "All of India" first, then every state and union territory by name in the page language. */
export function useStateOptions(meta: Meta | null): { id: string; name: string }[] {
  const { t, lang } = useI18n();
  const rest = (meta?.states || []).filter((s) => s.id && s.id !== "IN")
    .map((s) => ({ id: s.id, name: pick(s.name, lang).text || s.id }));
  let coll: Intl.Collator | null = null;
  try { coll = new Intl.Collator(lang); } catch { coll = new Intl.Collator("en"); }
  rest.sort((a, b) => coll!.compare(a.name, b.name));
  return [{ id: "IN", name: t("q.state.all") }, ...rest];
}

type Stored = { query: string; state: string; district: string };
const KEY = "careroute.q.";

function saveQuery(s: Stored): string {
  const k = Math.random().toString(36).slice(2, 10);
  try { sessionStorage.setItem(KEY + k, JSON.stringify(s)); } catch {}
  return k;
}
function readQuery(k: string | null): Stored | null {
  if (!k) return null;
  try { const v = sessionStorage.getItem(KEY + k); return v ? JSON.parse(v) : null; } catch { return null; }
}

function BoardFoot({ meta, stateId }: { meta: Meta | null; stateId: string }) {
  const { t, lang } = useI18n();
  if (!meta) return null;
  const st = meta.states.find((s) => s.id === stateId);
  return (
    <>
      <span>{t("board.records", { n: meta.dataset.records })}</span>
      <span>{stateId === "IN" || !st ? t("q.state.all") : pick(st.name, lang).text}</span>
      <span>{meta.dataset.checked_on ? t("board.checked", { date: fmtDate(meta.dataset.checked_on, lang) }) : ""}</span>
    </>
  );
}

export function Home() {
  const { t, lang, followLang } = useI18n();
  const { meta } = useMeta();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const fresh = (useLocation().state as { fresh?: number } | null)?.fresh;
  const rKey = params.get("r");
  const stored = useMemo(() => readQuery(rKey), [rKey]);

  const [query, setQuery] = useState(stored?.query || "");
  const [stateId, setStateId] = useState(params.get("state") || stored?.state || "IN");
  const [district, setDistrict] = useState(params.get("district") || stored?.district || "");
  const [formErr, setFormErr] = useState("");
  const [resp, setResp] = useState<SearchResp | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const taRef = useRef<HTMLTextAreaElement>(null);

  const fStop = params.get("stop") || "";
  const fType = params.get("type") || "";
  const fNeed = params.get("need") || "";

  useTitle(t("title.home"));

  useEffect(() => {
    if (meta && meta.states.length && stateId !== "IN" && !meta.states.find((s) => s.id === stateId)) setStateId("IN");
  }, [meta]);

  // Run the search whenever the result key or filters in the URL change.
  useEffect(() => {
    if (!rKey) { setResp(null); setErr(null); setBusy(false); return; }
    const s = readQuery(rKey);
    if (!s) { setResp(null); setErr(null); return; }
    setQuery(s.query);
    const my = ++seq.current;
    setBusy(true); setErr(null);
    const body: any = { query: s.query, lang, state: params.get("state") || s.state, top_k: 5 };
    const d = params.get("district") || s.district; if (d) body.district = d;
    if (fStop) body.stops = [fStop];
    if (fType) body.record_types = [fType];
    if (fNeed) body.need = fNeed;
    api.search(body).then((r) => {
      if (my !== seq.current) return;
      setBusy(false);
      if (r.ok) { setResp(r.data); setErr(null); }
      else { setResp(null); setErr(r.error); }
    });
    // lang is sent only as a hint, so a language switch does not re-run the search
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rKey, fStop, fType, fNeed, params.get("district"), params.get("state")]);

  // The logo starts over: an empty box, in the person's own language.
  useEffect(() => {
    if (fresh && !rKey) { setQuery(""); setStateId("IN"); setDistrict(""); followLang(null); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fresh]);

  // The page follows the question: start typing in Tamil and the whole page turns to Tamil.
  useEffect(() => {
    if (rKey) return;
    const id = setTimeout(() => { const g = guessLang(query, lang); if (g) followLang(g); }, 350);
    return () => clearTimeout(id);
  }, [query, rKey]);

  function run(text: string, st = stateId, dist = district, as?: Lang) {
    const q = text.trim();
    if (!q) { setFormErr(t("q.empty")); taRef.current?.focus(); return; }
    setFormErr("");
    const g = as || guessLang(q, lang);
    if (g && g !== lang) followLang(g);
    const k = saveQuery({ query: q, state: st, district: dist });
    const p = new URLSearchParams({ r: k, state: st });
    if (dist) p.set("district", dist);
    nav("/?" + p.toString());
    window.scrollTo({ top: 0 });
  }
  function onSubmit(e: FormEvent) { e.preventDefault(); run(query); }
  function setFilter(name: string, value: string) {
    const p = new URLSearchParams(params);
    if (value) p.set(name, value); else p.delete(name);
    setParams(p, { replace: true });
  }
  function clearFilters() {
    const p = new URLSearchParams(params);
    ["stop", "type", "need"].forEach((k) => p.delete(k));
    setParams(p, { replace: true });
  }

  const stateObj = meta?.states.find((s) => s.id === stateId);
  const offline = err && OFFLINE_CODES.has(err.code);
  const showResults = !!rKey && !!stored;
  const filtersOn = !!(fStop || fType || fNeed);

  // Board text: up to three scripts, following the page language and the chosen state.
  const curState = showResults ? (params.get("state") || stored?.state || stateId) : stateId;
  const curStateObj: Place | undefined = meta?.states.find((s) => s.id === curState);
  const codes = boardLangs(lang, curStateObj?.language);
  const tone: "plain" | "none" | "off" = showResults && offline ? "off" : showResults && resp && resp.match === "none" ? "none" : "plain";
  const docsOnly = tone === "none" && !!resp?.passages?.length;
  const boardKey = tone === "off" ? "off.board" : docsOnly ? "doc.title" : tone === "none" ? "nomatch.board" : "board.name";
  const lines = useBoardLines(codes, boardKey, showResults && tone === "plain" && resp?.need ? resp.need.label : null);
  const stateOptions = useStateOptions(meta);
  const byState = meta?.dataset.by_state;
  const stateHasNone = showResults && curState !== "IN" && !!byState && !(Number(byState[curState]) > 0);

  const examples = meta?.examples || [];
  const askRef = useRef<HTMLFormElement>(null);
  function chooseState(id: string) {
    setStateId(id); setDistrict("");
    askRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    taRef.current?.focus({ preventScroll: true });
  }
  const mainLine = lines.find((l) => l.lang === lang) || lines[lines.length - 1];
  const otherLines = lines.filter((l) => l !== mainLine);

  return (
    <div className={"home" + (showResults ? " has-results" : "")}>
      {!showResults && (
        <>
          <section className="hero">
            <div className="hero-in">
              <label htmlFor="q" className="hero-ask">{t("q.label")}</label>
              <ManyScripts skip={lang} paused={query.length > 0} />
              <div className="hero-foot"><BoardFoot meta={meta} stateId={curState} /></div>
            </div>
          </section>

          <div className="ticket-row">
          <form className="ticket" ref={askRef} onSubmit={onSubmit} noValidate>
            <div className="ticket-q">
              <textarea id="q" ref={taRef} rows={3} value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("q.placeholder")} dir={query ? "auto" : undefined} lang={query ? guessLang(query, lang) || lang : undefined}
                aria-describedby={"q-hint" + (formErr ? " q-err" : "")} aria-invalid={!!formErr}
                onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(query); }} />
              {formErr && <p id="q-err" className="err-line" role="alert">{formErr}</p>}
              <p id="q-hint" className="ask-hint">{t("q.hint")}</p>
            </div>
            <div className="ticket-side">
              <label className="field">
                <span>{t("q.state")}</span>
                <select required value={stateId} onChange={(e) => { setStateId(e.target.value); setDistrict(""); }}>
                  {stateOptions.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                </select>
              </label>
              {!!stateObj?.districts.length && (
                <label className="field">
                  <span>{t("q.district")} <em>({t("q.optional")})</em></span>
                  <select value={district} onChange={(e) => setDistrict(e.target.value)}>
                    <option value="">{t("q.district.any")}</option>
                    {stateObj.districts.map((d) => <option key={d.id} value={d.id}>{pick(d.name, lang).text}</option>)}
                  </select>
                </label>
              )}
              <button className="btn-main" type="submit">{t("q.submit")}</button>
            </div>
          </form>
          </div>

          {examples.length > 0 && (
            <section className="departures" aria-labelledby="dep-h">
              <div className="wide">
                <h2 id="dep-h">{t("q.examples")}</h2>
                <ul>
                  {examples.map((ex, i) => {
                    const place = meta?.states.find((x) => x.id === ex.state);
                    return (
                      <li key={i}>
                        <button type="button" onClick={() => { const st = ex.state || stateId; setStateId(st); setDistrict(""); setQuery(ex.text); run(ex.text, st, "", ex.lang); }}>
                          <span className="dep-lang" lang={ex.lang}><bdi>{langInfo(ex.lang).name}</bdi></span>
                          <span className="dep-q" lang={ex.lang}><bdi>{ex.text}</bdi></span>
                          <span className="dep-place" lang={ex.lang}><bdi>{place ? pick(place.name, ex.lang).text : ""}</bdi></span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </section>
          )}

          {!!meta?.states.length && (
            <section className="wall" aria-labelledby="wall-h">
              <div className="wide">
                <h2 id="wall-h">{t("q.state.hint")}</h2>
                <ul>
                  {meta.states.filter((x) => x.id !== "IN").map((x) => (
                    <li key={x.id}>
                      <button type="button" aria-pressed={x.id === stateId} onClick={() => chooseState(x.id)}>
                        {[...new Set([x.language === "en" ? "hi" : x.language || "hi", "hi", "en"])].filter((c) => x.name[c]).map((c) => (
                          <Fit key={c} text={c === "en" ? (x.name.en || "").toUpperCase() : x.name[c] || ""} lang={c} className={c === "en" ? "w-en" : "w-loc"} />
                        ))}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          )}
          <div className="wide foot"><Notice /></div>
        </>
      )}

      {showResults && (
        <header className={"band tone-" + (docsOnly ? "docs" : tone)}>
          <div className="band-in">
            <div className="band-name">
              <h1 key={mainLine.text}><Fit text={mainLine.text} lang={mainLine.lang} /></h1>
              <p className="band-more" aria-hidden="true">
                {otherLines.map((l) => <span key={l.lang} lang={l.lang} dir={dirOf(l.lang)}>{l.lang === "en" ? l.text.toUpperCase() : l.text}</span>)}
              </p>
              <div className="hero-foot"><BoardFoot meta={meta} stateId={curState} /></div>
            </div>
            <div className="asked">
              <p className="asked-k">{t("res.asked")}</p>
              <p className="asked-q" lang={detectLang(stored?.query || "")} dir="auto">{resp?.removed_personal_details ? (stored?.query || "").replace(/\d[\d\s-]{4,}\d/g, "…").replace(/\S+@\S+/g, "…") : stored?.query}</p>
              <Link to="/" className="link-strong" onClick={() => setQuery(stored?.query || "")}>{t("res.change")}</Link>
            </div>
          </div>
        </header>
      )}
      {showResults && resp && resp.match === "found" && <StopNav resp={resp} />}

      {showResults && (
        <div className="results">
          <div className="results-main">
            {busy && <Waiting n={meta?.dataset.records || 0} />}
            {!busy && offline && (
              <section className="state-panel off" role="status">
                <h1>{t("off.title")}</h1>
                <p>{t("off.body")}</p>
                <div className="row-actions">
                  <Link className="btn-main" to="/records">{t("off.list")}</Link>
                  <button type="button" className="btn-plain" onClick={() => { const p = new URLSearchParams(params); setParams(p, { replace: true }); window.location.reload(); }}>{t("off.retry")}</button>
                </div>
              </section>
            )}
            {!busy && err && !offline && (
              <section className="state-panel err" role="alert">
                <p>{err.code === "rate_limited" ? t("err.rate") : err.message || t("err.generic")}</p>
              </section>
            )}
            {!busy && resp && (
              <>
                {resp.mode === "recorded" && (
                  <p className="tag-recorded"><strong>{t("res.recorded", { date: fmtDate(resp.recorded_at, lang, true) })}</strong> {t("res.recorded.why")}</p>
                )}
                {resp.removed_personal_details && <p className="tag-removed" role="status">{t("res.removed")}</p>}
                {stateHasNone && <p className="tag-state" role="status">{t("res.state.none", { state: curStateObj ? pick(curStateObj.name, lang).text : curState })}</p>}
                {resp.match === "none" ? (
                  resp.passages?.length ? <><Passages items={resp.passages} /><NoMatch resp={resp} quiet /></> : <NoMatch resp={resp} />
                ) : (
                  <><RouteLine resp={resp} filtersOn={filtersOn} /><Passages items={resp.passages || []} /></>
                )}
              </>
            )}
          </div>
          <aside className="results-side" aria-label={t("res.matches")}>
            {resp && resp.match === "found" && (
              <section className="matches">
                <h2>{t("res.matches")}</h2>
                <ol>
                  {resp.results.map((h) => (
                    <li key={h.id}>
                      <span className="m-rank">{h.rank}</span>
                      <Link to={"/record/" + h.id} className="m-title" lang={pick(h.record.title, lang).lang} dir={dirOf(pick(h.record.title, lang).lang)}>{pick(h.record.title, lang).text}</Link>
                      <span className="m-score" dir="ltr" title={t("res.score")}>{fmtScore(h.score)}</span>
                      <span className="m-bar" aria-hidden="true"><i style={{ width: Math.max(4, Math.min(100, h.score * 100)) + "%" }} /></span>
                      <span className="m-stop">{t("stop." + h.record.stop)}</span>
                    </li>
                  ))}
                </ol>
                {resp.results.length === 0 && <p className="muted">{t("filter.none")}</p>}
                <p className="m-help">{t("res.score.help")}</p>
              </section>
            )}
            {(resp || filtersOn) && !offline && (
              <details className="filters" open={filtersOn || undefined}>
                <summary>{t("filter.title")}</summary>
                <label className="field"><span>{t("filter.stop")}</span>
                  <select value={fStop} onChange={(e) => setFilter("stop", e.target.value)}>
                    <option value="">{t("filter.all")}</option>
                    {STOPS.map((s) => <option key={s} value={s}>{t("stop." + s)}</option>)}
                  </select>
                </label>
                <label className="field"><span>{t("filter.type")}</span>
                  <select value={fType} onChange={(e) => setFilter("type", e.target.value)}>
                    <option value="">{t("filter.all")}</option>
                    {TYPES.map((s) => <option key={s} value={s}>{t("type." + s)}</option>)}
                  </select>
                </label>
                <label className="field"><span>{t("filter.need")}</span>
                  <select value={fNeed} onChange={(e) => setFilter("need", e.target.value)}>
                    <option value="">{t("filter.all")}</option>
                    {(meta?.needs || []).filter((n) => n.id !== "any").map((n) => <option key={n.id} value={n.id}>{pick(n.label, lang).text}</option>)}
                  </select>
                </label>
                <label className="field"><span>{t("filter.district")}</span>
                  <select value={params.get("district") || ""} onChange={(e) => setFilter("district", e.target.value)}>
                    <option value="">{t("q.district.any")}</option>
                    {(curStateObj?.districts || []).map((d) => <option key={d.id} value={d.id}>{pick(d.name, lang).text}</option>)}
                  </select>
                </label>
                {filtersOn && <button type="button" className="btn-plain" onClick={clearFilters}>{t("filter.clear")}</button>}
              </details>
            )}
            {resp && resp.match === "found" && (
              <div className="take">
                <button type="button" className="btn-main print-btn" onClick={() => window.print()}>{t("res.print")}</button>
                <a className="btn-plain" href={"https://wa.me/?text=" + encodeURIComponent(shareText(resp, lang, t))} target="_blank" rel="noreferrer noopener">WhatsApp</a>
              </div>
            )}
          </aside>
          <Notice />
        </div>
      )}
      {!showResults && rKey && !stored && <p className="muted pad">{t("q.empty")}</p>}
    </div>
  );
}

/** The same question in the other languages, two at a time, like the changing lines of a station display. */
function ManyScripts({ skip, paused }: { skip: string; paused: boolean }) {
  const codes = useMemo(() => {
    const order = ["ta", "bn", "te", "ur", "gu", "ml", "mr", "or", "kn", "pa", "hi", "as", "mni", "sat", "ne", "ks", "mai", "kok", "sd", "doi", "brx", "sa", "en"];
    return order.filter((c) => c !== skip && headlines[c]);
  }, [skip]);
  const [i, setI] = useState(0);
  useEffect(() => {
    if (paused || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = setInterval(() => setI((n) => n + 1), 2600);
    return () => clearInterval(id);
  }, [paused, skip]);
  if (codes.length < 2) return null;
  const shown = [codes[(i * 2) % codes.length], codes[(i * 2 + 1) % codes.length]];
  return (
    <div className="scripts" aria-hidden="true">
      {shown.map((c, n) => <p key={n + c} className="flip" style={{ animationDelay: n * 120 + "ms" }}><Fit text={headlines[c]} lang={c} /></p>)}
    </div>
  );
}

/** The four stops along the top. Tap one to jump, and the one being read is marked. */
function StopNav({ resp }: { resp: SearchResp }) {
  const { t } = useI18n();
  const [at, setAt] = useState<string>("pay");
  useEffect(() => {
    const els = STOP_IDS.map((x) => document.getElementById("stop-" + x)).filter(Boolean) as HTMLElement[];
    const onScroll = () => {
      const line = window.innerHeight * 0.35;
      let cur = els[0]?.id;
      for (const el of els) if (el.getBoundingClientRect().top <= line) cur = el.id;
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 40) cur = els[els.length - 1]?.id;
      if (cur) setAt(cur.replace("stop-", ""));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [resp.query_id]);
  return (
    <nav className="stopnav" aria-label={t("filter.stop")}>
      <ol>
        {resp.route.map((x) => (
          <li key={x.stop} className={(x.stop === at ? "is-at" : "") + (x.records.length ? "" : " is-empty")}>
            <a href={"#stop-" + x.stop} aria-current={x.stop === at ? "step" : undefined} onClick={(e) => { e.preventDefault(); document.getElementById("stop-" + x.stop)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>
              <StopMark stop={x.stop} /><span>{t("stop." + x.stop)}</span>
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** Plain text of the route for a family chat: what, number and official link of each record, and the notice. */
function shareText(resp: SearchResp, lang: Lang, t: (k: string) => string): string {
  const out: string[] = [resp.need ? pick(resp.need.label, lang).text : "CareRoute"];
  for (const x of resp.route) {
    if (!x.records.length) continue;
    out.push("", "*" + t("stop." + x.stop) + "*");
    for (const { record: r } of x.records) out.push([pick(r.title, lang).text, pick(r.gives, lang).text].filter(Boolean).join(": "), ...(r.contact?.phone ? [r.contact.phone] : []), ...(r.source?.url ? [r.source.url] : []));
  }
  return [...out, "", t("notice")].join("\n");
}

function Waiting({ n }: { n: number }) {
  const { t } = useI18n();
  return (
    <div className="waiting" role="status" aria-live="polite">
      <div className="wait-line" aria-hidden="true"><span className="wait-dot" /></div>
      <p>{t("wait", { n: n || "" }).replace("  ", " ")}</p>
    </div>
  );
}

/** Up to three passages from official documents, word for word, each with its source. */
function Passages({ items }: { items: Passage[] }) {
  const { t } = useI18n();
  if (!items.length) return null;
  return (
    <section className="passages" aria-labelledby="doc-h">
      <h2 id="doc-h">{t("doc.title")}</h2>
      <p className="muted">{t("doc.note")}</p>
      {items.map((p) => (
        <figure key={p.id}>
          <blockquote lang={detectLang(p.text)} dir="auto">{p.text}</blockquote>
          <figcaption>
            <cite lang="en" dir="ltr">{p.title}</cite>
            <span lang="en" dir="ltr">{p.publisher}</span>
            <a href={p.url} target="_blank" rel="noreferrer noopener">{t("rec.open")}</a>
          </figcaption>
        </figure>
      ))}
    </section>
  );
}

function NoMatch({ resp, quiet }: { resp: SearchResp; quiet?: boolean }) {
  const { t, lang } = useI18n();
  return (
    <section className="state-panel none">
      {!quiet && <><h2 className="nm-h">{t("nomatch.board")}</h2>
      <p>{t("nomatch.body")}</p></>}
      <div className="row-actions">
        <a className="btn-call" href="tel:108">{t("nomatch.108")}</a>
        <a className="btn-call quiet" href="tel:104">{t("nomatch.104")}</a>
        <Link className="btn-plain" to="/records">{t("nomatch.list")}</Link>
      </div>
      {resp.nearest.length > 0 && (
        <>
          <h2>{t("nomatch.nearest")}</h2>
          <ol className="nearest">
            {resp.nearest.slice(0, 3).map((h) => (
              <li key={h.id}>
                <Link to={"/record/" + h.id} lang={pick(h.record.title, lang).lang} dir={dirOf(pick(h.record.title, lang).lang)}>{pick(h.record.title, lang).text}</Link>
                <span className="m-score" dir="ltr">{fmtScore(h.score)}</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
