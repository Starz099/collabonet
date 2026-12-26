// Creator-side deal room rules that do not need React: what a button may do and what the API is sent.

// Work sent again after a change request is a resubmission and has its own permission.
export const canSubmitItem = (can, item) => !!(item.status === "changes_requested" ? can.work_resubmit : can.work_submit);
export const submitLabel = (item, count) => `${item.status === "changes_requested" ? "Resubmit" : "Submit"} ${count} file${count === 1 ? "" : "s"} for review`;

// A field value typed in the request form: JSON when it parses (numbers, true, "text"), otherwise plain text.
export function parseValue(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return raw; }
}

// Body for POST /contracts/{version}/request-changes. Rows without a field name are dropped.
export function changeRequestBody(summary, rows) {
  return {
    summary: String(summary || "").trim(),
    items: rows.filter((r) => String(r.field_path || "").trim()).map((r) => ({
      field_path: r.field_path.trim(), proposed_value: parseValue(r.proposed_value), comment: String(r.comment || "").trim() || null,
    })),
  };
}

// One line about a manager's delegated signing cap, from GET /deals/{id}/room/creator-context.
export function signingLine(context) {
  if (!context || context.role !== "manager") return null;
  const { enabled, cap, currency } = context.delegated_signing;
  if (context.ask_me_first) return "Ask me first is on: the creator signs.";
  if (!enabled) return "Delegated signing is off for you.";
  return `You may sign contracts up to ${currency} ${Number(cap).toLocaleString()}.`;
}

export const earningsQuery = ({ status, dealId, offset, limit } = {}) => {
  const q = new URLSearchParams();
  if (status) q.set("status", status);
  if (dealId) q.set("deal_id", dealId);
  if (offset) q.set("offset", String(offset));
  if (limit) q.set("limit", String(limit));
  const text = q.toString();
  return text ? `?${text}` : "";
};

export const totalsLine = (totals) => (totals || []).map((t) => `${t.currency} ${Number(t.paid).toLocaleString()} paid, ${Number(t.upcoming).toLocaleString()} coming`).join("; ") || "No money released yet";
