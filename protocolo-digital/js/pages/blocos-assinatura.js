import { api, escapeHtml, formatDate, jsonOptions, showToast } from "../api.js";
import { statusClass } from "../ui.js?v=process-status-centralized-1";
import { state } from "../state.js";

export async function init(root, ctx) {
  const createForm = root.querySelector("#signature-block-create-form");
  const list = root.querySelector("#signature-block-list");
  const listPanel = root.querySelector(".signature-block-list-panel");
  const detail = root.querySelector("#signature-block-detail");
  let currentBlockId = null;
  let bulkMode = null;

  async function loadBlocks(openId = null) {
    try {
      const data = await api("/blocos-assinatura", { cache: "no-store" });
      const blocks = data.blocos || [];
      list.innerHTML = blocks.length ? blocks.map(block => `
        <article class="signature-block-card">
          <div><h4>${escapeHtml(block.nome)}</h4>${block.descricao ? `<p>${escapeHtml(block.descricao)}</p>` : ""}
          <span class="signature-block-manager">${block.gerente_nome ? `Gerente: ${escapeHtml(block.gerente_nome)}${block.gerente_cargo ? ` · ${escapeHtml(block.gerente_cargo)}` : ""}` : "Sem gerente cadastrado"}</span>
          <span class="signature-block-count">${block.total_documentos} ${block.total_documentos === 1 ? "documento" : "documentos"} na fila</span></div>
          <button class="secondary-button" type="button" data-open-signature-block="${block.id}">Acessar Bloco</button>
        </article>`).join("") : '<div class="empty-state">Não há blocos de assinatura nesta mesa.</div>';
      if (openId) await openBlock(openId);
    } catch (error) { list.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
  }

  async function openBlock(blockId) {
    currentBlockId = Number(blockId);
    detail.dataset.blockId = String(currentBlockId);
    try {
      const [block, documents, markers] = await Promise.all([
        api(`/blocos-assinatura/${blockId}`, { cache: "no-store" }),
        api(`/blocos-assinatura/${blockId}/documentos`, { cache: "no-store" }),
        api(`/blocos-assinatura/${blockId}/marcadores`, { cache: "no-store" })
      ]);
      renderBlock(block, documents, markers);
      listPanel.hidden = true;
      detail.hidden = false;
      detail.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) { showToast(error.message); }
  }

  function renderBlock(block, documents, markers) {
    const markerOptions = markers.map(marker =>
      `<option value="${marker.id}">${escapeHtml(marker.nome)}</option>`
    ).join("");
    const rows = documents.map(document => {
      const assigned = new Set(document.marcadores.map(marker => Number(marker.id)));
      const assignedIds = [...assigned].join(",");
      const chips = document.marcadores.length
        ? document.marcadores.map(marker => `<span class="signature-block-marker-chip" style="--marker-color:${escapeHtml(marker.cor)}">${escapeHtml(marker.nome)}</span>`).join(" ")
        : '<span class="signature-block-no-markers">—</span>';
      const documentoLink = document.pdf_documento_id
        ? `<a class="signature-block-table-link" href="#" data-open-document="${document.pdf_documento_id}" data-process-id="${document.processo_id}">${escapeHtml(document.tipo_documento)}</a>`
        : escapeHtml(document.tipo_documento);
      return `<tr data-entry data-markers="${assignedIds}"><td class="signature-block-select-cell"><input class="signature-block-entry-select" type="checkbox" value="${document.id}" data-assinado="${document.assinada_em ? "true" : "false"}" aria-label="Selecionar ${escapeHtml(document.tipo_documento)} do processo ${escapeHtml(document.processo)}"></td><td><a class="signature-block-table-link" href="#" data-open-process="${document.processo_id}">${escapeHtml(document.processo)}</a></td><td><strong>${documentoLink}</strong></td><td><span class="status-badge ${statusClass(document.situacao || "")}">${escapeHtml(document.situacao || "—")}</span></td><td>${escapeHtml(formatDate(document.data_inclusao))}</td><td>${escapeHtml(document.incluido_por)}</td><td><div class="signature-block-row-markers">${chips}</div></td></tr>`;
    }).join("");

    detail.innerHTML = `
      <div class="signature-block-detail-head"><div><h3>${escapeHtml(block.nome)}</h3>${block.descricao ? `<p>${escapeHtml(block.descricao)}</p>` : ""}</div><button class="secondary-button" type="button" data-back-signature-blocks>Voltar aos blocos</button></div>
      ${block.gerente_nome ? `<p class="signature-block-manager-detail"><strong>Gerente:</strong> ${escapeHtml(block.gerente_nome)}${block.gerente_cargo ? ` · ${escapeHtml(block.gerente_cargo)}` : ""}</p>` : '<p class="signature-block-warning">Esta mesa não tem gerente cadastrado. Você ainda pode adicionar processos e documentos ao bloco.</p>'}
      <div class="signature-block-tools">
        <div class="signature-block-bulk-actions">
          <button class="primary-button" type="button" data-create-signature-marker>Criar marcador</button>
          <button class="secondary-button signature-block-action-button" type="button" data-bulk-marker-mode="add">Incluir Marcador</button>
          <button class="secondary-button signature-block-action-button" type="button" data-bulk-marker-mode="remove">Remover marcador</button>
          ${state.user?.perfil === "gerente" && Number(state.user.id) === Number(block.gerente_id) ? '<button class="secondary-button signature-block-action-button" type="button" data-sign-selected>Assinar</button>' : ""}
          <button class="secondary-button signature-block-remove-button" type="button" data-remove-selected-documents>Remover documento</button>
        </div>
        <div class="signature-block-marker-filter"><label for="signature-block-marker-filter">Filtrar por marcador</label><select id="signature-block-marker-filter"><option value="">Todos</option><option value="none">Sem marcador</option>${markerOptions}</select></div>
      </div>
      <div class="signature-block-bulk-panel" id="signature-block-bulk-panel" hidden>
        <p id="signature-block-bulk-instructions">Selecione os itens da fila e o marcador que deseja aplicar.</p>
        <label for="signature-block-bulk-marker">Marcador</label>
        <select id="signature-block-bulk-marker"><option value="">Selecione um marcador</option>${markerOptions}</select>
        <button class="primary-button" type="button" id="signature-block-bulk-apply">Aplicar</button>
        <button class="secondary-button" type="button" id="signature-block-bulk-cancel">Fechar</button>
      </div>
      <div class="table-container"><table class="process-table signature-block-table"><thead><tr><th class="signature-block-select-cell"><input type="checkbox" id="signature-block-select-all" aria-label="Selecionar todos os documentos visíveis"></th><th>Processo</th><th>Documento</th><th>Status do processo</th><th>Data de Inclusão</th><th>Incluído Por</th><th>Marcadores</th></tr></thead><tbody>${rows || '<tr><td colspan="7"><div class="empty-state">Nenhum documento foi adicionado ao bloco.</div></td></tr>'}</tbody></table></div>`;

    detail.querySelectorAll("[data-open-process], [data-open-document]").forEach(link => {
      link.addEventListener("click", event => {
        event.preventDefault();
        const processId = Number(link.dataset.processId || link.dataset.openProcess);
        if (link.hasAttribute("data-open-document")) {
          ctx.navigate("processo", { id: processId, documentId: Number(link.dataset.openDocument) });
        } else {
          ctx.navigate("processo", { id: processId });
        }
      });
    });
    detail.querySelector("[data-back-signature-blocks]").addEventListener("click", () => {
      detail.hidden = true;
      listPanel.hidden = false;
    });
    detail.querySelector("[data-create-signature-marker]").addEventListener("click", () => showMarkerCreateScreen(block));
    detail.querySelector("#signature-block-marker-filter").addEventListener("change", event => {
      const filter = event.target.value;
      detail.querySelectorAll("tbody tr[data-markers]").forEach(row => {
        const ids = row.dataset.markers.split(",").filter(Boolean);
        row.hidden = filter === "none" ? ids.length !== 0 : filter ? !ids.includes(filter) : false;
      });
      updateSelectAllState();
    });
    detail.querySelectorAll("[data-bulk-marker-mode]").forEach(button => {
      button.addEventListener("click", () => openBulkMarkerPanel(button.dataset.bulkMarkerMode));
    });
    const signButton = detail.querySelector("[data-sign-selected]");
    if (signButton) signButton.addEventListener("click", () => signSelectedDocuments());
    detail.querySelector("[data-remove-selected-documents]").addEventListener("click", () => removeSelectedDocuments());
    detail.querySelector("#signature-block-select-all").addEventListener("change", event => {
      detail.querySelectorAll("tbody tr[data-entry]:not([hidden]) .signature-block-entry-select").forEach(input => {
        input.checked = event.target.checked;
      });
      updateSelectAllState();
    });
    detail.querySelectorAll(".signature-block-entry-select").forEach(input => {
      input.addEventListener("change", updateSelectAllState);
    });
    detail.querySelector("#signature-block-bulk-apply").addEventListener("click", () => applyBulkMarker(documents));
    detail.querySelector("#signature-block-bulk-cancel").addEventListener("click", () => {
      detail.querySelector("#signature-block-bulk-panel").hidden = true;
      bulkMode = null;
    });
  }

  function openBulkMarkerPanel(mode) {
    if (!detail.querySelector("#signature-block-bulk-marker option[value]:not([value=''])")) {
      showToast("Crie um marcador antes de incluir ou remover marcadores.");
      return;
    }
    bulkMode = mode;
    const panel = detail.querySelector("#signature-block-bulk-panel");
    panel.hidden = false;
    detail.querySelector("#signature-block-bulk-instructions").textContent = mode === "add"
      ? "Selecione os itens da fila e o marcador que deseja incluir."
      : "Selecione os itens da fila e o marcador que deseja remover.";
    detail.querySelector("#signature-block-bulk-apply").textContent = mode === "add" ? "Incluir marcador" : "Remover marcador";
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function updateSelectAllState() {
    const selectAll = detail.querySelector("#signature-block-select-all");
    if (!selectAll) return;
    const visibleRows = [...detail.querySelectorAll("tbody tr[data-entry]")].filter(row => !row.hidden);
    const selectedCount = visibleRows.filter(row => row.querySelector(".signature-block-entry-select").checked).length;
    selectAll.checked = visibleRows.length > 0 && selectedCount === visibleRows.length;
    selectAll.indeterminate = selectedCount > 0 && selectedCount < visibleRows.length;
  }

  async function applyBulkMarker(documents) {
    const selectedIds = [...detail.querySelectorAll(".signature-block-entry-select:checked")].map(input => Number(input.value));
    const markerId = Number(detail.querySelector("#signature-block-bulk-marker").value);
    if (!selectedIds.length) { showToast("Selecione ao menos um item da fila."); return; }
    if (!markerId) { showToast("Selecione um marcador."); return; }
    if (!bulkMode) return;
    try {
      for (const entryId of selectedIds) {
        const entry = documents.find(document => Number(document.id) === entryId);
        if (!entry) continue;
        const markerIds = new Set(entry.marcadores.map(marker => Number(marker.id)));
        if (bulkMode === "add") markerIds.add(markerId);
        else markerIds.delete(markerId);
        await api(`/blocos-assinatura/${detail.dataset.blockId}/documentos/${entryId}/marcadores`, jsonOptions("PUT", {
          marcador_ids: [...markerIds]
        }));
      }
      showToast(bulkMode === "add" ? "Marcador incluído nos itens selecionados." : "Marcador removido dos itens selecionados.");
      bulkMode = null;
      await refreshCurrentBlock();
    } catch (error) { showToast(error.message); }
  }

  async function removeSelectedDocuments() {
    const selectedIds = [...detail.querySelectorAll(".signature-block-entry-select:checked")].map(input => Number(input.value));
    if (!selectedIds.length) { showToast("Selecione ao menos um documento da fila."); return; }
    if (!confirm(`Remover ${selectedIds.length === 1 ? "este documento" : `estes ${selectedIds.length} documentos`} do bloco? O processo e os documentos originais serão mantidos.`)) return;
    try {
      for (const entryId of selectedIds) {
        await api(`/blocos-assinatura/${detail.dataset.blockId}/documentos/${entryId}`, { method: "DELETE" });
      }
      showToast(selectedIds.length === 1 ? "Documento removido do bloco." : "Documentos removidos do bloco.");
      await refreshCurrentBlock();
    } catch (error) { showToast(error.message); }
  }

  async function signSelectedDocuments() {
    const selected = [...detail.querySelectorAll(".signature-block-entry-select:checked")];
    const unsignedIds = selected.filter(input => input.dataset.assinado !== "true").map(input => Number(input.value));
    if (!unsignedIds.length) {
      showToast(selected.length ? "Os documentos selecionados já foram assinados." : "Selecione ao menos um documento para assinar.");
      return;
    }
    if (!confirm(`Assinar eletronicamente ${unsignedIds.length} documento(s)? A assinatura será incluída no PDF.`)) return;
    try {
      const result = await api(`/blocos-assinatura/${detail.dataset.blockId}/documentos/assinar`, jsonOptions("POST", {
        documento_bloco_ids: unsignedIds
      }));
      showToast(result.mensagem);
      await refreshCurrentBlock();
    } catch (error) { showToast(error.message); }
  }

  function showMarkerCreateScreen(block) {
    detail.innerHTML = `
      <div class="signature-block-marker-screen-head">
        <div><h3>Criar marcador</h3><p>Marcador exclusivo do bloco “${escapeHtml(block.nome)}”.</p></div>
        <button class="secondary-button" type="button" data-back-to-signature-block>Voltar ao bloco</button>
      </div>
      <form id="signature-block-marker-form" class="form-grid signature-block-marker-form">
        <label class="form-field full">Nome *<input name="nome" maxlength="40" required placeholder="Nome do marcador"></label>
        <label class="form-field full">Cor<input class="field-control signature-block-color-input" name="cor" type="color" value="#218c69" aria-label="Cor do marcador"></label>
        <div class="form-actions form-field full"><button class="primary-button" type="submit">Criar marcador</button></div>
      </form>`;
    detail.querySelector("[data-back-to-signature-block]").addEventListener("click", () => openBlock(currentBlockId));
    detail.querySelector("#signature-block-marker-form [name='nome']").focus();
  }

  createForm.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(createForm);
    try {
      const result = await api("/blocos-assinatura", jsonOptions("POST", {
        nome: data.get("nome"), descricao: data.get("descricao")
      }));
      createForm.reset();
      showToast(result.bloco?.gerente_id ? result.mensagem : "Bloco criado. Esta mesa não tem gerente cadastrado; ainda é possível adicionar documentos.");
      await loadBlocks(result.bloco.id);
    } catch (error) { showToast(error.message); }
  });

  list.addEventListener("click", event => {
    const button = event.target.closest("[data-open-signature-block]");
    if (button) openBlock(Number(button.dataset.openSignatureBlock));
  });

  detail.addEventListener("submit", async event => {
    const markerForm = event.target.closest("#signature-block-marker-form");
    if (markerForm) {
      event.preventDefault();
      const data = new FormData(markerForm);
      try {
        const result = await api(`/blocos-assinatura/${detail.dataset.blockId}/marcadores`, jsonOptions("POST", {
          nome: data.get("nome"), cor: data.get("cor")
        }));
        showToast(result.mensagem);
        await refreshCurrentBlock();
      } catch (error) { showToast(error.message); }
      return;
    }
  });

  async function refreshCurrentBlock() {
    if (currentBlockId !== null) await openBlock(currentBlockId);
  }
  await loadBlocks();
}
