import { Moon, Sun } from "lucide-react";
import { useTheme } from "../lib/theme";
import { t } from "../lib/i18n";
import { cn } from "../lib/utils";
import LanguageSwitcher from "./LanguageSwitcher";

/** The header's display controls: language picker and light / dark switch (real buttons with labels that say what they do). */
export default function ThemeToggle({ className }) {
  const [theme, toggle] = useTheme();
  const dark = theme === "dark";
  return (
    <>
      <LanguageSwitcher />
      <button type="button" onClick={toggle} aria-label={dark ? t("Switch to light theme") : t("Switch to dark theme")} title={dark ? t("Light theme") : t("Dark theme")}
        className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-600 transition hover:bg-slate-100 hover:text-slate-900", className)}>
        {dark ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
      </button>
    </>
  );
}
