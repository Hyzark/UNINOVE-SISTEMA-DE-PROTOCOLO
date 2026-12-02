import { escapeHtml, formatDate } from "./api.js";
import { PROCESS_STATUS } from "./process-status.js";

export function statusClass(value = "") {
  const status = value.toLocaleLowerCase("pt-BR");
  if (status.includes(PROCESS_STATUS.AWAITING_SIGNATURE.toLocaleLowerCase("pt-BR"))) return "status-awaiting-signature";
  if (status === PROCESS_STATUS.SIGNED.toLocaleLowerCase("pt-BR")) return "status-signed";
  if (status.includes(PROCESS_STATUS.ANALYSIS.toLocaleLowerCase("pt-BR")) || status.includes("em analise")) return "status-analysis";
  if (status.includes(PROCESS_STATUS.WAITING_REQUEST.toLocaleLowerCase("pt-BR")) || status.includes("aguardando solicitacao")) return "status-waiting";
  if (status.includes(PROCESS_STATUS.IN_PROGRESS.toLocaleLowerCase("pt-BR"))) return "status-in-progress";
  if (status.includes(PROCESS_STATUS.TRANSFERRED.toLocaleLowerCase("pt-BR"))) return "status-transferred";
  if (status.includes(PROCESS_STATUS.COMPLETED.toLocaleLowerCase("pt-BR"))) return "status-done";
  if (status.includes(PROCESS_STATUS.SUSPENDED.toLocaleLowerCase("pt-BR"))) return "status-suspended";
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
