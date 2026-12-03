import { api } from "./api.js?v=password-policy-1";
import { state } from "./state.js";

const pageContent = document.getElementById("page-content");
const pageTitle = document.getElementById("page-title");
const pageSubtitle = document.getElementById("page-subtitle");
const pages = {
  "inicio": { title: "Processos", subtitle: () => `Processos da mesa ${state.mesa?.nome || ""}.`, logic: true },
  "marcadores": { title: "Marcadores", subtitle: "Organize e filtre processos com etiquetas visuais.", logic: true },
  "blocos-assinatura": { title: () => state.user?.perfil === "funcionario" ? "Criar Bloco" : "Acessar Bloco", subtitle: "Organize documentos por mesa para assinatura.", logic: true },
  "verificar-assinatura": { title: "Verificar Assinatura", subtitle: "Consulte a autenticidade de uma assinatura eletrônica.", logic: true },
  "resultados-busca": { title: "Resultados da busca", subtitle: () => `Resultados para “${state.searchTerm}” nos processos que você pode visualizar.`, logic: true },
  "processo": { title: "Processo", subtitle: "Detalhes, documentos e histórico.", logic: true },
  "iniciar-processo": { title: "Iniciar Processo", subtitle: "Registre um processo na mesa selecionada.", logic: true },
  "criar-mesa": { title: "Criar mesa", subtitle: () => `Nova mesa para o setor ${state.user?.setor || ""}.`, logic: true },
  "criar-setor": { title: "Criar setor", subtitle: "Cadastre um novo setor no sistema.", logic: true },
  "adicionar-funcionario": { title: "Adicionar funcionário", subtitle: "Cadastre um funcionário ou gerente para um setor.", logic: true },
  "configuracoes": { title: "Configurações", subtitle: "Preferências de aparência.", logic: true },
  "perfil": { title: "Perfil", subtitle: "Dados da sua conta e do setor.", logic: true }
};
let navigationId = 0;

const routeForPage = (name, params = {}) => {
  const routes = {
    "inicio": "/sistema/processos",
    "marcadores": "/sistema/marcadores",
    "blocos-assinatura": "/sistema/blocos-assinatura",
    "verificar-assinatura": "/sistema/verificar-assinatura",
    "resultados-busca": `/sistema/busca?termo=${encodeURIComponent(params.termo || state.searchTerm || "")}`,
    "iniciar-processo": "/sistema/processos/novo",
    "criar-mesa": "/sistema/mesas/nova",
    "criar-setor": "/sistema/setores/novo",
    "adicionar-funcionario": "/sistema/usuarios/novo",
    "configuracoes": "/sistema/configuracoes",
    "perfil": "/sistema/perfil"
  };
  if (name === "processo") {
    const id = Number(params.id);
    if (!Number.isInteger(id) || id <= 0) return "/sistema/processos";
    const query = params.documentId ? `?documento=${encodeURIComponent(params.documentId)}` : "";
    return `/sistema/processos/${id}${query}`;
  }
  return routes[name] || "/sistema/processos";
};

function routeFromLocation() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/sistema";
  const query = new URLSearchParams(window.location.search);
  const staticRoutes = {
    "/sistema": ["inicio", {}],
    "/sistema/processos": ["inicio", {}],
    "/sistema/marcadores": ["marcadores", {}],
    "/sistema/blocos-assinatura": ["blocos-assinatura", {}],
    "/sistema/verificar-assinatura": ["verificar-assinatura", {}],
    "/sistema/processos/novo": ["iniciar-processo", {}],
    "/sistema/mesas/nova": ["criar-mesa", {}],
    "/sistema/setores/novo": ["criar-setor", {}],
    "/sistema/usuarios/novo": ["adicionar-funcionario", {}],
    "/sistema/configuracoes": ["configuracoes", {}],
    "/sistema/perfil": ["perfil", {}]
  };
  if (staticRoutes[path]) return { name: staticRoutes[path][0], params: staticRoutes[path][1] };
  if (path === "/sistema/busca") {
    return { name: "resultados-busca", params: { termo: query.get("termo") || "" } };
  }
  const processMatch = path.match(/^\/sistema\/processos\/(\d+)$/);
  if (processMatch) {
    const documentId = Number(query.get("documento"));
    return {
      name: "processo",
      params: { id: Number(processMatch[1]), ...(documentId > 0 ? { documentId } : {}) }
    };
  }
  return { name: "inicio", params: {}, replace: true };
}

async function loadTemplate(name) {
  const response = await fetch(`/protocolo/templates/${name}.html`, { cache: "no-store" });
  if (!response.ok) throw new Error("Tela indisponível.");
  return response.text();
}

export async function abrirPagina(name, params = {}, options = {}) {
  const page = pages[name];
  if (!page) return;
  const id = ++navigationId;
  const url = routeForPage(name, params);
  if (options.history !== false) {
    const method = window.location.pathname + window.location.search === url ? "replaceState" : "pushState";
    window.history[method]({ page: name, params }, "", url);
  }
  if (name === "resultados-busca") {
    const term = params.termo || state.searchTerm || "";
    state.searchTerm = term;
    if (term && (!state.searchResults?.length || state.searchResultsTerm !== term)) {
      try {
        state.searchResults = await api(`/processos/busca?termo=${encodeURIComponent(term)}`);
        state.searchResultsTerm = term;
      } catch (error) {
        state.searchResults = [];
        state.searchResultsTerm = term;
        console.error(error);
      }
    }
  }
  if (id !== navigationId) return;
  pageTitle.textContent = typeof page.title === "function" ? page.title(params) : page.title;
  pageSubtitle.textContent = typeof page.subtitle === "function" ? page.subtitle(params) : page.subtitle;
  document.querySelectorAll(".menu-item").forEach(item => item.classList.toggle("active", item.dataset.page === name));
  try {
    const [html, module] = await Promise.all([
      loadTemplate(name), page.logic ? import(`/protocolo/js/pages/${name}.js?v=password-visibility-1`) : null
    ]);
    if (id !== navigationId) return;
    pageContent.innerHTML = html;
    if (module) await module.init(pageContent, { navigate: abrirPagina }, params);
  } catch (error) {
    if (id !== navigationId) return;
    console.error(error);
    pageContent.innerHTML = `<div class="empty-state">${error.message || "Não foi possível carregar esta tela."}</div>`;
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

export async function abrirRotaAtual() {
  const route = routeFromLocation();
  const canonical = routeForPage(route.name, route.params);
  if (route.replace || window.location.pathname + window.location.search !== canonical) {
    window.history.replaceState({ page: route.name, params: route.params }, "", canonical);
  }
  await abrirPagina(route.name, route.params, { history: false });
}


