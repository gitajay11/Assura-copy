import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { t } from "../lib/i18n";
import { PORTALS } from "./PortalMark";

// Which portal a page belongs to, from its address (the shared tracker and landing pages count as Assura itself).
const portalOf = (path) => (path.startsWith("/hospital") ? "hospital" : path.startsWith("/patient") ? "patient" : path.startsWith("/console") || path.startsWith("/claims") ? "insurer" : "assura");
const TITLE = { assura: () => "Assura", hospital: () => `${t("Hospital portal")} · Assura`, patient: () => `${t("Patient portal")} · Assura`, insurer: () => `${t("Insurer console")} · Assura` };

/** Sets the browser tab's favicon, title and colour to match the portal being used. Renders nothing. */
export default function PortalMeta() {
  const { pathname } = useLocation();
  const key = portalOf(pathname);
  useEffect(() => {
    const p = PORTALS[key];
    let link = document.querySelector('link[rel="icon"]');
    if (!link) { link = document.createElement("link"); link.rel = "icon"; document.head.appendChild(link); }
    link.type = "image/svg+xml";
    link.href = p.favicon;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", p.color);
    document.title = TITLE[key]();
  }, [key]);
  return null;
}
