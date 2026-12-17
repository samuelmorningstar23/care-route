import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { pick, type SearchResp, type RouteItem } from "../lib";
import { useState } from "react";
import { dirOf } from "../lib";
import { CarryList, Feedback, PhoneBig, ShowEnglish, SourceLine, StopMark, TranslationNote, Txt } from "../components";

function Stop1({ item, queryId, stop, titles }: { item: RouteItem; queryId: string; stop: string; titles: Record<string, string> }) {
  const { t, lang: pageLang } = useI18n();
  const [showEn, setShowEn] = useState(false);
  const lang = showEn ? "en" : pageLang;
  const r = item.record;
  const gives = pick(r.gives, lang);
  return (
    <ShowEnglish.Provider value={showEn}>
    <article className="hit">
      {stop === "call" && r.contact?.phone ? <PhoneBig phone={r.contact.phone} /> : gives.text ? <p className="gives" lang={gives.lang} dir={dirOf(gives.lang)}><mark>{gives.text}</mark></p> : null}
      <h3 className="hit-title"><Link to={"/record/" + r.id}><Txt v={r.title} /></Link></h3>
      <Txt v={r.summary} as="p" className="hit-sum" />
      {stop === "carry" && <CarryList r={r} idPrefix={r.id} />}
      <Txt v={r.caveat} as="p" className="caveat" />
      {item.via === "linked" && item.linked_from && (
        <p className="linked">{t("res.linked", { title: titles[item.linked_from] || item.linked_from })}</p>
      )}
      <SourceLine r={r} />
      <TranslationNote r={r} showEn={showEn} setShowEn={setShowEn} />
      <div className="hit-foot">
        <Link to={"/record/" + r.id} className="link-strong">{t("res.details")}</Link>
        <Feedback recordId={r.id} queryId={queryId} />
      </div>
    </article>
    </ShowEnglish.Provider>
  );
}

export function RouteLine({ resp, filtersOn }: { resp: SearchResp; filtersOn: boolean }) {
  const { t, lang } = useI18n();
  const titles: Record<string, string> = {};
  for (const s of resp.route) for (const it of s.records) titles[it.id] = pick(it.record.title, lang).text;
  for (const h of resp.results) titles[h.id] = pick(h.record.title, lang).text;
  return (
    <ol className="route" aria-label={resp.need ? pick(resp.need.label, lang).text : undefined}>
      {resp.route.map((s, i) => (
        <li key={s.stop} id={"stop-" + s.stop} className={"stop stop-" + s.stop + (s.records.length ? "" : " is-empty")} style={{ ["--i" as any]: i }}>
          <div className="stop-head">
            <StopMark stop={s.stop} i={i} />
            <h2>{t("stop." + s.stop)}</h2>
          </div>
          <div className="stop-body">
            {s.records.length === 0 && <p className="muted">{filtersOn ? t("filter.none") : t("res.empty.stop")}</p>}
            {s.records.map((it) => <Stop1 key={it.id} item={it} queryId={resp.query_id} stop={s.stop} titles={titles} />)}
          </div>
        </li>
      ))}
    </ol>
  );
}
