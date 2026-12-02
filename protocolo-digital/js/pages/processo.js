import { api, jsonOptions, escapeHtml, formatDate, showToast } from "../api.js";
import { statusClass } from "../ui.js?v=process-status-centralized-1";
import { PROCESS_STATUS, EDITABLE_PROCESS_STATUSES } from "../process-status.js";
import { loadProcesses } from "../processes.js";
import { state } from "../state.js";

const DOIS_PIXELS_EM_CM = 2 * 2.54 / 96;

export async function init(root, ctx, params = {}) {
  const processId = Number(params.id);
  if (!processId) { showToast("Processo inválido."); return ctx.navigate("inicio"); }
  let p;
  try { p = await api(`/processos/${processId}`); }
  catch (error) { showToast(error.message); return ctx.navigate("inicio"); }
  const somenteLeitura = Boolean(p.somente_leitura);
  const acessoExclusivo = Boolean(p.acesso_exclusivo);
  const processoVinculado = Boolean(p.vinculo_processo);
  const mesaAtualSelecionada = Number(p.mesa_id) === Number(state.mesa?.id);
  const sobrestado = p.situacao === PROCESS_STATUS.SUSPENDED;
  const concluido = p.situacao === PROCESS_STATUS.COMPLETED;

  document.getElementById("page-title").textContent = `Processo ${p.numero}`;
  document.getElementById("page-subtitle").textContent = p.assunto || "Detalhes, documentos e histórico.";

  const content = root.querySelector("#process-content");
  const docs = root.querySelector("#doc-list");
  const relatedProcessesPanel = root.querySelector("#related-processes-panel");
  const relatedProcessesList = root.querySelector("#related-process-list");
  root.querySelector(".process-actions").innerHTML = sobrestado ? `
    <button type="button" class="action-btn" data-action="consultar"><span class="glyph">▤</span>Dados</button>
    <button type="button" class="action-btn" data-action="andamento"><span class="glyph">◷</span>Andamento</button>
    ${mesaAtualSelecionada ? '<button type="button" class="action-btn" data-action="remover-sobrestamento"><span class="glyph">↻</span>Remover sobrestamento</button>' : ""}
  ` : concluido ? `
    <button type="button" class="action-btn" data-action="consultar"><span class="glyph">▤</span>Dados</button>
    <button type="button" class="action-btn" data-action="andamento"><span class="glyph">◷</span>Andamento</button>
    ${somenteLeitura ? "" : '<button type="button" class="action-btn" data-action="privacidade"><span class="glyph">◉</span>Privacidade</button>'}
    ${somenteLeitura ? "" : '<button type="button" class="action-btn" data-action="anexar-processo"><span class="glyph">⊕</span>Vincular</button>'}
    ${somenteLeitura ? "" : '<button type="button" class="action-btn" data-action="criar-relacionado"><span class="glyph">＋</span>Relacionar</button>'}
  ` : `${somenteLeitura ? "" : `
    <button type="button" class="action-btn" data-action="novo-documento"><span class="glyph">＋</span>Novo</button>
    <button type="button" class="action-btn" data-action="adicionar-bloco"><span class="glyph">⇢</span>Bloco de assinatura</button>
    <button type="button" class="action-btn" data-action="anexar"><span class="glyph">↥</span>Anexar</button>
    ${acessoExclusivo ? "" : '<button type="button" class="action-btn" data-action="tramitar"><span class="glyph">⇢</span>Tramitar</button>'}
    ${acessoExclusivo || !mesaAtualSelecionada ? "" : '<button type="button" class="action-btn" data-action="sobrestar"><span class="glyph">Ⅱ</span>Sobrestar</button>'}
    ${acessoExclusivo || processoVinculado ? "" : '<button type="button" class="action-btn" data-action="marcadores"><span class="glyph">🏷</span>Marcadores</button>'}
    ${acessoExclusivo ? "" : '<button type="button" class="action-btn" data-action="anexar-processo"><span class="glyph">⊕</span>Vincular</button>'}
    ${acessoExclusivo ? "" : '<button type="button" class="action-btn" data-action="criar-relacionado"><span class="glyph">＋</span>Relacionar</button>'}
    ${acessoExclusivo || !processoVinculado ? "" : '<button type="button" class="action-btn" data-action="desvincular-processo"><span class="glyph">↗</span>Desvincular</button>'}
    ${mesaAtualSelecionada ? '<button type="button" class="action-btn" data-action="concluir"><span class="glyph">✓</span>Concluir</button>' : ""}
  `}
    <button type="button" class="action-btn" data-action="consultar"><span class="glyph">▤</span>Dados</button>
    ${somenteLeitura ? "" : '<button type="button" class="action-btn" data-action="status"><span class="glyph">●</span>Status</button>'}
    ${somenteLeitura || acessoExclusivo ? "" : '<button type="button" class="action-btn" data-action="privacidade"><span class="glyph">◉</span>Privacidade</button>'}
    ${somenteLeitura || acessoExclusivo ? "" : '<button type="button" class="action-btn" data-action="acesso-exclusivo"><span class="glyph">♙</span>Acesso exclusivo</button>'}
    ${mesaAtualSelecionada ? '<button type="button" class="action-btn" data-action="comentarios"><span class="glyph">▤</span>Comentários</button>' : ""}
    <button type="button" class="action-btn" data-action="andamento"><span class="glyph">◷</span>Andamento</button>`;
  const upload = root.querySelector("#upload-form");
  const attachmentEditor = root.querySelector("#edit-attachment-form");
  const documentTypePanel = root.querySelector("#document-type-panel");
  const editor = root.querySelector("#editor-panel");
  const editorBody = editor.querySelector("#editor-body");
  const editorFileNameField = editor.querySelector("#editor-file-name-field");
  const editorFileName = editor.querySelector("#editor-file-name");
  const horizontalMarginInput = editor.querySelector("#horizontal-margin");
  const verticalMarginInput = editor.querySelector("#vertical-margin");
  const horizontalMarginOutput = editor.querySelector("#horizontal-margin-output");
  const verticalMarginOutput = editor.querySelector("#vertical-margin-output");
  const backToDocumentTypes = root.querySelector("#back-document-types");
  let editorialId = null;
  let attachmentId = null;
  let editorialName = "";
  let selectedDocumentType = "";
  let horizontalMargin = DOIS_PIXELS_EM_CM;
  let verticalMargin = DOIS_PIXELS_EM_CM;

  root.querySelector("#tree-number").textContent = p.numero;
  const status = root.querySelector("#tree-status");
  status.textContent = p.situacao || "—";
  status.classList.add(statusClass(p.situacao));
  const title = document.getElementById("page-title");
  title.innerHTML = `Processo ${escapeHtml(p.numero)} <span class="process-title-markers">${(p.marcadores || []).map(m => `<span class="process-marker-icon" title="${escapeHtml(m.nome)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="${escapeHtml(m.cor)}" fill-rule="evenodd" d="M2 2h10l10 10-10 10L2 12V2Zm4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></svg></span>`).join("")}</span>`;

  function renderDocs() {
    const linkedPdfIds = new Set(p.documentos_editoriais.map(d => Number(d.pdf_documento_id)).filter(Boolean));
    const uploaded = p.documentos.filter(d => !linkedPdfIds.has(Number(d.id)));
    const deleteIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3m3 0-.8 13H6.8L6 7m4 4v5m4-5v5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    const rows = [
      ...uploaded.map(d => `<li class="document-row"><button type="button" class="doc-open" data-file="${d.id}"><span class="doc-icon file-icon">ARQ</span><span class="doc-info"><span class="doc-name">${escapeHtml(d.nome)}</span><span class="doc-unit">${escapeHtml(formatDate(d.criado_em))}</span></span></button><div class="document-actions"><a class="document-action" href="/documentos/${d.id}/download" download title="Baixar">↓</a>${!somenteLeitura && !sobrestado && !concluido && d.pode_editar ? `<button class="document-action" type="button" data-edit-file="${d.id}" title="Editar anexo">✎</button>` : ""}${!somenteLeitura && !sobrestado && !concluido && d.pode_remover ? `<button class="document-action document-delete-action" type="button" data-delete-document="${d.id}" title="Remover documento" aria-label="Remover documento">${deleteIcon}</button>` : ""}</div></li>`),
      ...p.documentos_editoriais.map(d => `<li class="document-row"><button type="button" class="doc-open" ${d.pdf_documento_id ? `data-file="${d.pdf_documento_id}"` : "disabled"}><span class="doc-icon pdf">PDF</span><span class="doc-info"><span class="doc-name">${escapeHtml(d.nome)}.pdf</span><span class="doc-unit">Documento criado · ${escapeHtml(formatDate(d.atualizado_em))}</span></span></button><div class="document-actions">${d.pdf_documento_id ? `<a class="document-action" href="/documentos/${d.pdf_documento_id}/download" download title="Baixar PDF">↓</a>` : ""}${!somenteLeitura && !sobrestado && !concluido && d.pode_editar ? `<button class="document-action" type="button" data-edit-editorial="${d.id}" title="Editar conteúdo">✎</button>` : ""}${!somenteLeitura && !sobrestado && !concluido && d.pode_remover && d.pdf_documento_id ? `<button class="document-action document-delete-action" type="button" data-delete-document="${d.pdf_documento_id}" title="Remover documento" aria-label="Remover documento">${deleteIcon}</button>` : ""}</div></li>`),
      ...(p.processos_anexados || []).map(linked => `<li class="document-row linked-process-row"><button type="button" class="doc-open linked-process-open" data-open-linked-process="${Number(linked.id)}"><span class="doc-icon linked-process-icon">PROC</span><span class="doc-info"><span class="doc-name">${escapeHtml(linked.numero)}</span></span></button></li>`)
    ];
    docs.innerHTML = rows.length ? rows.join("") : '<li class="tree-empty">Nenhum documento neste processo.</li>';
  }

  function renderRelatedProcesses() {
    const related = p.processos_relacionados || [];
    relatedProcessesList.innerHTML = related.map(item => `<li class="related-process-entry"><span>Processo relacionado</span><button type="button" data-open-related-process="${Number(item.id)}">${escapeHtml(item.numero)}</button></li>`).join("");
    relatedProcessesPanel.hidden = related.length === 0;
  }

  function showDetails() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const niveisAcesso = { publico: "Público", restrito: "Restrito", privado: "Privado" };
    const rows = [["Número", p.numero], ["Assunto", p.assunto], ["Descrição", p.descricao], ["Situação", p.situacao], ...(sobrestado ? [["Sobrestado até", formatDate(p.sobrestado_ate)]] : []), ["Nível de acesso", niveisAcesso[p.nivel_acesso] || "Restrito"], ["Setor responsável", p.setor], ["Mesa atual", p.mesa], ["Criado por", p.criado_por], ["Criado em", formatDate(p.criado_em)], ["Última atualização", formatDate(p.atualizado_em)]];
    content.innerHTML = `<div class="viewer-head"><div><h3>Dados do processo</h3></div></div><dl class="details">${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v || "—")}</dd>`).join("")}</dl>`;
  }

  function showSuspensionForm() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const minimum = new Date(Date.now() + 120_000);
    const minValue = new Date(minimum.getTime() - minimum.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
    content.innerHTML = `<div class="viewer-head"><div><h3>Sobrestar processo</h3><p>Defina quando o processo deve voltar automaticamente ao status atual (${escapeHtml(p.situacao)}).</p></div></div><form id="suspend-process-form" class="status-editor"><label class="form-field" for="suspend-until">Remover sobrestamento em<input class="field-control" id="suspend-until" name="sobrestado_ate" type="datetime-local" min="${minValue}" value="${minValue}" required aria-describedby="suspend-until-help"><small id="suspend-until-help">O prazo precisa ser futuro. Um horário válido já foi preenchido como sugestão.</small></label><div class="form-actions"><button class="primary-button" type="submit">Sobrestar processo</button></div></form>`;
    const prazoInput = content.querySelector("#suspend-until");
    prazoInput.addEventListener("invalid", () => prazoInput.setCustomValidity("Escolha uma data e hora futura para remover o sobrestamento."));
    prazoInput.addEventListener("input", () => prazoInput.setCustomValidity(""));
  }

  function showConcludeConfirmation() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    content.innerHTML = `<div class="viewer-head"><div><h3>Concluir processo</h3><p>Depois de concluído, não será possível alterar documentos, status, marcadores ou tramitar este processo. Só será possível consultar, abrir e criar vínculos com processos relacionados e alterar a privacidade.</p></div></div><form id="conclude-process-form" class="status-editor"><p class="conclusion-warning" role="alert">A conclusão não pode ser desfeita. Confirme digitando <strong>concluir</strong> no campo abaixo.</p><label class="form-field" for="conclude-confirmation">Digite concluir<input class="field-control" id="conclude-confirmation" name="confirmacao" autocomplete="off" required></label><div class="form-actions"><button class="primary-button" id="confirm-conclude-process" type="submit" disabled>Concluir processo</button></div></form>`;
    const confirmation = content.querySelector("#conclude-confirmation");
    const button = content.querySelector("#confirm-conclude-process");
    confirmation.addEventListener("input", () => { button.disabled = confirmation.value.trim().toLocaleLowerCase("pt-BR") !== "concluir"; });
  }

  async function showAttachProcess() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    content.innerHTML = '<div class="viewer-head"><div><h3>Vincular processo</h3><p>Selecione um processo da mesma mesa para vincular ao processo atual.</p></div></div><div class="empty-state">Carregando processos disponíveis...</div>';
    try {
      const available = await api(`/processos/${processId}/anexaveis`, { cache: "no-store" });
      const options = available.map(item => `<option value="${Number(item.id)}">${escapeHtml(item.numero)} · ${escapeHtml(item.assunto)}</option>`).join("");
      content.innerHTML = `<div class="viewer-head"><div><h3>Vincular processo</h3><p>Somente processos da mesa atual podem ser vinculados.</p></div></div>${available.length ? `<form id="attach-process-form" class="status-editor"><label class="form-field" for="attach-process-select">Processo<select class="field-control" id="attach-process-select" name="processo_anexado_id" required><option value="">Selecione um processo</option>${options}</select></label><div class="form-actions"><button class="primary-button" type="submit">Vincular ao processo</button></div></form>` : '<div class="empty-state">Não há outros processos disponíveis para vincular nesta mesa.</div>'}`;
    } catch (error) { showToast(error.message); }
  }

  function showCreateRelatedProcess() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const accessLevels = [
      ["publico", "Público", "Todos os setores e mesas podem visualizar."],
      ["restrito", "Restrito", "O setor de criação e a mesa atual podem visualizar."],
      ["privado", "Privado", "Somente a mesa atual pode visualizar."]
    ];
    content.innerHTML = `<div class="viewer-head"><div><h3>Criar processo relacionado</h3><p>O novo processo será criado nesta mesa com status “${PROCESS_STATUS.IN_PROGRESS}”.</p></div></div><form id="create-related-process-form" class="status-editor related-process-form"><label class="form-field" for="related-process-name">Nome do processo<input class="field-control" id="related-process-name" name="assunto" maxlength="200" required placeholder="Digite o nome do processo"></label><label class="form-field" for="related-process-description">Descrição (opcional)<textarea class="field-control" id="related-process-description" name="descricao" maxlength="5000" rows="4" placeholder="Descreva o processo, se necessário"></textarea></label><fieldset class="privacy-level-options"><legend>Nível de acesso</legend>${accessLevels.map(([value, label, description]) => `<label class="privacy-level-option"><input type="radio" name="nivel_acesso" value="${value}" ${value === "restrito" ? "checked" : ""} required><span class="privacy-level-dot" aria-hidden="true"></span><span><strong>${label}</strong><small>${description}</small></span></label>`).join("")}</fieldset><div class="form-actions"><button class="primary-button" type="submit">Criar processo relacionado</button></div></form>`;
  }

  function openDocumentEditor() {
    upload.hidden = true;
    attachmentEditor.hidden = true;
    documentTypePanel.hidden = true;
    backToDocumentTypes.hidden = editorialId !== null;
    editorFileNameField.hidden = selectedDocumentType !== "Arquivo";
    content.replaceChildren(editor);
    editor.hidden = false;
  }

  function applyEditorMargins() {
    editorBody.style.padding = `${verticalMargin}cm ${horizontalMargin}cm calc(${verticalMargin}cm + 10px)`;
  }

  function renderEditorMargins() {
    horizontalMarginInput.value = Math.round(horizontalMargin * 96 / 2.54);
    verticalMarginInput.value = verticalMargin;
    horizontalMarginOutput.textContent = `${Math.round(horizontalMargin * 96 / 2.54)} px`;
    verticalMarginOutput.textContent = `${Math.round(verticalMargin * 96 / 2.54)} px`;
    applyEditorMargins();
  }

  function closeMarginControls() {
    editor.querySelectorAll("[data-margin-toggle]").forEach(button => button.setAttribute("aria-expanded", "false"));
    editor.querySelectorAll(".editor-margin-control").forEach(control => { control.hidden = true; });
  }

  function conteudoInicialDoTipo(tipo) {
    if (tipo !== "Termo de encerramento" && tipo !== "Despacho") return "";
    const gerenteNome = escapeHtml(p.gerente_nome || "responsável por setor");
    const gerenteCargo = escapeHtml(p.gerente_cargo || "Cargo do responsável");
    const identificacaoProcesso = `<p><strong>Processo nº: ${escapeHtml(p.numero)}</strong></p>`;
    const assinatura = `<p style="text-align:center"><strong>${gerenteNome}</strong></p>` +
      `<p style="text-align:center"><strong>${gerenteCargo}</strong></p>`;
    if (tipo === "Despacho") {
      return identificacaoProcesso +
        '<p><br><br><br></p>' + assinatura;
    }
    return identificacaoProcesso +
      '<p>Considerando a conclusão das tratativas e a inexistência de outras providências pendentes, declara-se encerrado o presente processo.</p>' +
      '<p>Diante do exposto, solicita-se o arquivamento do processo.</p>' + assinatura;
  }

  function garantirNumeroDoProcesso(conteudoHtml) {
    const documento = document.createElement("div");
    documento.innerHTML = conteudoHtml || "";
    const cabecalho = [...documento.querySelectorAll("p")].find(paragrafo => {
      const destaque = paragrafo.querySelector("strong");
      return destaque && /^Processo\s*n(?:º|°|o)\s*:/i.test(destaque.textContent.trim());
    });
    if (cabecalho) {
      cabecalho.querySelector("strong").textContent = `Processo nº: ${p.numero}`;
    } else {
      const identificacao = document.createElement("p");
      const destaque = document.createElement("strong");
      destaque.textContent = `Processo nº: ${p.numero}`;
      identificacao.append(destaque);
      documento.prepend(identificacao);
    }
    return documento.innerHTML;
  }

  function selecionarTipoDocumento(tipo) {
    const mudouTipo = tipo !== selectedDocumentType;
    if (mudouTipo) {
      editorBody.innerHTML = conteudoInicialDoTipo(tipo);
      editorFileName.value = "";
    }
    selectedDocumentType = tipo;
    if (tipo === "Arquivo") {
      if (mudouTipo) editorialName = "";
    } else {
      editorialName = tipo;
    }
    openDocumentEditor();
  }

  function openAttachmentPanel(panel) {
    editor.hidden = true;
    documentTypePanel.hidden = true;
    upload.hidden = true;
    attachmentEditor.hidden = true;
    content.replaceChildren(panel);
    panel.hidden = false;
  }

  function showStatusEditor() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const statuses = EDITABLE_PROCESS_STATUSES;
    content.innerHTML = `<div class="viewer-head"><div><h3>Status do processo</h3><p>Selecione a nova situação do processo.</p></div></div><form id="process-status-form" class="status-editor"><label class="form-field" for="process-status">Status<select class="field-control" id="process-status" name="situacao" required>${statuses.map(value => `<option value="${escapeHtml(value)}" ${p.situacao === value ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}</select></label><div class="form-actions"><button class="primary-button" type="submit">Salvar status</button></div></form>`;
  }

  function showPrivacyEditor() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const accessLevels = [
      ["publico", "Público", "Todos os setores e mesas podem visualizar."],
      ["restrito", "Restrito", "O setor de criação e a mesa atual podem visualizar."],
      ["privado", "Privado", "Somente a mesa atual pode visualizar."]
    ];
    content.innerHTML = `<div class="viewer-head"><div><h3>Privacidade do processo</h3><p>Escolha quem pode visualizar este processo. A alteração será registrada no andamento.</p></div></div><form id="process-privacy-form" class="status-editor"><fieldset class="privacy-level-options"><legend>Nível de acesso</legend>${accessLevels.map(([value, label, description]) => `<label class="privacy-level-option"><input type="radio" name="nivel_acesso" value="${value}" ${p.nivel_acesso === value ? "checked" : ""} required><span class="privacy-level-dot" aria-hidden="true"></span><span><strong>${label}</strong><small>${description}</small></span></label>`).join("")}</fieldset><div class="form-actions"><button class="primary-button" type="submit">Salvar privacidade</button></div></form>`;
  }

  async function showExclusiveAccess(termo = "", campo = "nome") {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    content.innerHTML = '<div class="viewer-head"><div><h3>Acesso exclusivo</h3><p>Carregando pessoas com acesso ao processo...</p></div></div>';
    try {
      const [acessos, usuarios] = await Promise.all([
        api(`/processos/${processId}/acesso-exclusivo`, { cache: "no-store" }),
        termo.trim()
          ? api(`/processos/${processId}/acesso-exclusivo/usuarios?${new URLSearchParams({ campo, termo: termo.trim() })}`, { cache: "no-store" })
          : Promise.resolve([])
      ]);
      const perfis = { 1: "Funcionário", 2: "Administrador", 3: "Gestor" };
      const listaAcessos = acessos.length
        ? `<div class="exclusive-access-list">${acessos.map(usuario => `<article class="exclusive-access-row"><div><strong>${escapeHtml(usuario.nome)}</strong><small>${escapeHtml(usuario.email)} · ${escapeHtml(usuario.setor || "Sem setor")} · ${escapeHtml(perfis[usuario.perfil] || "Usuário")}</small></div><button class="secondary-button" type="button" data-exclusive-revoke="${Number(usuario.usuario_id)}">Revogar acesso</button></article>`).join("")}</div>`
        : '<div class="empty-state">Ninguém recebeu acesso exclusivo a este processo.</div>';
      const resultados = usuarios.length
        ? `<div class="exclusive-access-list">${usuarios.map(usuario => `<article class="exclusive-access-row"><div><strong>${escapeHtml(usuario.nome)}</strong><small>${escapeHtml(usuario.email)} · ${escapeHtml(usuario.setor)} · ${escapeHtml(usuario.perfil)}</small></div><button class="primary-button" type="button" data-exclusive-grant="${Number(usuario.id)}">Conceder acesso</button></article>`).join("")}</div>`
        : (termo.trim() ? '<div class="empty-state">Nenhum usuário encontrado.</div>' : "");
      content.innerHTML = `<div class="viewer-head"><div><h3>Acesso exclusivo</h3><p>Conceda edição do processo a uma pessoa de qualquer setor. O acesso e a revogação ficam registrados no andamento.</p></div></div><form id="exclusive-access-search" class="exclusive-access-search"><label class="form-field" for="exclusive-search-field">Pesquisar por<select class="field-control" id="exclusive-search-field" name="campo"><option value="nome" ${campo === "nome" ? "selected" : ""}>Nome</option><option value="email" ${campo === "email" ? "selected" : ""}>E-mail</option></select></label><label class="form-field" for="exclusive-search-term">Nome ou e-mail<input class="field-control" id="exclusive-search-term" name="termo" type="search" value="${escapeHtml(termo)}" placeholder="Digite para pesquisar" required></label><button class="primary-button" type="submit">Buscar usuário</button></form><section class="exclusive-access-section"><h4>Resultados da busca</h4>${resultados}</section><section class="exclusive-access-section"><h4>Pessoas com acesso exclusivo</h4>${listaAcessos}</section>`;
    } catch (error) { showToast(error.message); }
  }

  async function showTransferProcess(termo = "") {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    let setores = [];
    let erroBusca = "";
    if (termo.trim()) {
      try {
        setores = await api(`/processos/${processId}/setores-destino?${new URLSearchParams({ termo: termo.trim() })}`, { cache: "no-store" });
      } catch (error) { erroBusca = error.message; }
    }
    const resultados = erroBusca
      ? `<div class="empty-state">${escapeHtml(erroBusca)}</div>`
      : setores.length
        ? `<div class="transfer-sector-list">${setores.map(setor => `<article class="transfer-sector-row"><div><strong>${escapeHtml(setor.nome)}</strong><small>${Number(setor.mesas_disponiveis)} mesas disponíveis</small></div><button class="secondary-button" type="button" data-transfer-sector="${Number(setor.id)}">Escolher setor</button></article>`).join("")}</div>`
        : (termo.trim() ? '<div class="empty-state">Nenhum setor com mesas disponíveis encontrado.</div>' : '<div class="empty-state">Digite o nome do setor para buscar as mesas disponíveis.</div>');
    content.innerHTML = `<div class="viewer-head"><div><h3>Tramitar Processo</h3><p>Escolha o setor de destino e depois a mesa que receberá o processo ${escapeHtml(p.numero)}.</p></div></div><form id="transfer-sector-search" class="exclusive-access-search transfer-sector-search"><label class="form-field" for="transfer-sector-term">Nome do setor<input class="field-control" id="transfer-sector-term" name="termo" type="search" value="${escapeHtml(termo)}" placeholder="Digite o nome do setor" required></label><button class="primary-button" type="submit">Buscar setor</button></form><section class="exclusive-access-section"><h4>Setores encontrados</h4>${resultados}</section><section id="transfer-destination-panel" class="transfer-destination-panel"></section>`;
  }

  function showHistory() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const events = p.historico || [];
    content.innerHTML = `<div class="viewer-head"><div><h3>Andamento do processo</h3><p>${events.length} registros</p></div></div>${events.length ? `<div class="table-container"><table class="process-table"><thead><tr><th>Data/Hora</th><th>Usuário</th><th>Ação</th><th>Descrição</th></tr></thead><tbody>${events.map(e => `<tr><td>${escapeHtml(formatDate(e.criado_em))}</td><td>${escapeHtml(e.usuario)}</td><td>${escapeHtml(e.acao)}</td><td>${escapeHtml(e.descricao || "")}</td></tr>`).join("")}</tbody></table></div>` : '<div class="empty-state">Nenhum evento registrado.</div>'}`;
  }

  async function showComments() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    content.innerHTML = '<div class="viewer-head"><div><h3>Comentários</h3><p>Os comentários desta mesa ficam privados para as outras mesas.</p></div></div><div class="comments-list"><div class="empty-state">Carregando comentários...</div></div>';
    try {
      const comments = await api(`/processos/${processId}/comentarios`, { cache: "no-store" });
      const cards = comments.length
        ? comments.map(comment => `<article class="process-comment"><header><strong>${escapeHtml(comment.usuario)}</strong><time>${escapeHtml(formatDate(comment.criado_em))}</time></header><p>${escapeHtml(comment.texto)}</p></article>`).join("")
        : '<div class="empty-state">Nenhum comentário salvo nesta mesa.</div>';
      content.innerHTML = `<div class="viewer-head"><div><h3>Comentários</h3><p>Os comentários desta mesa ficam privados para as outras mesas.</p></div></div><div class="comments-list">${cards}</div><form id="process-comment-form" class="process-comment-form"><label class="form-field" for="process-comment-text">Novo comentário<textarea id="process-comment-text" name="texto" maxlength="5000" rows="4" placeholder="Escreva um comentário para esta mesa" required></textarea></label><div class="form-actions"><button class="primary-button" type="submit">Salvar comentário</button></div></form>`;
    } catch (error) { showToast(error.message); }
  }

  async function showMarkerOptions() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    content.innerHTML = `<div class="viewer-head"><div><h3>Marcadores do processo</h3></div></div><div class="form-actions marker-action-buttons"><button class="primary-button" type="button" data-marker-add>Adicionar marcador</button><button class="secondary-button" type="button" data-marker-history>Histórico de marcadores do processo</button></div><div id="marker-action-content" class="marker-action-content"></div>`;
    const panel = content.querySelector("#marker-action-content");
    content.querySelector("[data-marker-add]").onclick = async () => {
      try {
        const current = await api(`/processos/${processId}/marcadores/dados`);
        const all = current.opcoes || await api("/marcadores");
        panel.innerHTML = `<form id="process-marker-form"><div class="marker-check-list">${all.map(m => `<label class="marker-check"><input type="checkbox" value="${m.id}" ${current.marcadores.some(x => x.id === m.id) ? "checked" : ""}><span class="process-marker-icon" title="${escapeHtml(m.nome)}"><svg viewBox="0 0 24 24"><path fill="${escapeHtml(m.cor)}" fill-rule="evenodd" d="M2 2h10l10 10-10 10L2 12V2Zm4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></svg></span>${escapeHtml(m.nome)}</label>`).join("") || "Nenhum marcador cadastrado."}</div><button class="primary-button" type="submit">Salvar marcadores</button></form>`;
        panel.querySelector("form").onsubmit = async event => { event.preventDefault(); const marcador_ids = [...panel.querySelectorAll("input:checked")].map(x => Number(x.value)); try { await api(`/processos/${processId}/marcadores`, jsonOptions("PUT", { marcador_ids })); if (state.mesa?.id) await loadProcesses(state.mesa.id); showToast("Marcadores atualizados."); ctx.navigate("processo", { id: processId }); } catch (error) { showToast(error.message); } };
      } catch (error) { showToast(error.message); }
    };
    content.querySelector("[data-marker-history]").onclick = async () => {
      try { const data = await api(`/processos/${processId}/marcadores/dados`); const events = data.historico; panel.innerHTML = events.length ? `<div class="table-container"><table class="process-table"><thead><tr><th>Data/Hora</th><th>Usuário</th><th>Ação</th><th>Detalhes</th></tr></thead><tbody>${events.map(e => `<tr><td>${escapeHtml(formatDate(e.criado_em))}</td><td>${escapeHtml(e.usuario)}</td><td>${escapeHtml(e.acao)}</td><td>${escapeHtml(e.descricao)}</td></tr>`).join("")}</tbody></table></div>` : '<div class="empty-state">Nenhuma alteração de marcador neste processo.</div>'; } catch (error) { showToast(error.message); }
    };
  }

  async function showAddToBlock() {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    try {
      const [result, compatible] = await Promise.all([
        api(`/processos/${processId}/blocos-assinatura`, { cache: "no-store" }),
        api(`/processos/${processId}/documentos-para-bloco`, { cache: "no-store" })
      ]);
      const blocks = result.blocos || [];
      if (!blocks.length) {
        content.innerHTML = `<div class="viewer-head"><div><h3>Bloco de assinatura</h3><p>Os blocos disponíveis pertencem à mesa atual do processo: ${escapeHtml(result.mesa.nome)}.</p></div></div><form id="create-process-signature-block" class="status-editor"><label class="form-field">Nome do bloco<input class="field-control" name="nome" maxlength="100" required></label><label class="form-field">Descrição (opcional)<input class="field-control" name="descricao" maxlength="500"></label><div class="form-actions"><button class="primary-button" type="submit">Criar bloco nesta mesa</button></div></form>`;
        return;
      }
      const documentosNoBloco = compatible.filter(doc => doc.bloco_id && doc.block_document_id);
      const listaDocumentos = compatible.length
        ? `<fieldset class="block-document-checkboxes"><legend>Documentos compatíveis</legend>${compatible.map(doc => {
          const indisponivel = Boolean(doc.bloco_id || doc.assinada_em);
          const motivo = doc.assinada_em ? "Documento já assinado" : doc.bloco_nome ? `Já está no bloco ${doc.bloco_nome}` : "";
          return `<label class="block-document-option ${indisponivel ? "is-unavailable" : ""}"><input type="checkbox" name="documento_editorial_ids" value="${doc.id}" ${indisponivel ? "disabled" : ""}><span><strong>${escapeHtml(doc.tipo_documento)}</strong><small>${escapeHtml(doc.nome)}</small>${motivo ? `<small>${escapeHtml(motivo)}</small>` : ""}</span></label>`;
        }).join("")}</fieldset>${compatible.every(doc => doc.bloco_id || doc.assinada_em) ? '<p class="help">Todos os documentos compatíveis já estão em um bloco ou foram assinados.</p>' : ""}<div class="form-actions"><button class="primary-button" type="submit">Adicionar selecionados ao bloco</button></div>`
        : `<div class="empty-state"><p>Sem documentos compatíveis.</p><button type="button" class="primary-button" data-create-document>Criar documento</button></div>`;
      const painelRemocao = documentosNoBloco.length
        ? `<section class="process-block-removal"><button class="secondary-button" type="button" data-toggle-block-removal>Remover documentos</button><div class="process-block-removal-list" data-block-removal-list hidden><fieldset class="block-document-checkboxes"><legend>Documentos neste bloco</legend>${documentosNoBloco.map(doc => `<label class="block-document-option"><input type="checkbox" value="${doc.block_document_id}" data-block-id="${doc.bloco_id}" name="documentos_remover"><span><strong>${escapeHtml(doc.tipo_documento)}</strong><small>${escapeHtml(doc.nome)} · ${escapeHtml(doc.bloco_nome)}</small></span></label>`).join("")}</fieldset><button class="secondary-button" type="button" data-remove-from-process-block>Remover selecionados</button></div></section>`
        : "";
      content.innerHTML = `<div class="viewer-head"><div><h3>Bloco de assinatura</h3><p>Selecione um bloco e documentos compatíveis para adicionar.</p></div></div><form id="add-to-block-form" class="status-editor"><label class="form-field">Selecionar Bloco<select class="field-control" name="bloco_id" required>${blocks.map(block => `<option value="${block.id}">${escapeHtml(block.nome)}${block.gerente_nome ? ` · Gerente: ${escapeHtml(block.gerente_nome)}` : " · Sem gerente"}</option>`).join("")}</select></label>${listaDocumentos}</form>${painelRemocao}`;
    } catch (error) { showToast(error.message); }
  }

  async function openFile(id) {
    upload.hidden = true; attachmentEditor.hidden = true; documentTypePanel.hidden = true; editor.hidden = true;
    const doc = p.documentos.find(d => d.id === Number(id));
    if (!doc) return;
    const url = `/documentos/${doc.id}/preview`;
    const downloadUrl = `/documentos/${doc.id}/download`;
    const editorial = p.documentos_editoriais.find(d => Number(d.pdf_documento_id) === Number(doc.id));
    const editButton = doc.pode_editar ? (editorial
      ? `<button class="primary-button" type="button" data-edit-editorial="${editorial.id}">Editar documento</button>`
      : `<button class="primary-button" type="button" data-edit-file="${doc.id}">Editar anexo</button>`) : "";
    content.innerHTML = `<div class="viewer-head"><div><h3>${escapeHtml(doc.nome)}</h3><p>Enviado por ${escapeHtml(doc.enviado_por)} · ${escapeHtml(formatDate(doc.criado_em))}</p></div><div class="preview-actions"><a class="secondary-button" href="${downloadUrl}" download>Baixar</a>${editButton}</div></div><div class="preview-body" id="file-preview"><div class="empty-state">Carregando prévia...</div></div>`;
    const preview = content.querySelector("#file-preview");
    try {
      const response = await fetch(url, { credentials: "same-origin" });
      if (!response.ok) throw new Error("Não foi possível abrir a prévia deste arquivo.");
      const type = response.headers.get("content-type") || "";
      if (!type.includes("application/json")) {
        preview.innerHTML = `<iframe class="document-frame" title="Prévia de ${escapeHtml(doc.nome)}" src="${url}"></iframe>`;
        return;
      }
      const data = await response.json();
      if (data.kind === "spreadsheet") {
        const table = document.createElement("table"); table.className = "preview-table";
        for (const row of data.rows || []) { const tr = document.createElement("tr"); for (const value of row) { const cell = document.createElement("td"); cell.textContent = value ?? ""; tr.append(cell); } table.append(tr); }
        preview.replaceChildren(); const title = document.createElement("h4"); title.textContent = data.sheet || "Planilha"; preview.append(title, table);
      } else if (data.kind === "archive") {
        const table = document.createElement("table"); table.className = "preview-table";
        const head = document.createElement("tr"); ["Arquivo", "Tamanho", "Compactado"].forEach(label => { const th = document.createElement("th"); th.textContent = label; head.append(th); }); table.append(head);
        for (const item of data.entries || []) { const tr = document.createElement("tr"); [item.name, formatSize(item.size), formatSize(item.compressed_size)].forEach(value => { const td = document.createElement("td"); td.textContent = value; tr.append(td); }); table.append(tr); }
        preview.replaceChildren(table);
      } else if (data.kind === "text") {
        const pre = document.createElement("pre"); pre.className = "text-preview"; pre.textContent = data.text || ""; preview.replaceChildren(pre);
      } else {
        const message = document.createElement("div"); message.className = "empty-state"; message.textContent = data.message || "Não há prévia disponível para este formato."; preview.replaceChildren(message);
      }
      if (data.message) { const note = document.createElement("p"); note.className = "preview-note"; note.textContent = data.message; preview.append(note); }
    } catch (error) { preview.textContent = error.message; }
  }

  function formatSize(size = 0) { return size < 1024 ? `${size} B` : size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB` : `${(size / (1024 * 1024)).toFixed(1)} MB`; }

  function editAttachment(id) {
    const doc = p.documentos.find(d => d.id === Number(id));
    if (!doc) return;
    attachmentId = doc.id;
    attachmentEditor.elements.titulo.value = doc.nome;
    attachmentEditor.elements.arquivo.value = "";
    openAttachmentPanel(attachmentEditor);
    attachmentEditor.elements.titulo.focus();
  }

  async function editDocument(id) {
    try {
      const d = await api(`/documentos-editoriais/${id}`);
      editorialId = d.id;
      selectedDocumentType = d.tipo_documento || (["Despacho", "Termo de encerramento"].includes(d.nome) ? d.nome : "Arquivo");
      editorialName = d.nome;
      editorFileName.value = selectedDocumentType === "Arquivo" ? d.nome : "";
      horizontalMargin = Number(d.margem_horizontal) || 0;
      verticalMargin = Number(d.margem_vertical) || 0;
      editorBody.innerHTML = ["Despacho", "Termo de encerramento"].includes(selectedDocumentType)
        ? garantirNumeroDoProcesso(d.conteudo_html)
        : d.conteudo_html;
      renderEditorMargins();
      closeMarginControls();
      openDocumentEditor();
    } catch (error) { showToast(error.message); }
  }

  docs.addEventListener("click", event => {
    const linkedProcess = event.target.closest("[data-open-linked-process]");
    if (linkedProcess) {
      ctx.navigate("processo", { id: Number(linkedProcess.dataset.openLinkedProcess) });
      return;
    }
    const deleteButton = event.target.closest("[data-delete-document]");
    if (deleteButton) {
      if (!window.confirm("Remover este documento? Esta ação não pode ser desfeita.")) return;
      api(`/documentos/${deleteButton.dataset.deleteDocument}`, { method: "DELETE" })
        .then(result => { showToast(result.mensagem); ctx.navigate("processo", { id: processId }); })
        .catch(error => showToast(error.message));
      return;
    }
    const file = event.target.closest("[data-file]");
    if (file) openFile(file.dataset.file);
    const editFile = event.target.closest("[data-edit-file]");
    if (editFile) editAttachment(editFile.dataset.editFile);
    const editEditorial = event.target.closest("[data-edit-editorial]");
    if (editEditorial) editDocument(editEditorial.dataset.editEditorial);
  });
  relatedProcessesList.addEventListener("click", event => {
    const relatedProcess = event.target.closest("[data-open-related-process]");
    if (relatedProcess) ctx.navigate("processo", { id: Number(relatedProcess.dataset.openRelatedProcess) });
  });
  content.addEventListener("click", event => {
    const transferSector = event.target.closest("[data-transfer-sector]");
    if (transferSector) {
      (async () => {
        try {
          const mesas = await api(`/processos/${processId}/setores-destino/${Number(transferSector.dataset.transferSector)}/mesas`, { cache: "no-store" });
          const panel = content.querySelector("#transfer-destination-panel");
          if (!mesas.length) {
            panel.innerHTML = '<div class="empty-state">Este setor não possui outra mesa ativa para receber o processo.</div>';
            return;
          }
          panel.innerHTML = `<form id="transfer-process-form" class="status-editor"><label class="form-field" for="transfer-destination-table">Mesa de destino<select class="field-control" id="transfer-destination-table" name="mesa_destino_id" required><option value="">Selecione uma mesa</option>${mesas.map(mesa => `<option value="${Number(mesa.id)}">${escapeHtml(mesa.nome)}</option>`).join("")}</select></label><div class="form-actions"><button class="primary-button" type="submit">Confirmar tramitação</button></div></form>`;
        } catch (error) { showToast(error.message); }
      })();
      return;
    }
    const grantButton = event.target.closest("[data-exclusive-grant]");
    if (grantButton) {
      (async () => {
        try {
          const result = await api(`/processos/${processId}/acesso-exclusivo`, jsonOptions("POST", { usuario_id: Number(grantButton.dataset.exclusiveGrant) }));
          showToast(result.mensagem);
          await showExclusiveAccess(content.querySelector("#exclusive-search-term")?.value || "", content.querySelector("#exclusive-search-field")?.value || "nome");
        } catch (error) { showToast(error.message); }
      })();
      return;
    }
    const revokeButton = event.target.closest("[data-exclusive-revoke]");
    if (revokeButton) {
      if (!window.confirm("Revogar o acesso exclusivo desta pessoa?")) return;
      (async () => {
        try {
          const result = await api(`/processos/${processId}/acesso-exclusivo/${Number(revokeButton.dataset.exclusiveRevoke)}`, { method: "DELETE" });
          showToast(result.mensagem);
          await showExclusiveAccess(content.querySelector("#exclusive-search-term")?.value || "", content.querySelector("#exclusive-search-field")?.value || "nome");
        } catch (error) { showToast(error.message); }
      })();
      return;
    }
    if (event.target.closest("[data-toggle-block-removal]")) {
      const list = content.querySelector("[data-block-removal-list]");
      list.hidden = !list.hidden;
      return;
    }
    if (event.target.closest("[data-remove-from-process-block]")) {
      const selected = [...content.querySelectorAll('[name="documentos_remover"]:checked')];
      if (!selected.length) { showToast("Selecione ao menos um documento no bloco."); return; }
      if (!window.confirm(`Remover ${selected.length === 1 ? "este documento" : "estes documentos"} do bloco?`)) return;
      (async () => {
        try {
          for (const input of selected) {
            await api(`/processos/${processId}/blocos-assinatura/${Number(input.dataset.blockId)}/documentos/${Number(input.value)}`, { method: "DELETE" });
          }
          showToast(selected.length === 1 ? "Documento removido do bloco." : "Documentos removidos dos blocos.");
          ctx.navigate("processo", { id: processId });
        } catch (error) { showToast(error.message); }
      })();
      return;
    }
    if (event.target.closest("[data-create-document]")) {
      root.querySelector('[data-action="novo-documento"]').click();
      return;
    }
    const editFile = event.target.closest("[data-edit-file]");
    if (editFile) editAttachment(editFile.dataset.editFile);
    const editEditorial = event.target.closest("[data-edit-editorial]");
    if (editEditorial) editDocument(editEditorial.dataset.editEditorial);
  });
  content.addEventListener("submit", async event => {
    if (event.target.id === "conclude-process-form") {
      event.preventDefault();
      const confirmacao = new FormData(event.target).get("confirmacao");
      if (String(confirmacao || "").trim().toLocaleLowerCase("pt-BR") !== "concluir") return;
      try {
        const result = await api(`/processos/${processId}/concluir`, jsonOptions("POST", { confirmacao }));
        showToast(result.mensagem);
        if (state.mesa?.id) await loadProcesses(state.mesa.id);
        ctx.navigate("inicio");
      } catch (error) { showToast(error.message); }
      return;
    }
    if (event.target.id === "create-related-process-form") {
      event.preventDefault();
      const values = new FormData(event.target);
      try {
        const result = await api(`/processos/${processId}/relacionados`, jsonOptions("POST", {
          assunto: values.get("assunto"), descricao: values.get("descricao"),
          nivel_acesso: values.get("nivel_acesso")
        }));
        showToast(result.mensagem);
        if (state.mesa?.id) await loadProcesses(state.mesa.id);
        ctx.navigate("processo", { id: result.id });
      } catch (error) { showToast(error.message); }
      return;
    }
    if (event.target.id === "attach-process-form") {
      event.preventDefault();
      const processo_anexado_id = Number(new FormData(event.target).get("processo_anexado_id"));
      if (!processo_anexado_id) { showToast("Selecione um processo para anexar."); return; }
      try {
        const result = await api(`/processos/${processId}/anexados`, jsonOptions("POST", { processo_anexado_id }));
        showToast(result.mensagem);
        if (state.mesa?.id) await loadProcesses(state.mesa.id);
        ctx.navigate("processo", { id: processId });
      } catch (error) { showToast(error.message); }
      return;
    }
    if (event.target.id !== "add-to-block-form") return;
    event.preventDefault();
    const values = new FormData(event.target);
    const documento_editorial_ids = values.getAll("documento_editorial_ids").map(Number);
    if (!documento_editorial_ids.length) { showToast("Selecione ao menos um documento disponível."); return; }
    try {
      const result = await api(`/processos/${processId}/blocos-assinatura/${Number(values.get("bloco_id"))}/documentos`, jsonOptions("POST", {
        documento_editorial_ids
      }));
      showToast(result.mensagem);
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });
  content.addEventListener("submit", async event => {
    if (event.target.id !== "create-process-signature-block") return;
    event.preventDefault();
    const values = new FormData(event.target);
    try {
      await api(`/processos/${processId}/blocos-assinatura`, jsonOptions("POST", {
        nome: values.get("nome"), descricao: values.get("descricao")
      }));
      showToast("Bloco de assinatura criado na mesa do processo.");
      await showAddToBlock();
    } catch (error) { showToast(error.message); }
  });
  content.addEventListener("submit", async event => {
    if (event.target.id !== "exclusive-access-search") return;
    event.preventDefault();
    const values = new FormData(event.target);
    await showExclusiveAccess(values.get("termo"), values.get("campo"));
  });
  content.addEventListener("submit", async event => {
    if (event.target.id !== "transfer-sector-search") return;
    event.preventDefault();
    const termo = new FormData(event.target).get("termo");
    await showTransferProcess(termo);
  });
  content.addEventListener("submit", async event => {
    if (event.target.id !== "transfer-process-form") return;
    event.preventDefault();
    const mesa_destino_id = Number(new FormData(event.target).get("mesa_destino_id"));
    if (!mesa_destino_id) { showToast("Selecione uma mesa de destino."); return; }
    if (!window.confirm(`Tramitar o processo ${p.numero} para a mesa selecionada?`)) return;
    try {
      const result = await api(`/processos/${processId}/tramitacoes`, jsonOptions("POST", { mesa_destino_id }));
      showToast(result.mensagem);
      if (state.mesa?.id) await loadProcesses(state.mesa.id);
      ctx.navigate("inicio");
    } catch (error) { showToast(error.message); }
  });
  content.addEventListener("submit", async event => {
    if (event.target.id === "suspend-process-form") {
      event.preventDefault();
      const valor = new FormData(event.target).get("sobrestado_ate");
      if (!valor) return;
      try {
        const result = await api(`/processos/${processId}/sobrestamento`, jsonOptions("POST", { sobrestado_ate: new Date(valor).toISOString() }));
        showToast(result.mensagem);
        ctx.navigate("processo", { id: processId });
      } catch (error) { showToast(error.message); }
      return;
    }
    if (event.target.id === "process-comment-form") {
      event.preventDefault();
      const texto = new FormData(event.target).get("texto");
      try {
        await api(`/processos/${processId}/comentarios`, jsonOptions("POST", { texto }));
        showToast("Comentário salvo nesta mesa.");
        await showComments();
      } catch (error) { showToast(error.message); }
      return;
    }
    if (event.target.id !== "process-status-form") return;
    event.preventDefault();
    const situacao = new FormData(event.target).get("situacao");
    try {
      await api(`/processos/${processId}/situacao`, jsonOptions("PATCH", { situacao }));
      showToast("Status do processo atualizado.");
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });
  content.addEventListener("submit", async event => {
    if (event.target.id !== "process-privacy-form") return;
    event.preventDefault();
    const nivel_acesso = new FormData(event.target).get("nivel_acesso");
    try {
      const result = await api(`/processos/${processId}/nivel-acesso`, jsonOptions("PATCH", { nivel_acesso }));
      showToast(result.mensagem);
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });
  root.querySelector(".process-actions").addEventListener("click", event => {
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (sobrestado && !["consultar", "andamento", "remover-sobrestamento"].includes(action)) return;
    if (concluido && !["consultar", "andamento", "privacidade", "anexar-processo", "criar-relacionado"].includes(action)) return;
    if (somenteLeitura && ["novo-documento", "adicionar-bloco", "anexar", "marcadores", "status", "privacidade", "acesso-exclusivo", "tramitar"].includes(action)) return;
    if (acessoExclusivo && ["marcadores", "privacidade", "acesso-exclusivo", "tramitar"].includes(action)) return;
    if (action === "consultar") showDetails();
    if (action === "concluir" && mesaAtualSelecionada && !somenteLeitura && !sobrestado && !concluido) showConcludeConfirmation();
    if (action === "sobrestar" && mesaAtualSelecionada && !somenteLeitura) showSuspensionForm();
    if (action === "remover-sobrestamento" && sobrestado && mesaAtualSelecionada) {
      if (!window.confirm(`Remover o sobrestamento do processo ${p.numero}?`)) return;
      api(`/processos/${processId}/sobrestamento`, { method: "DELETE" })
        .then(async result => {
          showToast(result.mensagem);
          if (state.mesa?.id) await loadProcesses(state.mesa.id);
          ctx.navigate("processo", { id: processId });
        })
        .catch(error => showToast(error.message));
    }
    if (action === "marcadores") showMarkerOptions();
    if (action === "adicionar-bloco") showAddToBlock();
    if (action === "status") showStatusEditor();
    if (action === "privacidade") showPrivacyEditor();
    if (action === "acesso-exclusivo") showExclusiveAccess();
    if (action === "tramitar") showTransferProcess();
    if (action === "andamento") showHistory();
    if (action === "anexar-processo" && !somenteLeitura && !acessoExclusivo) showAttachProcess();
    if (action === "criar-relacionado" && !somenteLeitura && !acessoExclusivo) showCreateRelatedProcess();
    if (action === "desvincular-processo" && !somenteLeitura && !acessoExclusivo && processoVinculado) {
      if (!window.confirm(`Desvincular o processo ${p.numero} do processo ${p.vinculo_processo.processo_principal}?`)) return;
      api(`/processos/${processId}/vinculo`, { method: "DELETE" })
        .then(async result => {
          showToast(result.mensagem);
          if (state.mesa?.id) await loadProcesses(state.mesa.id);
          ctx.navigate("processo", { id: processId });
        })
        .catch(error => showToast(error.message));
    }
    if (action === "comentarios" && mesaAtualSelecionada && !somenteLeitura) showComments();
    if (action === "anexar") {
      if (upload.hidden || !content.contains(upload)) {
        upload.reset();
        openAttachmentPanel(upload);
        upload.elements.titulo.focus();
      }
    }
    if (action === "novo-documento") {
      editorialId = null;
      editorialName = "";
      selectedDocumentType = "";
      editorFileName.value = "";
      horizontalMargin = DOIS_PIXELS_EM_CM;
      verticalMargin = DOIS_PIXELS_EM_CM;
      editorBody.innerHTML = "";
      renderEditorMargins();
      closeMarginControls();
      upload.hidden = true; attachmentEditor.hidden = true; editor.hidden = true;
      content.replaceChildren(documentTypePanel);
      documentTypePanel.hidden = false;
    }
  });

  documentTypePanel.addEventListener("click", event => {
    const preset = event.target.closest("[data-document-name]");
    if (preset) {
      selecionarTipoDocumento(preset.dataset.documentName);
      if (preset.dataset.documentName === "Arquivo") editorFileName.focus();
      return;
    }
  });
  editorFileName.addEventListener("input", () => { editorialName = editorFileName.value.trim(); });

  upload.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(upload);
    try {
      await api(`/processos/${processId}/documentos`, { method: "POST", body: data });
      showToast("Arquivo anexado.");
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });
  root.querySelector("[data-cancel-upload]").addEventListener("click", showDetails);
  root.querySelector("[data-cancel-edit-attachment]").addEventListener("click", showDetails);
  attachmentEditor.addEventListener("submit", async event => {
    event.preventDefault();
    if (!attachmentId) return;
    try {
      await api(`/documentos/${attachmentId}`, { method: "PUT", body: new FormData(attachmentEditor) });
      showToast("Anexo atualizado.");
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });

  let savedRange = null;
  const editorToolbar = editor.querySelector("#editor-toolbar");
  function saveEditorRange() {
    const selection = window.getSelection();
    if (selection.rangeCount && editorBody.contains(selection.anchorNode)) {
      savedRange = selection.getRangeAt(0).cloneRange();
    }
  }
  function restoreEditorRange() {
    editorBody.focus();
    if (!savedRange || !editorBody.contains(savedRange.commonAncestorContainer)) return;
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(savedRange);
  }
  editorToolbar.addEventListener("mousedown", event => {
    if (event.target.closest('input[type="color"]')) {
      saveEditorRange();
      return;
    }
    if (event.target.closest("select")) {
      saveEditorRange();
      return;
    }
    if (event.target.closest("button")) {
      saveEditorRange();
      event.preventDefault();
    }
  });
  editorToolbar.querySelectorAll("[data-cmd]").forEach(button => {
    button.addEventListener("click", () => {
      restoreEditorRange();
      document.execCommand(button.dataset.cmd, false, button.dataset.value || null);
      saveEditorRange();
    });
  });
  editorToolbar.querySelectorAll("[data-align]").forEach(button => {
    button.addEventListener("click", () => {
      restoreEditorRange();
      const alignment = button.dataset.align;
      const command = { left: "justifyLeft", center: "justifyCenter", right: "justifyRight" }[alignment];
      document.execCommand(command, false, null);
      const selection = window.getSelection();
      if (selection.rangeCount) {
        const range = selection.getRangeAt(0);
        const selectedBlocks = [...editorBody.querySelectorAll("p,div,h1,h2,h3,h4,blockquote,li,pre")].filter(block => {
          try { return range.intersectsNode(block); } catch { return false; }
        });
        for (const block of selectedBlocks) block.style.textAlign = alignment;
        const selectedImages = [...editorBody.querySelectorAll("img")].filter(image => {
          try { return range.intersectsNode(image); } catch { return false; }
        });
        for (const image of selectedImages) {
          let block = image.parentElement?.closest("p,div,h1,h2,h3,h4,blockquote,li,pre");
          if (!block || block === editorBody) {
            block = document.createElement("p");
            image.parentNode.insertBefore(block, image);
            block.append(image);
          }
          block.style.textAlign = alignment;
        }
        savedRange = range.cloneRange();
      }
    });
  });
  editorToolbar.querySelector("#editor-font-size").addEventListener("change", event => {
    const fontSize = event.target.value;
    if (!fontSize) return;
    restoreEditorRange();
    const selection = window.getSelection();
    if (!selection.rangeCount || selection.getRangeAt(0).collapsed) {
      showToast("Selecione o texto para definir o tamanho da fonte.");
      event.target.value = "";
      return;
    }
    document.execCommand("fontSize", false, "7");
    editorBody.querySelectorAll('font[size="7"]').forEach(font => {
      const span = document.createElement("span");
      span.style.fontSize = `${fontSize}pt`;
      while (font.firstChild) span.append(font.firstChild);
      font.replaceWith(span);
    });
    event.target.value = "";
    saveEditorRange();
  });
  editorToolbar.querySelector("#editor-text-color").addEventListener("change", event => {
    restoreEditorRange();
    document.execCommand("foreColor", false, event.target.value);
    editorBody.querySelectorAll("font[color]").forEach(font => {
      const span = document.createElement("span");
      span.style.color = font.getAttribute("color");
      while (font.firstChild) span.append(font.firstChild);
      font.replaceWith(span);
    });
    saveEditorRange();
  });
  root.querySelectorAll("[data-margin-toggle]").forEach(button => {
    button.addEventListener("click", () => {
      const control = root.querySelector(`#${button.getAttribute("aria-controls")}`);
      control.hidden = !control.hidden;
      button.setAttribute("aria-expanded", String(!control.hidden));
    });
  });
  horizontalMarginInput.addEventListener("input", event => {
    horizontalMargin = Number(event.target.value) * 2.54 / 96;
    renderEditorMargins();
  });
  verticalMarginInput.addEventListener("input", event => {
    verticalMargin = Number(event.target.value);
    renderEditorMargins();
  });
  const imageButton = root.querySelector("#insert-image");
  const imageFile = root.querySelector("#image-file");
  imageButton.addEventListener("mousedown", event => {
    event.preventDefault();
    const selection = window.getSelection();
    if (selection.rangeCount && editorBody.contains(selection.anchorNode)) savedRange = selection.getRangeAt(0).cloneRange();
  });
  imageButton.addEventListener("click", () => imageFile.click());
  imageFile.addEventListener("change", async event => {
    const file = event.target.files?.[0];
    if (!file) return;
    const allowed = ["image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp"].includes(file.type);
    if (!allowed || file.size > 20 * 1024 * 1024) {
      showToast(!allowed ? "Use uma imagem PNG, JPG/JPEG, GIF ou WebP." : "A imagem excede o limite de 20 MB.");
      imageFile.value = "";
      return;
    }
    try {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, 1600 / bitmap.width, 1600 / bitmap.height);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext("2d");
      const type = file.type === "image/png" ? "image/png" : "image/jpeg";
      if (type === "image/jpeg") { context.fillStyle = "#fff"; context.fillRect(0, 0, canvas.width, canvas.height); }
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close();
      const blob = await new Promise((resolve, reject) => canvas.toBlob(value => value ? resolve(value) : reject(new Error("Não foi possível preparar a imagem.")), type, 0.82));
      if (blob.size > 4 * 1024 * 1024) throw new Error("A imagem continua grande após a otimização. Escolha uma imagem menor.");
      const dataUrl = await new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = () => reject(new Error("Não foi possível ler a imagem.")); reader.readAsDataURL(blob); });
      const image = document.createElement("img");
      image.src = dataUrl; image.alt = file.name; image.style.maxWidth = "100%";
      editorBody.focus();
      const selection = window.getSelection();
      if (savedRange) { selection.removeAllRanges(); selection.addRange(savedRange); }
      if (selection.rangeCount && editorBody.contains(selection.anchorNode)) {
        const range = selection.getRangeAt(0); range.deleteContents(); range.insertNode(image); range.setStartAfter(image); range.collapse(true);
        selection.removeAllRanges(); selection.addRange(range); savedRange = range.cloneRange();
      } else editorBody.append(image);
    } catch (error) { showToast(error.message); }
    finally { imageFile.value = ""; }
  });
  root.querySelector("#cancel-editor").addEventListener("click", showDetails);
  backToDocumentTypes.addEventListener("click", () => {
    content.replaceChildren(documentTypePanel);
    documentTypePanel.hidden = false;
  });
  root.querySelector("#save-editor").addEventListener("click", async () => {
    const nome = selectedDocumentType === "Arquivo" ? editorFileName.value.trim() : editorialName.trim();
    const corpo = editorBody;
    if (!nome) return showToast(selectedDocumentType === "Arquivo" ? "Informe o nome do arquivo." : "Informe o tipo do documento.");
    if (!corpo.innerText.trim() && !corpo.querySelector("img")) return showToast("Escreva o conteúdo do documento antes de salvar.");
    const conteudoHtml = ["Despacho", "Termo de encerramento"].includes(selectedDocumentType)
      ? garantirNumeroDoProcesso(corpo.innerHTML)
      : corpo.innerHTML;
    const body = { nome, conteudo_html: conteudoHtml,
      margem_horizontal: horizontalMargin, margem_vertical: verticalMargin,
      tipo_documento: selectedDocumentType || "Arquivo" };
    try {
      const result = editorialId
        ? await api(`/documentos-editoriais/${editorialId}`, jsonOptions("PUT", body))
        : await api(`/processos/${processId}/documentos-editoriais`, jsonOptions("POST", body));
      showToast(result.mensagem);
      ctx.navigate("processo", { id: processId });
    } catch (error) { showToast(error.message); }
  });

  renderDocs();
  renderRelatedProcesses();
  if (params.documentId) openFile(params.documentId);
  else showDetails();
}

