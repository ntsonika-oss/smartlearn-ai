import {
  mapFirebaseAuthError,
  registerWithEmail,
  waitForAuthState,
} from "../services/auth.js";
import { api } from "../services/api.js";
import { renderIcons } from "../components/ui.js";
import { isValidEmail, validatePassword, validateRequired } from "../utils/validate.js";

renderIcons();

const configWarn = document.getElementById("config-warning");
const errorEl = document.getElementById("register-error");

function showError(msg) {
  errorEl.textContent = msg;
  errorEl.classList.remove("hidden");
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

document.getElementById("register-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  errorEl.classList.add("hidden");

  const fullName = document.getElementById("reg-name").value;
  const email = document.getElementById("reg-email").value;
  const password = document.getElementById("reg-password").value;
  const major = document.getElementById("reg-major").value;
  const semester = document.getElementById("reg-semester").value;
  const institution = document.getElementById("reg-institution").value;

  const nameErr = validateRequired(fullName, "Full name");
  if (nameErr) return showError(nameErr);
  if (!isValidEmail(email)) return showError("Please enter a valid email address.");
  const passErr = validatePassword(password);
  if (passErr) return showError(passErr);

  const btn = document.getElementById("register-submit-btn");
  btn.disabled = true;
  btn.textContent = "Creating account...";

  try {
    await registerWithEmail({ email, password, fullName });
    const profilePayload = {
      full_name: fullName.trim(),
      major: major.trim() || null,
      semester: semester.trim() || null,
      institution: institution.trim() || null,
    };
    try {
      await api.post("/auth/sync", profilePayload);
    } catch {
      try {
        sessionStorage.setItem("smartlearn_pending_profile", JSON.stringify(profilePayload));
      } catch {
        // Ignore storage restrictions
      }
    }
    window.location.href = "./dashboard.html";
  } catch (err) {
    showError(mapFirebaseAuthError(err));
    btn.disabled = false;
    btn.textContent = "Create Account";
  }
});
