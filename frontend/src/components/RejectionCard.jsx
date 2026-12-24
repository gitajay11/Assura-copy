import { AlertTriangle } from "lucide-react";
import { Card, CardBody, CardHeader } from "./ui/ui";
import { t, tx } from "../lib/i18n";

/**
 * Why a claim was rejected: the policy rules that applied (with the clause quoted) and the reviewer's optional
 * note. Shown to the patient and to the hospital; it never contains internal scores or the reviewer's audit reason.
 * `rej` = { reasons: [{title, detail, clause_id, clause_text}], reviewer_note }.
 */
export default function RejectionCard({ rej, audience = "patient", provider }) {
  const hospital = audience === "hospital";
  return (
    <Card className="border-red-200">
      <CardHeader title={hospital ? t("Why this claim was rejected") : t("Why your claim could not be approved")} className="bg-red-50/60" />
      <CardBody className="space-y-4">
        {rej.reviewer_note && (
          <div className="rounded-lg border-l-4 border-red-300 bg-red-50/50 px-4 py-3">
            <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-red-800">{t("A note from the insurer's reviewer")}</div>
            <p className="whitespace-pre-line text-sm text-slate-700">{rej.reviewer_note}</p>
          </div>
        )}
        {rej.reasons.length > 0 ? (
          <ul className="space-y-3">
            {rej.reasons.map((r, i) => (
              <li key={i} className="flex gap-3">
                <AlertTriangle size={18} className="mt-0.5 shrink-0 text-red-500" />
                <div className="min-w-0 text-sm">
                  <div className="font-semibold text-slate-800">{t(r.title)}</div>
                  <p className="text-slate-600">{tx(r.detail)}</p>
                  {r.clause_text && (
                    <details className="mt-1 text-xs text-slate-500">
                      <summary className="cursor-pointer text-teal-700 hover:underline">{t("Policy clause {clause_id}", { clause_id: r.clause_id })}</summary>
                      <blockquote className="mt-1 border-l-4 border-teal-200 bg-teal-50/50 px-3 py-2 italic">“{r.clause_text}”</blockquote>
                    </details>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : !rej.reviewer_note ? (
          <p className="text-sm text-slate-600">{t("The insurer reviewed this claim and could not approve it.")}</p>
        ) : null}
        <p className="border-t border-slate-100 pt-3 text-sm text-slate-600">
          {hospital
            ? t("If you believe the decision is wrong, you can send corrected or additional documents to {v0} and ask for the claim to be looked at again. Please also tell the patient the outcome.", { v0: provider || t("the insurer") })
            : t("If you think this is a mistake, talk to your hospital's insurance desk{v0}. They can resubmit documents or ask for the decision to be looked at again.", { v0: provider ? t(" or contact {provider}", { provider }) : "" })}
        </p>
      </CardBody>
    </Card>
  );
}
