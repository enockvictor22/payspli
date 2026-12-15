import { statusLabel } from "../utils/format";

const BADGE_STYLES = {
  success: "bg-green-100 text-green-800",
  approved: "bg-green-100 text-green-800",
  active: "bg-green-100 text-green-800",
  pending: "bg-amber-100 text-amber-800",
  retrying: "bg-amber-100 text-amber-800",
  in_review: "bg-amber-100 text-amber-800",
  requires_action: "bg-amber-100 text-amber-800",
  partial: "bg-amber-100 text-amber-800",
  failed: "bg-red-100 text-red-800",
  rejected: "bg-red-100 text-red-800",
  not_started: "bg-neutral-200 text-neutral-700",
  inactive: "bg-neutral-200 text-neutral-700",
  recorded: "bg-blue-100 text-blue-800",
};

const DOT_STYLES = {
  success: "bg-green-500",
  approved: "bg-green-500",
  active: "bg-green-500",
  pending: "bg-amber-500",
  retrying: "bg-amber-500",
  in_review: "bg-amber-500",
  requires_action: "bg-amber-500",
  partial: "bg-amber-500",
  failed: "bg-red-500",
  rejected: "bg-red-500",
  not_started: "bg-neutral-400",
  inactive: "bg-neutral-400",
  recorded: "bg-blue-500",
};

export function StatusBadge({ status }) {
  const style = BADGE_STYLES[status] || "bg-neutral-200 text-neutral-700";
  const dot = DOT_STYLES[status] || "bg-neutral-400";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${style}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} aria-hidden="true" />
      {statusLabel(status)}
    </span>
  );
}

const CHART_COLORS = ["#16A34A", "#0B1F3A", "#D97706", "#2563EB", "#7C3AED", "#DB2777", "#0891B2", "#65A30D"];

export function AllocationDonut({ allocations, remainingMinor, totalMinor }) {
  if (!allocations?.length || !totalMinor) return null;
  let start = 0;
  const segments = allocations.map((a, i) => {
    const pct = (a.amount_minor / totalMinor) * 100;
    const segment = `${CHART_COLORS[i % CHART_COLORS.length]} ${start.toFixed(2)}% ${(start + pct).toFixed(2)}%`;
    start += pct;
    return segment;
  });
  if (remainingMinor > 0) {
    const pct = (remainingMinor / totalMinor) * 100;
    segments.push(`#E5E7EB ${start.toFixed(2)}% ${(start + pct).toFixed(2)}%`);
  }
  return (
    <div className="flex flex-wrap items-center gap-5">
      <div
        className="relative h-36 w-36 shrink-0 rounded-full"
        style={{ background: `conic-gradient(${segments.join(", ")})` }}
        role="img"
        aria-label="Allocation breakdown chart"
      >
        <div className="absolute inset-[18%] flex items-center justify-center rounded-full bg-white text-center shadow-inner">
          <span className="px-2 text-[11px] font-semibold uppercase tracking-wide text-neutral-500">
            Allocated
            <span className="block text-sm normal-case tracking-normal text-ink">
              {Math.round(((totalMinor - remainingMinor) / totalMinor) * 100)}%
            </span>
          </span>
        </div>
      </div>
      <ul className="min-w-44 flex-1 space-y-1.5 text-sm">
        {allocations.map((a, i) => (
          <li key={a.rule_id} className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} />
            <span className="text-neutral-700">{a.label}</span>
          </li>
        ))}
        {remainingMinor > 0 ? (
          <li className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full bg-neutral-200" />
            <span className="text-neutral-700">Remainder (available)</span>
          </li>
        ) : null}
      </ul>
    </div>
  );
}

export function Loading({ message = "Loading…" }) {
  return <p className="py-10 text-center text-sm text-neutral-500" role="status">{message}</p>;
}

export function ErrorBox({ error }) {
  if (!error) return null;
  const message = typeof error === "string" ? error : error.message || "Something went wrong.";
  return (
    <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
      {message}
    </p>
  );
}

export function EmptyState({ message }) {
  return (
    <div className="rounded-lg border border-dashed border-neutral-300 px-4 py-8 text-center text-sm text-neutral-500">
      {message}
    </div>
  );
}

export function Field({ label, children, htmlFor }) {
  return (
    <label className="block text-sm font-medium text-neutral-700" htmlFor={htmlFor}>
      {label}
      <span className="mt-1 block">{children}</span>
    </label>
  );
}

export function PageHeader({ title, subtitle, action }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-[28px] font-bold tracking-tight text-ink">{title}</h1>
        {subtitle ? <p className="mt-1 max-w-2xl text-sm leading-relaxed text-neutral-600">{subtitle}</p> : null}
      </div>
      {action}
    </div>
  );
}
