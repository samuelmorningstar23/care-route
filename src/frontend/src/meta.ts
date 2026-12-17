import { useEffect, useState } from "react";
import { api, normaliseMeta, type Meta } from "./lib";

let cache: Meta | null = null;
let pending: Promise<Meta | null> | null = null;

export function loadMeta(): Promise<Meta | null> {
  if (cache) return Promise.resolve(cache);
  if (!pending) {
    pending = api.meta().then((r) => {
      pending = null;
      if (r.ok) { cache = normaliseMeta(r.data); return cache; }
      return null;
    });
  }
  return pending;
}

export function useMeta() {
  const [meta, setMeta] = useState<Meta | null>(cache);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    loadMeta().then((m) => { if (!live) return; if (m) setMeta(m); else setFailed(true); });
    return () => { live = false; };
  }, []);
  return { meta, failed };
}
