import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlarmClock, Bell, CheckCircle2, FileSearch, Hourglass, Inbox, Scale, Wallet, XCircle } from "lucide-react";
import { api, auth, insurerAuth, patientAuth } from "../lib/api";
import { cn, timeAgo } from "../lib/utils";
import { t } from "../lib/i18n";

const SESSION = { insurer: insurerAuth, hospital: auth, patient: patientAuth };
const PATH = { insurer: "/claims/", hospital: "/hospital/claims/", patient: "/patient/claims/" };
const NEUTRAL = "bg-sky-50 text-sky-700", GOOD = "bg-emerald-50 text-emerald-700", BAD = "bg-red-50 text-red-700", WARN = "bg-amber-50 text-amber-800";
const ICON = {
  DOCS_CHECK: [FileSearch, NEUTRAL], AWAITING_HOSPITAL: [Hourglass, WARN], REVIEWER_QUEUE: [Inbox, NEUTRAL], APPROVED: [CheckCircle2, GOOD],
  REJECTED: [XCircle, BAD], SETTLEMENT: [Wallet, GOOD], APPEAL: [Scale, WARN], LATE: [AlarmClock, BAD],
};
const TEXT = {
  insurer: { REVIEWER_QUEUE: "Ready for your decision", APPEAL: "The patient appealed the rejection", LATE: "The time limit has passed" },
  hospital: { AWAITING_HOSPITAL: "The insurer needs something from you", APPROVED: "Approved", REJECTED: "Rejected", SETTLEMENT: "Payment released" },
  patient: {
    DOCS_CHECK: "We are checking the documents", AWAITING_HOSPITAL: "Waiting for the hospital to reply", REVIEWER_QUEUE: "With an insurance reviewer", APPEAL: "Your appeal was sent",
    APPROVED: "Approved", REJECTED: "Not approved", SETTLEMENT: "Payment sent to the hospital",
  },
};

/** The bell in a portal's top bar: the latest changes on this account's claims, with a count of those not seen yet in this browser. */
export default function NotificationBell({ role }) {
  const key = `assura_seen_${role}_${SESSION[role].get()?.login_id || SESSION[role].get()?.name || ""}`;
  const [items, setItems] = useState(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(() => { try { return Number(localStorage.getItem(key)) || 0; } catch { return 0; } });
  const [mark, setMark] = useState(seen);        // what counted as new when the list was opened: stays highlighted while it is open
  const root = useRef(null);
  const button = useRef(null);

  const load = useCallback(() => api.notifications(role).then((x) => { setItems(x); setFailed(false); }).catch(() => setFailed(true)), [role]);
  useEffect(() => {
    load();
    const i = setInterval(() => { if (!document.hidden) load(); }, 30000);
    return () => clearInterval(i);
  }, [load]);
  useEffect(() => {
    if (!open) return;
    const away = (e) => { if (!root.current?.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  const at = (x) => new Date(x.ts).getTime();
  const fresh = (items || []).filter((x) => at(x) > seen).length;
  const toggle = () => {
    if (open) return setOpen(false);
    const now = Math.max(Date.now(), ...(items || []).map(at));      // a server clock slightly ahead must not leave items unread
    setMark(seen); setSeen(now); setOpen(true); load();
    try { localStorage.setItem(key, String(now)); } catch { /* not remembered */ }
  };

  return (
    <div ref={root} className="relative shrink-0">
      <button ref={button} type="button" onClick={toggle} aria-expanded={open} aria-controls="notifications" title={t("Notifications")}
        aria-label={fresh ? t("Notifications, {n} new", { n: fresh }) : t("Notifications")}
        className="relative flex h-10 w-10 items-center justify-center rounded-lg text-slate-600 transition hover:bg-slate-100 hover:text-slate-900">
        <Bell size={18} aria-hidden="true" />
        {fresh > 0 && <span aria-hidden="true" className="tabular absolute right-0.5 top-0.5 flex h-[1.125rem] min-w-[1.125rem] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold leading-none text-white">{fresh > 9 ? "9+" : fresh}</span>}
      </button>
      {open && (
        <section id="notifications" aria-label={t("Notifications")} className="fixed inset-x-3 top-[4.75rem] z-50 animate-[langpop_.14s_ease-out] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-96">
          <h2 className="border-b border-slate-100 px-4 py-2.5 text-sm font-semibold text-slate-900">{t("Notifications")}</h2>
          {!items?.length ? (
            <p className="px-4 py-8 text-center text-sm text-slate-600">{failed ? t("Could not load the notifications.") : items ? t("Nothing yet. Changes to your claims will show here.") : t("Loading...")}</p>
          ) : (
            <ul className="max-h-[min(26rem,65vh)] divide-y divide-slate-100 overflow-y-auto overscroll-contain">
              {items.map((x) => {
                const [Icon, tone] = ICON[x.code] || ICON.REVIEWER_QUEUE;
                return (
                  <li key={x.id}>
                    <Link to={PATH[role] + x.claim_id} onClick={() => setOpen(false)} className={cn("flex items-start gap-3 px-4 py-3 transition hover:bg-slate-50", at(x) > mark && "bg-sky-50/60")}>
                      <span className={cn("mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full", tone)}><Icon size={16} aria-hidden="true" /></span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-medium text-slate-900">{t(TEXT[role][x.code] || x.code)}</span>
                        <span className="block truncate text-xs text-slate-600">{x.claim_type === "preauth" ? t("Pre-authorization") : t("Claim")} #{x.claim_id}{x.patient ? ` · ${x.patient}` : ""}</span>
                        <span className="block text-xs text-slate-500">{timeAgo(x.ts)}</span>
                      </span>
                      {at(x) > mark && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-sky-600"><span className="sr-only">{t("New")}</span></span>}
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
