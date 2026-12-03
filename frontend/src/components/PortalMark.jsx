import { Building2, HeartPulse, Landmark, ShieldCheck } from "lucide-react";
import { cn } from "../lib/utils";

/** One colour and icon per portal. The favicons in /public use the same icons and colours. */
export const PORTALS = {
  assura: { icon: ShieldCheck, favicon: "/favicon.svg", color: "#0369a1", badge: "from-sky-500 to-sky-700" },
  hospital: { icon: Building2, favicon: "/favicon-hospital.svg", color: "#0f766e", badge: "from-teal-500 to-teal-700" },
  patient: { icon: HeartPulse, favicon: "/favicon-patient.svg", color: "#be123c", badge: "from-rose-400 to-rose-700" },
  insurer: { icon: Landmark, favicon: "/favicon-insurer.svg", color: "#4338ca", badge: "from-indigo-400 to-indigo-700" },
};

/** The portal's icon in a small gradient badge (same look as its favicon). */
export default function PortalMark({ portal = "assura", size = 32, className }) {
  const Icon = PORTALS[portal].icon;
  return (
    <span aria-hidden="true" style={{ width: size, height: size }}
      className={cn("inline-flex shrink-0 items-center justify-center rounded-[26%] bg-gradient-to-br text-white shadow-sm", PORTALS[portal].badge, className)}>
      <Icon size={Math.round(size * 0.58)} strokeWidth={2} />
    </span>
  );
}
