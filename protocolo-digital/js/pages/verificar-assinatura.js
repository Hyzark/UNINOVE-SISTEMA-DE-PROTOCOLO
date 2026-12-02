import { api, escapeHtml, jsonOptions } from "../api.js";

export function init(root) {
  const form = root.querySelector("#signature-verification-form");
  const input = root.querySelector("#signature-verification-code");
  const error = root.querySelector("#signature-verification-error");
  const result = root.querySelector("#signature-verification-result");
  const button = form.querySelector('button[type="submit"]');

  input.addEventListener("input", () => {
    input.value = input.value.replace(/\D/g, "").slice(0, 14);
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    error.hidden = true;
    result.hidden = true;
    if (!/^\d{14}$/.test(input.value)) {
      error.textContent = "Informe um código válido com 14 dígitos.";
      error.hidden = false;
      return;
    }
    button.disabled = true;
    button.textContent = "Verificando...";
    try {
      const signature = await api("/assinaturas/verificar", jsonOptions("POST", { codigo: input.value }));
      result.innerHTML = `
        <div class="signature-verification-result-heading"><span aria-hidden="true">✓</span><h3>Assinatura autêntica</h3></div>
        <dl class="signature-verification-details">
          <dt>Assinado por</dt><dd>${escapeHtml(signature.nome)}</dd>
          <dt>Data</dt><dd>${escapeHtml(signature.data)}</dd>
          <dt>Hora de Brasília</dt><dd>${escapeHtml(signature.hora)}</dd>
          <dt>Tipo de documento</dt><dd>${escapeHtml(signature.tipo_documento)}</dd>
          <dt>Bloco de assinatura</dt><dd>${escapeHtml(signature.bloco)}</dd>
          <dt>Processo</dt><dd>${escapeHtml(signature.processo)}</dd>
        </dl>`;
      result.hidden = false;
    } catch (verificationError) {
      error.textContent = verificationError.message || "Código inválido ou não encontrado.";
      error.hidden = false;
    } finally {
      button.disabled = false;
      button.textContent = "Verificar assinatura";
    }
  });
}
