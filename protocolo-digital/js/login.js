import { bindPasswordVisibility } from "./password-visibility.js?v=password-visibility-1";

bindPasswordVisibility(document);

const form = document.getElementById("login-form");
const message = document.getElementById("login-message");

form.addEventListener("submit", async event => {
  event.preventDefault();
  message.hidden = true;
  sessionStorage.removeItem("pd-first-login-password-notice");
  const data = new FormData(form);
  try {
    const response = await fetch("/login", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: data.get("email").trim(), senha: data.get("senha") })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Não foi possível entrar.");
    if (result.primeiro_login) sessionStorage.setItem("pd-first-login-password-notice", "1");
    window.location.assign("/sistema");
  } catch (error) {
    message.textContent = error.message;
    message.hidden = false;
  }
});
