import { useEffect, useState } from "react";

const KEY = "assura_theme";
const systemTheme = () => (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light");
export const currentTheme = () => document.documentElement.dataset.theme || systemTheme();

export function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem(KEY, t); } catch { /* private mode: the choice just is not remembered */ }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", t === "dark" ? "#0a1420" : "#0369a1");
  window.dispatchEvent(new Event("assura-theme"));
}

/** [theme, toggle]. Follows the system until the user picks one. */
export function useTheme() {
  const [theme, set] = useState(currentTheme);
  useEffect(() => {
    const sync = () => set(currentTheme());
    window.addEventListener("assura-theme", sync);
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    const follow = () => { try { if (!localStorage.getItem(KEY)) { document.documentElement.dataset.theme = systemTheme(); sync(); } } catch { /* ignore */ } };
    mq?.addEventListener?.("change", follow);
    return () => { window.removeEventListener("assura-theme", sync); mq?.removeEventListener?.("change", follow); };
  }, []);
  return [theme, () => setTheme(theme === "dark" ? "light" : "dark")];
}
