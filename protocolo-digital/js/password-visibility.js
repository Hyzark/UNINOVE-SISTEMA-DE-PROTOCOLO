const boundRoots = new WeakSet();

const eyeIcon = `
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
    <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"></path>
    <circle cx="12" cy="12" r="3"></circle>
  </svg>`;

const eyeOffIcon = `
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
    <path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8"></path>
    <path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.1 3.8M6.2 6.2C3.5 8 2 12 2 12s3.6 7 10 7c1.3 0 2.5-.3 3.5-.7"></path>
  </svg>`;

export function bindPasswordVisibility(root = document) {
  if (!root || boundRoots.has(root)) return;
  boundRoots.add(root);
  root.addEventListener("click", event => {
    const button = event.target.closest("[data-password-toggle]");
    if (!button || !root.contains(button)) return;
    const input = button.closest(".password-input")?.querySelector("input");
    if (!input) return;
    const visible = input.type === "password";
    input.type = visible ? "text" : "password";
    button.setAttribute("aria-pressed", String(visible));
    button.setAttribute("aria-label", visible ? "Ocultar senha" : "Mostrar senha");
    button.title = visible ? "Ocultar senha" : "Mostrar senha";
    button.innerHTML = visible ? eyeOffIcon : eyeIcon;
  });
}
