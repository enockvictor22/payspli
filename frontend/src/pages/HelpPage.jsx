import { LifeBuoy, Mail, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/common";

const FAQS = [
  {
    q: "Why can't I pay a beneficiary yet?",
    a: "Disbursements require completed identity verification (KYC). Wallet allocations work unverified; add a beneficiary payout only after your status shows Verified.",
  },
  {
    q: "How is my salary split calculated?",
    a: "Fixed rules pay their amount; percentage rules take that share of gross income, rounded down to the nearest kobo. Rules run in priority order, and anything unallocated stays in your available balance.",
  },
  {
    q: "What happens if a transfer fails?",
    a: "That allocation is marked failed and its funds stay in your available balance — money is never silently redirected. You can retry it from the execution after checking provider status.",
  },
  {
    q: "Is real money moving?",
    a: "No. PaySplit runs in provider sandbox mode only — no real funds move, and simulated income is always labeled as such.",
  },
];

export default function HelpPage() {
  return (
    <div>
      <PageHeader title="Help & Support" subtitle="Answers to common questions about your splits, verification and money." />
      <div className="grid gap-4 md:grid-cols-2">
        <section className="card">
          <h2 className="flex items-center gap-2 font-semibold text-ink">
            <LifeBuoy className="h-5 w-5 text-accent" aria-hidden="true" /> Frequently asked questions
          </h2>
          <dl className="mt-4 space-y-4">
            {FAQS.map((item) => (
              <div key={item.q}>
                <dt className="text-sm font-semibold text-neutral-800">{item.q}</dt>
                <dd className="mt-1 text-sm leading-relaxed text-neutral-600">{item.a}</dd>
              </div>
            ))}
          </dl>
        </section>
        <div className="space-y-4">
          <section className="card">
            <h2 className="flex items-center gap-2 font-semibold text-ink">
              <Mail className="h-5 w-5 text-accent" aria-hidden="true" /> Contact support
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-neutral-600">
              Email <span className="font-medium text-neutral-800">support@paysplit.example</span> with your
              account email and the transaction reference from your history — never send passwords,
              full account numbers or identity documents by email.
            </p>
          </section>
          <section className="card">
            <h2 className="flex items-center gap-2 font-semibold text-ink">
              <ShieldCheck className="h-5 w-5 text-accent" aria-hidden="true" /> Security quick checks
            </h2>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed text-neutral-600">
              <li>Review active sessions in <Link className="text-accent hover:underline" to="/settings">Settings</Link> and revoke anything you don't recognise.</li>
              <li>We never ask for your password or full bank details by email.</li>
              <li>Download your data export anytime from Settings.</li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
