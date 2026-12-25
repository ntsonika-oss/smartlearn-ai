import {
  loginWithEmail,
  mapFirebaseAuthError,
  requestPasswordReset,
  waitForAuthState,
} from "../services/auth.js";
import { api } from "../services/api.js";
import { renderIcons } from "../components/ui.js";
import { isValidEmail, validateRequired } from "../utils/validate.js";

renderIcons();

const configWarn = document.getElementById("config-warning");
const errorEl = document.getElementById("auth-error");
const successEl = document.getElementById("auth-success");
const resetPanel = document.getElementById("reset-panel");

function showError(msg) {
  errorEl.textContent = msg;
  errorEl.classList.remove("hidden");
  successEl.classList.add("hidden");
}

function showSuccess(msg) {
  successEl.textContent = msg;
  successEl.classList.remove("hidden");
  errorEl.classList.add("hidden");
}

(async () => {
  const state = await waitForAuthState();
  if (!state.configured) {
    configWarn.textContent =
      "Firebase Web SDK is not configured yet. Copy frontend/js/config/env.example.js to frontend/js/config/env.js and add your Firebase Web App credentials.";
    configWarn.classList.remove("hidden");
  } else if (state.user) {
    window.location.href = "./dashboard.html";
  }
})();

document.getElementById("toggle-password-btn")?.addEventListener("click", (e) => {
  const input = document.getElementById("login-password");
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  e.currentTarget.textContent = show ? "Hide" : "Show";
  e.currentTarget.setAttribute("aria-label", show ? "Hide password" : "Show password");
});

document.getElementById("login-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  errorEl.classList.add("hidden");

  const email = document.getElementById("login-email").value.trim();
  const password = document.getElementById("login-password").value;

  if (!isValidEmail(email)) {
    return showError("Please enter a valid email address.");
  }
  const passErr = validateRequired(password, "Password");
  if (passErr) return showError(passErr);

  const btn = document.getElementById("login-submit-btn");
  btn.disabled = true;
  btn.textContent = "Signing in...";

  try {
    await loginWithEmail(email, password);
    try {
      await api.post("/auth/sync", {});
    } catch {
      // Dashboard shell calls /auth/me with cold-start retries if backend is waking up
    }
    window.location.href = "./dashboard.html";
  } catch (err) {
    showError(mapFirebaseAuthError(err));
    btn.disabled = false;
    btn.textContent = "Sign In";
  }
});

document.getElementById("forgot-password-trigger")?.addEventListener("click", () => {
  resetPanel.classList.toggle("hidden");
  const currentEmail = document.getElementById("login-email").value;
  if (currentEmail) {
    document.getElementById("reset-email").value = currentEmail;
  }
});

document.getElementById("cancel-reset-btn")?.addEventListener("click", () => {
  resetPanel.classList.add("hidden");
});

document.getElementById("send-reset-btn")?.addEventListener("click", async () => {
  const email = document.getElementById("reset-email").value;
  if (!isValidEmail(email)) {
    return showError("Enter a valid email address for password reset.");
  }
  const btn = document.getElementById("send-reset-btn");
  btn.disabled = true;
  try {
    await requestPasswordReset(email);
    showSuccess("Password reset email sent. Check your inbox and spam folder.");
    resetPanel.classList.add("hidden");
  } catch (err) {
    showError(mapFirebaseAuthError(err));
  } finally {
    btn.disabled = false;
  }
});
