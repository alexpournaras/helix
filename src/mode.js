import { useCallback, useEffect, useState } from "react";

// Simple view (default) for a person researching their own problem; Advanced view is the full research workbench.
// Kept in this browser only.
const KEY = "helix.view";
const EVENT = "helix-view";

export function getView() {
  try { return localStorage.getItem(KEY) === "advanced" ? "advanced" : "simple"; } catch { return "simple"; }
}

export function useView() {
  const [view, setState] = useState(getView);
  useEffect(() => {
    const on = () => setState(getView());
    window.addEventListener(EVENT, on);
    window.addEventListener("storage", on);
    return () => { window.removeEventListener(EVENT, on); window.removeEventListener("storage", on); };
  }, []);
  const setView = useCallback((v) => {
    try { localStorage.setItem(KEY, v); } catch { /* private mode: this tab only */ }
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return [view, setView];
}

// The pages the simple view covers; everything else (literature, integrations, settings…) stays advanced.
export function isSimplePath(path) {
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "") || "/";
  return clean === "/" || clean === "/investigations" || clean === "/investigations/new" || /^\/investigations\/\d+$/.test(clean);
}
