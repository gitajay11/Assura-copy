// What the voice says, in the order the walkthrough runs. Acronyms are spaced so the voice reads them letter by letter.
// Each id is used by record_demo.mjs as: await say("id"). Edit the text, then run make_demo.ps1 to regenerate the audio.
export const N = {
  title: "Welcome to Assura, an A I copilot for cashless health insurance claims. The A I reads documents and recommends. Deterministic rules make the decisions. And a human reviewer always has the final say. Everything in this demo uses synthetic data.",
  part1: "Part one covers the four mandatory requirements. One: extract key fields from a claim packet. Two: check coverage against the policy, citing the exact clause. Three: flag missing documents and billing anomalies. And four: a claim status view with owner, pending action and delay reason, plus a reviewer screen to approve, query or reject.",

  // ---- requirement 1
  r1_login: "Requirement one: extraction. A hospital, Sunrise Multispeciality, signs in to its own portal. Every hospital has its own login, and sees only its own claims.",
  r1_form: "To raise a claim, the hospital picks the insurance provider and types the policy number. The policy is verified live against that provider, and nothing can be uploaded until it checks out.",
  r1_upload: "Now the packet itself: the bill, discharge summary, pre-authorisation form, patient I D, a photographed handwritten prescription, a lab report, and the policy schedule. Seven documents, in mixed formats.",
  r1_processed: "The claim is read automatically. Each document is classified, an L L M extracts the fields, and every value is checked against the source text before it is trusted.",
  r1_console: "Now the insurer's reviewer signs in to the provider's console. A provider sees only the claims it insures.",
  r1_rec: "This is the reviewer screen. The A I recommends approval, with its confidence and a risk score, and explains why. It never decides.",
  r1_fields: "Here are the key fields extracted from the packet, each with its own confidence score. Green means high confidence. The policy number, read from the policy schedule, agrees with the claim.",
  r1_lines: "Every bill line is extracted and categorised. The handwritten prescription and the lab report were read as well, and they support the medical necessity check.",

  // ---- requirement 2
  r2_hosp: "Requirement two: coverage checks that cite the exact clause. Another hospital, Lotus Care, raises a claim with a private room at eight thousand rupees a day.",
  r2_rec: "The recommendation is partial payment: sixty-five thousand and sixty-seven rupees payable, out of one lakh two thousand six hundred and thirty claimed.",
  r2_breakdown: "The payable breakdown lists every deduction with its policy clause. Non-payable items under clause eight point one, the room rent above the cap, and the proportionate deductions that follow.",
  r2_rules: "Twelve policy rules run on every claim. Failing rules come first, each with plain-language evidence and the clause it comes from.",
  r2_c51: "Clause five point one, quoted straight from the policy document: room rent is capped at one percent of the sum insured per day.",
  r2_c52: "And clause five point two: other charges that depend on the room category are reduced in proportion. The rules engine applies these clauses, not the L L M.",

  // ---- requirement 3
  r3_hosp: "Requirement three: missing documents and billing anomalies. MedPlus City Hospital submits a claim, but forgets the discharge summary.",
  r3_stops: "The completeness check stops the claim straight away and asks the hospital for the missing document, naming it. The hospital is also sent a message.",
  r3_resume: "The hospital uploads the discharge summary, and the claim resumes by itself.",
  r3_flag: "Now the reviewer sees a billing anomaly. One drug on the bill, Meropenem, is not on the prescription the hospital submitted.",
  r3_dup: "Another claim shows duplicate billing: the same lab test and the same drug are billed twice.",
  r3_dup2: "The duplicates are deducted under clause eight point two, and itemised in the payable breakdown.",

  // ---- requirement 4
  r4_list: "Requirement four: the claim status view. The console lists every claim with its status, the current owner, and the pending action.",
  r4_delay: "This claim is overdue. The delay reason says exactly who is holding it and why: the hospital still has to upload documents.",
  r4_patient: "The patient sees the same journey in their own portal, in plain language, including that the claim is taking longer than usual.",
  r4_patient2: "The tracker shows where the claim is, and who it is waiting on.",
  r4_hosp: "The hospital sees the same delay reason, plus an action card telling it exactly which documents to upload.",
  r4_approve: "Now the reviewer screen. First, approval: the A I's partial payment is accepted by the human.",
  r4_risk: "This claim's risk score is sixty percent, which is above forty. So the system stops and asks: the risk is high, are you sure? It shows the reasons, and nothing is approved until the reviewer confirms.",
  r4_approved: "Approved. Every decision goes to the audit trail with who made it, including this confirmation.",
  r4_query: "Second, query. A seven-night stay for gallbladder surgery, with no documented reason. The reviewer asks the hospital rather than deciding.",
  r4_query2: "The query goes to the hospital, and the owner of the claim changes to Hospital.",
  r4_reject: "Third, reject. Diabetic ketoacidosis inside the thirty-six month waiting period for pre-existing conditions. The A I flagged it, and the human confirms.",
  r4_note: "The reviewer can add a plain-words explanation for the patient. It appears in both the patient and the hospital portals.",

  // ---- part 2
  part2: "Part two: the complete workflow, in every scenario.",
  w1_settle: "Workflow one: from approval to settlement. After approval, the insurer releases the settlement, and the claim journey is complete.",
  w1_hosp: "The hospital then sees what the insurer pays, what to collect from the patient, and why each charge was reduced.",
  w2: "Workflow two: the hospital answers the reviewer's query by uploading the supporting document. The claim is re-reviewed automatically and returns to the reviewer's queue. Nothing is lost between the two parties.",
  w3_form: "Workflow three: pre-authorization, before admission. The hospital chooses pre-authorization. Only the pre-auth form and the patient I D are mandatory. A prescription and lab report help show medical necessity.",
  w3_rev: "The same coverage rules run against the estimated cost, and the result is a cashless limit instead of a payment: eighty-six thousand rupees.",
  w3_auth: "Authorized. A pre-authorization has no settlement stage. The hospital raises the discharge claim after treatment.",
  w4_patient: "Workflow four: a rejection, explained. The patient's dashboard groups claims as active, completed and rejected.",
  w4_reason: "Here is why it was rejected: the reviewer's own note, the rule that applied, and the exact policy clause.",
  w4_docs: "And every document the hospital submitted, which the patient can open.",
  w4_hosp: "The hospital sees the same reasons, so it can tell the patient, or resubmit.",
  w5_intro: "Workflow five: the fraud, billing and clinical checks.",
  w5_manoj: "Inflated billing: pharmacy items priced far above the benchmark.",
  w5_arjun: "An out-of-network hospital is routed to reimbursement, not rejected, under clause six point one.",
  w5_imran: "A document mismatch: the policy schedule shows a different sum insured from the insurer's own record.",
  w5_farah: "Length of stay is checked against a clinical guideline table. A vague explanation is flagged for the human.",
  w5_neha: "Medical necessity: the clinical notes never show why surgery was needed. This is checked against guideline L O S zero zero one.",
  w5_rajesh: "A mismatch: the bill and the discharge summary name different patients and ages.",
  w5_deepak: "A scanned, rotated, noisy bill is read by the vision model, but its confidence is capped, so a human always checks it.",

  w6_intro: "Workflow six: one patient, two insurers. Anita Deshmukh has a second policy, with Jeevan Care. Two hospitals have raised claims under it: one clean, and one flagged.",
  w6_clean: "The Sunrise claim is clean. Every rule passes, all seven documents agree, and the risk is eleven percent. It is good to go.",
  w6_approve: "Approving it needs no extra step.",
  w6_red: "The Lotus claim lights up red: a seven-night stay with no reason, a duplicate lab line, and three inflated drug prices. The risk is eighty percent.",
  w6_red2: "Approving this one would trigger the high-risk confirmation. The reviewer would normally query the hospital first. Going back leaves the claim untouched.",

  w7_anita: "Workflow seven: the patient portal. Anita has two policies, one with each insurer, and all her claims in one place.",
  w7_est: "Before the reviewer decides, she sees a clearly labelled estimate of what the insurer will pay and what she will pay.",
  w7_suresh: "A completed claim shows as approved and settled, with the co-pay explained.",
  w7_track: "Anyone can also track a claim without signing in, using the policy number and date of birth.",

  end: "That is Assura. Extraction, coverage with clauses, anomaly flags, a claim tracker with owner and delay reason, reviewer control, pre-authorization, medical necessity, and a full audit trail. The A I recommends. A human decides.",
};
