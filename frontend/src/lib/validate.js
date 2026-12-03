import { t } from "./i18n";
// Client-side input checks. The server repeats every one of them (never trust the browser); these just give
// immediate, specific feedback. Messages mirror backend/app/auth.py.
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

export const validateEmail = (raw) => {
  const s = (raw || "").trim();
  if (!s) return t("Enter your email address");
  return EMAIL.test(s) && s.length <= 254 ? "" : t("Enter a valid email address, for example name@example.com");
};

/** Patients sign in with an email address or an Indian mobile number. Returns "" when valid. */
export const validateIdentifier = (raw) => {
  const s = (raw || "").trim();
  if (!s) return t("Enter your email address or mobile number");
  if (s.includes("@")) return EMAIL.test(s) && s.length <= 254 ? "" : t("Enter a valid email address, for example name@example.com");
  let d = s.replace(/[\s\-()]/g, "");
  if (!/^\+?\d+$/.test(d)) return t("Enter a valid email address or a 10-digit mobile number");
  d = d.replace(/^\+/, "");
  if (d.length === 12 && d.startsWith("91")) d = d.slice(2);
  else if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  return /^[6-9]\d{9}$/.test(d) ? "" : t("Enter a valid 10-digit mobile number (it starts with 6, 7, 8 or 9)");
};

export const validatePassword = (p) => (!p ? t("Enter your password") : p.length > 128 ? t("Password is too long") : "");
