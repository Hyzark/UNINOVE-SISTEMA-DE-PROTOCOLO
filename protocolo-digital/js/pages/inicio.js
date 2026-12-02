import { api, escapeHtml, formatDate, jsonOptions, showToast } from "../api.js";
import { loadProcesses, processosDaMesa } from "../processes.js";
import { state } from "../state.js";
import { renderTableRows, statusClass } from "../ui.js?v=process-status-centralized-1";

const ageDays = value => {
  if (!value) return Infinity;
  const date = new Date(`${value.replace(" ", "T")}Z`);
  return Number.isNaN(date.getTime()) ? Infinity : (Date.now() - date.getTime()) / 86400000;
};

export function init(root, _ctx, params = {}) {
  let list = processosDaMesa();
  let sharedList = [];
  let completedList = [];
  let sharedLoaded = false;
  let completedLoaded = false;
  let sharedRequest = null;
  let completedRequest = null;
  let viewMode = "mesa";
  const countButton = (mode, value) => {
    const count = root.querySelector(`[data-process-count="${mode}"]`);
    if (count) count.textContent = String(value);
  };
  countButton("mesa", list.length);
  countButton("concluidos", "…");
  const selectedIds = new Set();
  const dashboard = root.querySelector(".dashboard-cards");
  const statsScope = root.querySelector("[data-stat-scope]");
  function updateDashboardStats(processes, mode) {
    dashboard.hidden = mode === "concluidos";
    dashboard.style.display = mode === "concluidos" ? "none" : "";
    if (mode === "concluidos") return;
    dashboard.setAttribute("aria-label", mode === "mesa" ? "Resumo da mesa" : "Resumo dos processos disponibilizados");
    statsScope.textContent = mode === "mesa" ? "Mesa atual" : "Disponibilizados";
    const stats = Array.isArray(processes) ? {
      total: processes.length,
      recentes: processes.filter(p => ageDays(p.criado_em) <= 7).length,
      parados: processes.filter(p => ageDays(p.atualizado_em) > 15).length
    } : { total: "—", recentes: "—", parados: "—" };
    root.querySelectorAll("[data-stat]").forEach(el => { el.textContent = stats[el.dataset.stat] ?? 0; });
  }
  updateDashboardStats(list, "mesa");
  const filter = root.querySelector("#status-filter");
  [...new Set(list.map(p => p.situacao).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR")).forEach(status => {
    filter.add(new Option(status, status));
  });
  const search = root.querySelector("#process-search");
  const markerDropdown = root.querySelector("#process-marker-filter");
  const markerTrigger = root.querySelector("#process-marker-filter-trigger");
  const markerMenu = root.querySelector("#process-marker-filter-menu");
  const markerIcon = root.querySelector("#process-marker-filter-icon");
  const markerLabel = root.querySelector("#process-marker-filter-label");
  const tbody = root.querySelector("#process-table-body");
  const tableHead = root.querySelector("#process-table-head");
  const listTitle = root.querySelector("#process-list-title");
  const listCount = root.querySelector("#process-count");
  const getSelectAll = () => root.querySelector("#process-select-all");
  const markerPanel = root.querySelector("#process-marker-bulk-panel");
  const markerSelect = root.querySelector("#process-bulk-marker");
  let markerMode = null;
  let allMarkers = null;
  let markersRequest = null;
  let selectedMarkerId = "";

  const markerIconHtml = marker => `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="${escapeHtml(marker.cor)}" fill-rule="evenodd" d="M2 2h10l10 10-10 10L2 12V2Zm4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></svg>`;

  async function ensureMarkers() {
    if (!allMarkers) {
      markersRequest ||= api("/marcadores", { cache: "no-store" });
      allMarkers = await markersRequest;
    }
    return allMarkers;
  }

  function renderMarkerFilterOptions() {
    const options = [{ id: "", nome: "Todos os marcadores" }, ...allMarkers];
    markerMenu.innerHTML = options.map(marker => {
      const isSelected = String(marker.id) === String(selectedMarkerId);
      const icon = marker.id ? `<span class="marker-filter-option-icon">${markerIconHtml(marker)}</span>` : "";
      return `<button class="marker-filter-option" type="button" role="option" aria-selected="${isSelected}" data-marker-filter="${marker.id || ""}">${icon}<span>${escapeHtml(marker.nome)}</span></button>`;
    }).join("");
  }

  function setMarkerFilter(markerId) {
    selectedMarkerId = markerId ? String(Number(markerId)) : "";
    const marker = allMarkers.find(item => String(item.id) === selectedMarkerId);
    markerLabel.textContent = marker?.nome || "Todos os marcadores";
    markerIcon.innerHTML = marker ? markerIconHtml(marker) : "";
    markerIcon.hidden = !marker;
    renderMarkerFilterOptions();
    closeMarkerFilter();
    update();
  }

  function closeMarkerFilter() {
    markerMenu.hidden = true;
    markerTrigger.setAttribute("aria-expanded", "false");
  }

  function updateSelectAllState() {
    if (viewMode !== "mesa") return;
    const selectAll = getSelectAll();
    if (!selectAll) return;
    const visibleRows = [...tbody.querySelectorAll("tr[data-process-row]")].filter(row => !row.hidden && !row.querySelector(".process-row-select").disabled);
    const selectedCount = visibleRows.filter(row => row.querySelector(".process-row-select").checked).length;
    selectAll.checked = visibleRows.length > 0 && selectedCount === visibleRows.length;
    selectAll.indeterminate = selectedCount > 0 && selectedCount < visibleRows.length;
  }

  function renderSharedRows(processes, emptyMessage = "Nenhum processo disponibilizado.") {
    if (!processes.length) {
      return `<tr><td colspan="5"><div class="empty-state">${escapeHtml(emptyMessage)}</div></td></tr>`;
    }
    return processes.map(process => `<tr data-process-row data-process-id="${Number(process.id)}"><td><button type="button" class="link-button" data-open-process="${Number(process.id)}">${escapeHtml(process.numero)}</button></td><td>${escapeHtml(process.assunto)}</td><td>${escapeHtml(process.mesa || "—")}</td><td>${escapeHtml(formatDate(process.atualizado_em))}</td><td><span class="status-badge ${statusClass(process.situacao || "")}">${escapeHtml(process.situacao || "—")}</span></td></tr>`).join("");
  }

  async function loadCompletedProcesses() {
    if (completedLoaded) return completedList;
    if (completedRequest) return completedRequest;
    if (!state.mesa?.id) return [];
    completedRequest = api(`/mesas/${state.mesa.id}/processos/concluidos`, { cache: "no-store" })
      .then(processes => {
        if (!Array.isArray(processes)) throw new Error("Resposta inválida ao carregar processos concluídos.");
        completedList = processes;
        completedLoaded = true;
        countButton("concluidos", completedList.length);
        return completedList;
      })
      .finally(() => { completedRequest = null; });
    return completedRequest;
  }

  function syncViewSwitch() {
    root.querySelectorAll("[data-process-view]").forEach(button => {
      button.hidden = button.dataset.processView === viewMode;
      button.setAttribute("aria-pressed", "false");
    });
  }

  async function loadSharedProcesses() {
    if (sharedLoaded) return sharedList;
    if (sharedRequest) return sharedRequest;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    sharedRequest = api("/processos/disponibilizados", { cache: "no-store", signal: controller.signal })
      .then(processes => {
        if (!Array.isArray(processes)) throw new Error("Resposta inválida ao carregar os processos disponibilizados.");
        sharedList = processes;
        sharedLoaded = true;
        countButton("disponibilizados", sharedList.length);
        if (viewMode === "disponibilizados") updateDashboardStats(sharedList, viewMode);
        return sharedList;
      })
      .catch(error => {
        if (error.name === "AbortError") throw new Error("A busca de processos disponibilizados demorou demais. Tente novamente.");
        throw error;
      })
      .finally(() => { clearTimeout(timeout); sharedRequest = null; });
    return sharedRequest;
  }

  function update() {
    const term = search.value.trim().toLocaleLowerCase("pt-BR");
    const status = filter.value;
    const currentList = viewMode === "mesa" ? list : viewMode === "disponibilizados" ? sharedList : completedList;
    const result = currentList.filter(p => (!term || String(p.numero || "").toLocaleLowerCase("pt-BR").includes(term) || String(p.assunto || "").toLocaleLowerCase("pt-BR").includes(term)) && (!status || p.situacao === status) && (viewMode !== "mesa" || !selectedMarkerId || (p.marcadores || []).some(marker => Number(marker.id) === Number(selectedMarkerId))));
    if (viewMode === "mesa") {
      tableHead.innerHTML = '<tr><th class="process-select-cell"><input type="checkbox" id="process-select-all" aria-label="Selecionar todos os processos visíveis"></th><th>Nº do processo</th><th>Assunto</th><th>Última atualização</th><th>Status</th><th>Marcadores</th></tr>';
      tbody.innerHTML = renderTableRows(result, state.mesa?.id);
      tbody.querySelectorAll(".process-row-select").forEach(input => { input.checked = selectedIds.has(Number(input.value)); });
      listTitle.textContent = "Processos da mesa";
      root.querySelector(".process-bulk-actions").hidden = false;
      markerDropdown.hidden = false;
    } else {
      tableHead.innerHTML = "<tr><th>Nº do processo</th><th>Assunto</th><th>Mesa atual</th><th>Última atualização</th><th>Status</th></tr>";
      tbody.innerHTML = renderSharedRows(result, viewMode === "concluidos" ? "Nenhum processo concluído." : "Nenhum processo disponibilizado.");
      listTitle.textContent = viewMode === "concluidos" ? "Processos concluídos" : "Processos disponibilizados";
      root.querySelector(".process-bulk-actions").hidden = true;
      markerDropdown.hidden = true;
      const selectAll = getSelectAll();
      if (selectAll) { selectAll.checked = false; selectAll.indeterminate = false; }
    }
    listCount.textContent = `${result.length} ${result.length === 1 ? "processo" : "processos"}`;
    if (viewMode === "mesa") updateSelectAllState();
  }

  async function changeView(mode) {
    if (mode === viewMode && !(mode === "disponibilizados" && !sharedLoaded) && !(mode === "concluidos" && !completedLoaded)) return;
    if (mode === "disponibilizados") {
      viewMode = mode;
      selectedIds.clear();
      updateDashboardStats(null, mode);
      selectedMarkerId = "";
      markerLabel.textContent = "Todos os marcadores";
      markerIcon.innerHTML = "";
      markerIcon.hidden = true;
      markerPanel.hidden = true;
      tableHead.innerHTML = "<tr><th>Nº do processo</th><th>Assunto</th><th>Mesa atual</th><th>Última atualização</th><th>Status</th></tr>";
      tbody.innerHTML = '<tr><td colspan="5"><div class="empty-state">Carregando processos disponibilizados...</div></td></tr>';
      listTitle.textContent = "Processos disponibilizados";
      listCount.textContent = "Carregando...";
      syncViewSwitch();
      try {
        await loadSharedProcesses();
        updateDashboardStats(sharedList, mode);
        rebuildStatusOptions();
        update();
      } catch (error) {
        updateDashboardStats(null, mode);
        tbody.innerHTML = `<tr><td colspan="5"><div class="empty-state">${escapeHtml(error.message || "Não foi possível carregar os processos disponibilizados.")}</div></td></tr>`;
        listCount.textContent = "";
      }
      return;
    }
    if (mode === "concluidos") {
      viewMode = mode;
      selectedIds.clear();
      selectedMarkerId = "";
      markerLabel.textContent = "Todos os marcadores";
      markerIcon.innerHTML = "";
      markerIcon.hidden = true;
      markerPanel.hidden = true;
      updateDashboardStats(null, mode);
      tableHead.innerHTML = "<tr><th>Nº do processo</th><th>Assunto</th><th>Mesa atual</th><th>Última atualização</th><th>Status</th></tr>";
      tbody.innerHTML = '<tr><td colspan="5"><div class="empty-state">Carregando processos concluídos...</div></td></tr>';
      listTitle.textContent = "Processos concluídos";
      listCount.textContent = "Carregando...";
      syncViewSwitch();
      try {
        await loadCompletedProcesses();
        rebuildStatusOptions();
        update();
      } catch (error) {
        tbody.innerHTML = `<tr><td colspan="5"><div class="empty-state">${escapeHtml(error.message || "Não foi possível carregar os processos concluídos.")}</div></td></tr>`;
        listCount.textContent = "";
      }
      return;
    }
    viewMode = "mesa";
    updateDashboardStats(list, viewMode);
    syncViewSwitch();
    rebuildStatusOptions();
    update();
  }

  function rebuildStatusOptions() {
    const activeStatus = filter.value;
    const activeList = viewMode === "mesa" ? list : viewMode === "disponibilizados" ? sharedList : completedList;
    const statuses = [...new Set(activeList.map(p => p.situacao).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
    filter.innerHTML = '<option value="">Todos os status</option>' + statuses.map(value => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("");
    filter.value = statuses.includes(activeStatus) ? activeStatus : "";
  }

  syncViewSwitch();
  root.querySelectorAll("[data-process-view]").forEach(button => button.addEventListener("click", () => changeView(button.dataset.processView)));
  search.addEventListener("input", update);
  filter.addEventListener("change", update);
  markerTrigger.addEventListener("click", async () => {
    if (!markerMenu.hidden) { closeMarkerFilter(); return; }
    try {
      await ensureMarkers();
      renderMarkerFilterOptions();
      markerMenu.hidden = false;
      markerTrigger.setAttribute("aria-expanded", "true");
      markerMenu.querySelector('[aria-selected="true"]')?.focus();
    } catch (error) { showToast(error.message); }
  });
  markerMenu.addEventListener("click", event => {
    const option = event.target.closest("[data-marker-filter]");
    if (option) setMarkerFilter(option.dataset.markerFilter);
  });
  markerDropdown.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      closeMarkerFilter();
      markerTrigger.focus();
    }
  });
  root.addEventListener("click", event => {
    if (!markerDropdown.contains(event.target)) closeMarkerFilter();
  });
  tbody.addEventListener("change", event => {
    if (!event.target.matches(".process-row-select")) return;
    const id = Number(event.target.value);
    if (event.target.checked) selectedIds.add(id);
    else selectedIds.delete(id);
    updateSelectAllState();
  });
  tableHead.addEventListener("change", event => {
    if (!event.target.matches("#process-select-all")) return;
    tbody.querySelectorAll("tr[data-process-row]:not([hidden]) .process-row-select:not(:disabled)").forEach(input => {
      input.checked = event.target.checked;
      const id = Number(input.value);
      if (input.checked) selectedIds.add(id);
      else selectedIds.delete(id);
    });
    updateSelectAllState();
  });
  root.querySelectorAll("[data-process-marker-mode]").forEach(button => {
    button.addEventListener("click", async () => {
      if (!selectedIds.size) { showToast("Selecione ao menos um processo."); return; }
      try {
        markerMode = button.dataset.processMarkerMode;
        await ensureMarkers();
        const selectedProcesses = list.filter(process => selectedIds.has(Number(process.id)));
        const availableMarkers = markerMode === "remove"
          ? allMarkers.filter(marker => selectedProcesses.some(process => (process.marcadores || []).some(current => Number(current.id) === Number(marker.id))))
          : allMarkers;
        if (!availableMarkers.length) {
          const message = markerMode === "remove"
            ? "Os processos selecionados não possuem marcadores para remover."
            : "Nenhum marcador cadastrado para este setor.";
          markerMode = null;
          showToast(message);
          return;
        }
        markerSelect.innerHTML = '<option value="">Selecione um marcador</option>' + availableMarkers.map(marker => `<option value="${Number(marker.id)}">${escapeHtml(marker.nome)}</option>`).join("");
        markerPanel.hidden = false;
        root.querySelector("#process-marker-bulk-apply").textContent = markerMode === "add" ? "Adicionar marcador" : "Remover marcador";
      } catch (error) { showToast(error.message); }
    });
  });
  root.querySelector("#process-marker-bulk-cancel").addEventListener("click", () => {
    markerPanel.hidden = true;
    markerMode = null;
  });
  root.querySelector("#process-marker-bulk-apply").addEventListener("click", async () => {
    const markerId = Number(markerSelect.value);
    if (!markerMode || !markerId) { showToast("Selecione um marcador."); return; }
    const selectedProcesses = list.filter(process => selectedIds.has(Number(process.id)));
    try {
      for (const process of selectedProcesses) {
        const markerIds = new Set((process.marcadores || []).map(marker => Number(marker.id)));
        if (markerMode === "add") markerIds.add(markerId);
        else markerIds.delete(markerId);
        await api(`/processos/${Number(process.id)}/marcadores`, jsonOptions("PUT", { marcador_ids: [...markerIds] }));
      }
      showToast(markerMode === "add" ? "Marcador adicionado aos processos selecionados." : "Marcador removido dos processos selecionados.");
      markerPanel.hidden = true;
      markerMode = null;
      if (state.mesa?.id) {
        await loadProcesses(state.mesa.id);
        list = processosDaMesa();
      }
      selectedIds.clear();
      update();
    } catch (error) {
      try {
        if (state.mesa?.id) {
          await loadProcesses(state.mesa.id);
          list = processosDaMesa();
          update();
        }
      } catch (_) { /* Mantém a mensagem da operação original. */ }
      showToast(error.message);
    }
  });
  if (params.search) search.value = params.search;
  update();
  loadSharedProcesses().catch(() => countButton("disponibilizados", "–"));
  loadCompletedProcesses().catch(() => countButton("concluidos", "–"));
}
