// Printable exports. Opens a clean document and calls print, where the user picks "Save as PDF".
import { creatorById, fmtDate, inr } from "./data.js";
import { latest, milestones } from "./deal.js";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const stamp = (t) => new Date(t).toLocaleString("en-IN");

function openPrint(title, body) {
  const w = window.open("", "_blank", "width=900,height=1000");
  if (!w) return false;
  w.document.write(`<!doctype html><html><head><title>${esc(title)}</title><style>
    body{font:13px/1.55 system-ui,sans-serif;color:#111;margin:40px;max-width:760px}
    h1{font-size:20px;margin:0 0 4px}h2{font-size:14px;margin:28px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}
    table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #eee;padding:5px 8px;text-align:left;vertical-align:top}
    .m{color:#666;font-size:12px}</style></head><body>${body}</body></html>`);
  w.document.close();
  w.focus();
  setTimeout(() => w.print(), 300);
  return true;
}

export function exportChat(thread, title) {
  const rows = thread.messages.map((m) => `<tr><td class="m">${stamp(m.t)}</td><td>${esc(m.by)}<div class="m">${esc(m.label)}</div></td><td>${esc(m.text)}</td></tr>`).join("");
  return openPrint(`${title} chat`, `<h1>${esc(title)}</h1><p class="m">Chat transcript. Exported ${stamp(new Date())}</p><table>${rows}</table>`);
}

// Dispute evidence pack: contract, chat, and the times of connection and applications (design principle 14).
export function exportDealPack(state, deal) {
  const cr = creatorById(deal.creatorId);
  const v = latest(deal);
  const th = state.threads.find((t) => t.creatorId === deal.creatorId && !t.kind);
  const apps = state.applications.filter((a) => a.creatorId === deal.creatorId && a.briefId === deal.source.refId);
  const invs = state.invites.filter((i) => i.creatorId === deal.creatorId && i.refId === deal.source.refId);
  const sigs = [deal.contract.signatures.creator && `${deal.contract.signatures.creator.by} (${deal.contract.signatures.creator.capacity}) at ${stamp(deal.contract.signatures.creator.at)}`, ...deal.contract.signatures.brand.map((s) => `${s.by} (${s.capacity}) at ${stamp(s.at)}`)].filter(Boolean);
  const body = `
    <h1>${esc(deal.title)}</h1><p class="m">Deal ${esc(deal.number || deal.id)} · ${esc(deal.orgName)} (${esc(deal.branch)}) and ${esc(cr.name)} · Exported ${stamp(new Date())}</p>
    <h2>Connection and request history</h2>
    <table>${invs.map((i) => `<tr><td>Invite sent by ${esc(i.fromName)}</td><td>${stamp(i.sentAt)}</td><td>${esc(i.status)}</td></tr>`).join("")}${apps.map((a) => `<tr><td>Application sent</td><td>${stamp(a.at)}</td><td>${esc(a.status)}</td></tr>`).join("")}<tr><td>Deal opened from ${esc(deal.source.kind)} "${esc(deal.source.title)}"</td><td></td><td></td></tr></table>
    <h2>Contract, version ${v.v}</h2>
    <p>Total ${inr(v.total)} · ${v.rounds} revision rounds · Payee: ${esc(v.payee)}</p>
    <table>${v.deliverables.map((d) => `<tr><td>${esc(d.title)}</td><td>Due ${esc(d.due)}</td></tr>`).join("")}</table>
    <table>${milestones(deal).map((m) => `<tr><td>${esc(m.label)}</td><td>${inr(m.amount)}</td></tr>`).join("")}</table>
    <p class="m">Signatures: ${sigs.length ? sigs.map(esc).join("; ") : "none yet"}</p>
    <h2>Chat</h2><table>${(th?.messages || []).map((m) => `<tr><td class="m">${stamp(m.t)}</td><td>${esc(m.by)}</td><td>${esc(m.text)}</td></tr>`).join("")}</table>
    <h2>Activity</h2><table>${state.audit.filter((a) => a.dealId === deal.id).map((a) => `<tr><td class="m">${stamp(a.t)}</td><td>${esc(a.actor)} (${esc(a.role)}${a.onBehalfOf ? ", on behalf of " + esc(a.onBehalfOf) : ""})</td><td>${esc(a.text)}</td></tr>`).join("")}</table>`;
  return openPrint(`${deal.id} evidence pack`, body);
}
export { fmtDate };
