import { api, jsonOptions, escapeHtml, formatDate, showToast } from "../api.js";

let markers = [];
let history = [];
let root;
const byId = id => markers.find(marker => marker.id === Number(id));

export async function init(page) {
  root = page;
  [markers, history] = await Promise.all([api("/marcadores"), api("/marcadores/historico")]);
  root.querySelector("#new-marker").addEventListener("click", () => openForm());
  root.querySelector("#marker-close").addEventListener("click", closeForm);
  root.querySelector("#marker-cancel").addEventListener("click", closeForm);
  root.querySelector("#marker-search").addEventListener("input", render);
  root.querySelector("#marker-list").addEventListener("click", event => {
    const edit = event.target.closest("[data-edit]");
    const remove = event.target.closest("[data-delete]");
    if (edit) openForm(byId(edit.dataset.edit));
    if (remove) deleteMarker(Number(remove.dataset.delete));
  });
  root.querySelector("#marker-form").addEventListener("submit", save);
  render();
  renderHistory();
}

function render() {
  const term = root.querySelector("#marker-search").value.trim().toLocaleLowerCase("pt-BR");
  root.querySelector("#marker-list").innerHTML = markers.filter(m => m.nome.toLocaleLowerCase("pt-BR").includes(term)).map(m =>
    `<div class="marker-item"><span class="marker-icon-preview" style="color:${m.cor}" title="${escapeHtml(m.nome)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M2 2h10l10 10-10 10L2 12V2Zm4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></svg></span><strong>${escapeHtml(m.nome)}</strong><div class="marker-actions"><button class="mini-button" type="button" data-edit="${m.id}" aria-label="Editar ${escapeHtml(m.nome)}">✎</button><button class="mini-button" type="button" data-delete="${m.id}" aria-label="Excluir ${escapeHtml(m.nome)}">×</button></div></div>`
  ).join("") || '<p class="marker-empty">Nenhum marcador cadastrado.</p>';
}

function renderHistory() {
  root.querySelector("#marker-history-body").innerHTML = history.length
    ? history.map(event => `<tr><td>${escapeHtml(formatDate(event.criado_em))}</td><td>${escapeHtml(event.usuario)}</td><td>${escapeHtml(event.acao)}</td><td>${escapeHtml(event.descricao)}</td><td>${escapeHtml(event.processo || "—")}</td></tr>`).join("")
    : '<tr><td colspan="5"><div class="empty-state">Nenhuma alteração de marcador registrada.</div></td></tr>';
}

async function reloadData() {
  [markers, history] = await Promise.all([api("/marcadores"), api("/marcadores/historico")]);
  render();
  renderHistory();
}

function openForm(marker = null) {
  const form = root.querySelector("#marker-form");
  form.reset();
  root.querySelector("#marker-edit-id").value = marker?.id || "";
  root.querySelector("#marker-name").value = marker?.nome || "";
  root.querySelector("#marker-color").value = marker?.cor || "#e05252";
  root.querySelector("#marker-description").value = marker?.descricao || "";
  root.querySelector("#marker-modal-title").textContent = marker ? "Editar marcador" : "Novo marcador";
  root.querySelector("#marker-modal").hidden = false;
}
function closeForm() { root.querySelector("#marker-modal").hidden = true; }

async function save(event) {
  event.preventDefault();
  const id = root.querySelector("#marker-edit-id").value;
  const values = { nome: root.querySelector("#marker-name").value.trim(), icone: "🏷", cor: root.querySelector("#marker-color").value, descricao: root.querySelector("#marker-description").value.trim() };
  try {
    await api(id ? `/marcadores/${id}` : "/marcadores", jsonOptions(id ? "PUT" : "POST", values));
    await reloadData(); closeForm(); showToast(id ? "Marcador atualizado." : "Marcador criado.");
  } catch (error) { showToast(error.message); }
}

async function deleteMarker(id) {
  const marker = byId(id);
  if (!marker || !confirm(`Excluir “${marker.nome}” e removê-lo dos processos?`)) return;
  try {
    await api(`/marcadores/${id}`, { method: "DELETE" });
    await reloadData(); showToast("Marcador excluído.");
  } catch (error) { showToast(error.message); }
}
