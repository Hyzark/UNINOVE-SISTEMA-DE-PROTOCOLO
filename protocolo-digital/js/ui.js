import { escapeHtml, formatDate } from "./api.js";

export function statusClass(value = "") {
  const status = value.toLocaleLowerCase("pt-BR");
  if (status.includes("aguardando assinatura")) return "status-awaiting-signature";
  if (status === "assinado") return "status-signed";
  if (status.includes("em análise") || status.includes("em analise")) return "status-analysis";
  if (status.includes("aguardando solicitação") || status.includes("aguardando solicitacao")) return "status-waiting";
  if (status.includes("em andamento")) return "status-in-progress";
  if (status.includes("tramitado")) return "status-transferred";
  if (status.includes("conclu")) return "status-done";
  if (status.includes("sobrest")) return "status-suspended";
  if (status.includes("pend")) return "status-pending";
  return "status-progress";
}

export function renderTableRows(list, selectedMesaId = null) {
  if (!list.length) return '<tr><td colspan="6"><div class="empty-state">Nenhum processo encontrado.</div></td></tr>';
  return list.map(p => { const podeAlterar = selectedMesaId !== null && Number(p.mesa_id) === Number(selectedMesaId); return `<tr data-process-row data-process-id="${Number(p.id)}" data-markers="${(p.marcadores || []).map(m => Number(m.id)).join(",")}">
    <td class="process-select-cell"><input class="process-row-select" type="checkbox" value="${Number(p.id)}" ${podeAlterar ? "" : "disabled"} aria-label="Selecionar processo ${escapeHtml(p.numero)}${podeAlterar ? "" : " (somente consulta)"}"></td>
    <td><button type="button" class="link-button" data-open-process="${Number(p.id)}">${escapeHtml(p.numero)}</button></td>
    <td>${escapeHtml(p.assunto)}</td><td>${formatDate(p.atualizado_em)}</td>
    <td><span class="status-badge ${statusClass(p.situacao)}">${escapeHtml(p.situacao || "—")}</span></td><td class="process-marker-cell">${(p.marcadores || []).map(m => `<span class="process-marker-icon" title="${escapeHtml(m.nome)}" aria-label="${escapeHtml(m.nome)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="${escapeHtml(m.cor)}" fill-rule="evenodd" d="M2 2h10l10 10-10 10L2 12V2Zm4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></svg></span>`).join("")}</td>
  </tr>`; }).join("");
}
