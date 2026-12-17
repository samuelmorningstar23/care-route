import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useI18n, useTitle } from "../i18n";
import { useMeta } from "../meta";
import { api, dirOf, fmtDate, pick, pickList, type RecordT } from "../lib";
import { boardLangs, CarryList, Checklist, Feedback, Fit, Notice, PhoneBig, ShowEnglish, StopMark, TranslationNote, Txt, useBoardLines } from "../components";

export function RecordPage() {
  const { id = "" } = useParams();
  const { t, lang: pageLang } = useI18n();
  const [showEn, setShowEn] = useState(false);
  const lang = showEn ? "en" : pageLang;
  const { meta } = useMeta();
  const nav = useNavigate();
  const [rec, setRec] = useState<RecordT | null>(null);
  const [related, setRelated] = useState<RecordT[]>([]);
  const [status, setStatus] = useState<"loading" | "ok" | "missing" | "error">("loading");

  useEffect(() => {
    setStatus("loading");
    api.record(id).then((r) => {
      if (!r.ok) { setStatus(r.error.status === 404 ? "missing" : "error"); return; }
      const d = r.data || {};
      const one: RecordT = d.record || d;
      setRec(one);
      setRelated(d.related || d.related_records || []);
      setStatus("ok");
      window.scrollTo(0, 0);
    });
  }, [id]);

  const title = rec ? pick(rec.title, lang).text : "";
  useTitle(rec ? t("title.record", { title }) : t("title.home"));

  const needId = rec?.needs?.[0];
  const need = meta?.needs.find((n) => n.id === needId);
  const recState = meta?.states.find((s) => s.id === rec?.state);
  const lines = useBoardLines(boardLangs(pageLang, recState?.language), "board.name", need?.label || null);
  const [mainLine, ...otherLines] = lines;
  const back = () => (window.history.length > 1 ? nav(-1) : nav("/"));
  const place = rec ? (rec.state === "IN" ? t("rec.state.IN") : pick(recState?.name, pageLang).text || rec.state) : "";
  const gives = rec ? pick(rec.gives, lang) : null;
  const steps = rec ? pickList(rec.steps, lang) : null;

  return (
    <div className="pg">
      <header className="band rp-band">
        <div className="band-in">
          <div className="band-name">
            {mainLine && <p className="band-big" key={mainLine.text}><Fit text={mainLine.lang === "en" ? mainLine.text : mainLine.text} lang={mainLine.lang} /></p>}
            {otherLines.length > 0 && (
              <p className="band-more" aria-hidden="true">
                {otherLines.map((l) => <span key={l.lang} lang={l.lang} dir={dirOf(l.lang)}>{l.lang === "en" ? l.text.toUpperCase() : l.text}</span>)}
              </p>
            )}
            {rec && status === "ok" && (
              <div className="hero-foot"><span>{t("stop." + rec.stop)}</span><span>{t("type." + rec.record_type)}</span><span>{place}</span></div>
            )}
          </div>
          {rec && status === "ok" && (
            <div className="asked rp-src">
              <p className="asked-k">{t("rec.source")}</p>
              {rec.checked_on && <p className="checked rp-checked">{t("rec.checked", { date: fmtDate(rec.checked_on, lang) })}</p>}
              {rec.source?.name && <p className="src-name">{rec.source.name}</p>}
              {rec.source?.url && <p><a href={rec.source.url} target="_blank" rel="noreferrer noopener" className="link-strong">{t("rec.open")}</a></p>}
              {rec.source?.url && <p className="src-url" dir="ltr">{rec.source.url}</p>}
              {rec.source?.published && <p className="muted">{t("rec.published", { date: fmtDate(rec.source.published, lang) })}</p>}
            </div>
          )}
        </div>
      </header>
      <div className="record-page">
        <div className="rp-top">
          <button type="button" className="btn-plain" onClick={back}>{t("rec.back")}</button>
        </div>
        {status === "loading" && <p className="muted pad" role="status">{t("rec.loading")}</p>}
        {status === "missing" && <section className="state-panel"><p>{t("rec.notfound")}</p><Link className="btn-main" to="/records">{t("nomatch.list")}</Link></section>}
        {status === "error" && <section className="state-panel off"><p>{t("list.error")}</p><Link className="btn-main" to="/records">{t("nomatch.list")}</Link></section>}
        {status === "ok" && rec && (
          <ShowEnglish.Provider value={showEn}>
          <article className="record">
            <header className="rec-head">
              <p className="rec-stop"><StopMark stop={rec.stop} i={0} /> <span>{t("stop." + rec.stop)}</span> <span className="rec-type">{t("type." + rec.record_type)}</span></p>
              <h1><Txt v={rec.title} /></h1>
              {gives?.text && <p className="gives" lang={gives.lang} dir={dirOf(gives.lang)}><mark>{gives.text}</mark></p>}
              <Txt v={rec.summary} as="p" className="rec-sum" />
              <TranslationNote r={rec} showEn={showEn} setShowEn={setShowEn} />
            </header>
            <div className="rec-grid">
              <div className="rec-main">
                {pick(rec.who, lang).text && <section><h2>{t("rec.who")}</h2><Txt v={rec.who} as="p" /></section>}
                {steps && steps.items.length > 0 && (
                  <section><h2>{t("rec.steps")}</h2>
                    <ol className="rp-line" lang={steps.lang} dir={dirOf(steps.lang)}>
                      {steps.items.map((s, i) => <li key={i}><span className="rp-dot" aria-hidden="true">{(i + 1).toLocaleString(pageLang)}</span><span className="rp-txt">{s}</span></li>)}
                    </ol>
                  </section>
                )}
                <section><h2>{t("rec.carry")}</h2><CarryList r={rec} idPrefix="rec" /></section>
                {pick(rec.caveat, lang).text && <section className="caveat-box"><h2>{t("rec.caveat")}</h2><Txt v={rec.caveat} as="p" className="caveat" /></section>}
                {(rec.contact?.phone || rec.contact?.url) && (
                  <section className="rp-call"><h2>{t("rec.contact")}</h2>
                    {rec.contact?.phone && <PhoneBig phone={rec.contact.phone} />}
                    {rec.contact?.url && <p><a href={rec.contact.url} target="_blank" rel="noreferrer noopener" className="link-strong">{t("rec.website")}</a></p>}
                  </section>
                )}
              </div>
              <div className="rec-side">
                <section><h2>{t("rec.where")}</h2>
                  <p className="rp-place">{place}</p>
                  <p className="muted">{!rec.districts || rec.districts.includes("all") ? t("rec.districts.all") : rec.districts.join(", ")}</p>
                </section>
                <Checklist />
              </div>
            </div>
            {related.length > 0 && (
              <section className="rp-related"><h2>{t("rec.related")}</h2>
                <ul className="related">
                  {related.map((x) => <li key={x.id}><StopMark stop={x.stop} i={0} /><span className="rel-stop">{t("stop." + x.stop)}</span><Link to={"/record/" + x.id}><Txt v={x.title} /></Link></li>)}
                </ul>
              </section>
            )}
            <div className="rp-end">
              <p className="muted small">{t("rec.summary.note")}</p>
              <Feedback recordId={rec.id} queryId={null} />
              <button type="button" className="btn-plain print-btn" onClick={() => window.print()}>{t("rec.print")}</button>
            </div>
            <Notice />
          </article>
          </ShowEnglish.Provider>
        )}
      </div>
    </div>
  );
}
