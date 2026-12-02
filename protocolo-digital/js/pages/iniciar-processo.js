import { api, jsonOptions, showToast } from "../api.js";

export function init(root, ctx) {
  const form = root.querySelector("#request-form");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(form);
    try {
      const result = await api("/processos", jsonOptions("POST", {
        assunto: data.get("assunto"), descricao: data.get("descricao"),
        nivel_acesso: data.get("nivel_acesso")
      }));
      showToast(`Processo ${result.numero} criado.`);
      ctx.navigate("processo", { id: result.id });
    } catch (error) { showToast(error.message); }
  });
}
