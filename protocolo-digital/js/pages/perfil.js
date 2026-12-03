import { state } from "../state.js";
import { api, jsonOptions, showToast } from "../api.js?v=password-policy-1";
import { bindPasswordVisibility } from "../password-visibility.js?v=password-visibility-1";

export function init(root) {
  bindPasswordVisibility(root);
  const user = state.user;
  if (!user) return;
  root.querySelector("#profile-name").textContent = user.nome || "—";
  root.querySelector("#profile-email").textContent = user.email || "—";
  root.querySelector("#profile-sector").textContent = user.setor || "—";
  root.querySelector("#profile-role").textContent = ({ admin: "Administrador", gerente: "Gerente", funcionario: "Funcionário" })[user.perfil] || "Usuário";
  root.querySelector("#profile-avatar").textContent = (user.nome || "?").trim().slice(0, 1).toLocaleUpperCase("pt-BR");
  root.querySelector('[data-bind="mesa"]').textContent = state.mesa?.nome || "Nenhuma mesa selecionada";

  const form = root.querySelector("#password-change-form");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(form);
    const currentPassword = data.get("senha_atual");
    const newPassword = data.get("nova_senha");
    const confirmation = data.get("confirmacao_senha");
    const chars = Array.from(newPassword);
    const hasUppercase = chars.some(char => char.toLocaleUpperCase("pt-BR") === char && char.toLocaleLowerCase("pt-BR") !== char);
    const hasNumber = /\p{N}/u.test(newPassword);
    const hasSpecial = /[^\p{L}\p{N}\s]/u.test(newPassword);
    if (chars.length < 12 || !hasUppercase || !hasNumber || !hasSpecial) {
      showToast("A nova senha deve ter 12 caracteres, uma letra maiúscula, um número e um caractere especial.");
      return;
    }
    if (newPassword !== confirmation) {
      showToast("A confirmação não corresponde à nova senha.");
      return;
    }
    try {
      const result = await api("/senha", jsonOptions("POST", {
        senha_atual: currentPassword,
        nova_senha: newPassword,
        confirmacao_senha: confirmation
      }));
      form.reset();
      showToast(result.mensagem || "Senha alterada com sucesso.");
    } catch (error) { showToast(error.message); }
  });
}
