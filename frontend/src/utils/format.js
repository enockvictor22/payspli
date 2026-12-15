export function formatMoney(amountMinor, currency = "NGN") {
  const major = (Number(amountMinor) || 0) / 100;
  const formatted = major.toLocaleString("en-NG", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return currency === "NGN" ? `₦${formatted}` : `${currency} ${formatted}`;
}

export function toMinor(majorValue) {
  return Math.round(Number(majorValue) * 100);
}

export function formatDateTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-NG", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDate(value) {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-NG", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

const STATUS_LABELS = {
  success: "Successful",
  pending: "Pending",
  failed: "Failed",
  retrying: "Retrying",
  partial: "Partially successful",
  approved: "Verified",
  rejected: "Rejected",
  not_started: "Not started",
  in_review: "In review",
  requires_action: "Action required",
  active: "Active",
  inactive: "Inactive",
  recorded: "Recorded",
};

export function statusLabel(status) {
  return STATUS_LABELS[status] || status || "—";
}
