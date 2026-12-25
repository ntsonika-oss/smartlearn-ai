import { initAppShell } from "../components/layout.js";
import { renderIcons, renderLoadingState, showToast } from "../components/ui.js";
import { api } from "../services/api.js";
import { logoutUser, requestPasswordReset } from "../services/auth.js";
import { escapeHtml } from "../utils/format.js";

async function loadSettings() {
  const root = document.getElementById("settings-root");
  root.innerHTML = renderLoadingState("Loading profile...");

  try {
    const profile = await api.get("/auth/me");
    root.innerHTML = `
      <div class="grid-sidebar-split">
        <div class="card">
          <h2 class="mb-3">Academic Profile</h2>
          <form id="profile-form">
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="prof-name">Full Name</label>
                <input class="form-input" id="prof-name" value="${escapeHtml(profile.full_name)}" required />
              </div>
              <div class="form-group">
                <label class="form-label" for="prof-email">Email</label>
                <input class="form-input" id="prof-email" value="${escapeHtml(profile.email)}" disabled />
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="prof-institution">Institution</label>
                <input class="form-input" id="prof-institution" value="${escapeHtml(profile.institution || "")}" />
              </div>
              <div class="form-group">
                <label class="form-label" for="prof-major">Major / Branch</label>
                <input class="form-input" id="prof-major" value="${escapeHtml(profile.major || "")}" />
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="prof-semester">Semester</label>
                <input class="form-input" id="prof-semester" value="${escapeHtml(profile.semester || "")}" placeholder="5th Semester" />
              </div>
              <div class="form-group">
                <label class="form-label" for="prof-academic-year">Academic Year</label>
                <input class="form-input" id="prof-academic-year" value="${escapeHtml(profile.academic_year || "")}" placeholder="e.g. 2026-27" />
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="prof-goal-mins">Daily Study Goal (minutes)</label>
                <input class="form-input" id="prof-goal-mins" type="number" min="15" max="720" value="${profile.daily_study_goal_minutes}" />
              </div>
              <div class="form-group">
                <label class="form-label" for="prof-diff">Preferred Quiz Difficulty</label>
                <select class="form-select" id="prof-diff">
                  <option value="easy" ${profile.preferred_difficulty === "easy" ? "selected" : ""}>Easy</option>
                  <option value="medium" ${profile.preferred_difficulty === "medium" ? "selected" : ""}>Medium</option>
                  <option value="hard" ${profile.preferred_difficulty === "hard" ? "selected" : ""}>Hard</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label" for="prof-learning-goal">Learning Goal</label>
              <input class="form-input" id="prof-learning-goal" value="${escapeHtml(profile.learning_goal || "")}" placeholder="e.g. Ace semester exams" />
            </div>
            <button type="submit" class="btn btn-primary" id="save-profile-btn">Save Changes</button>
          </form>
        </div>

        <div class="card" style="height:fit-content;">
          <h2 class="mb-3">Account &amp; Security</h2>
          <p class="text-xs text-muted mb-3">Firebase UID: <code style="font-family:var(--font-mono)">${escapeHtml(profile.uid)}</code></p>
          <div style="display:flex;flex-direction:column;gap:0.75rem;">
            <button type="button" class="btn btn-secondary" id="send-pw-reset-btn">
              <i data-lucide="key-round" style="width:16px;height:16px"></i> Send Password Reset Email
            </button>
            <button type="button" class="btn btn-danger" id="settings-logout-btn">
              <i data-lucide="log-out" style="width:16px;height:16px"></i> Sign Out
            </button>
          </div>
        </div>
      </div>
    `;

    renderIcons();

    document.getElementById("profile-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("save-profile-btn");
      btn.disabled = true;
      try {
        const nextName = document.getElementById("prof-name").value.trim();
        await api.patch("/auth/me", {
          full_name: nextName,
          institution: document.getElementById("prof-institution").value.trim() || null,
          major: document.getElementById("prof-major").value.trim() || null,
          semester: document.getElementById("prof-semester").value.trim() || null,
          academic_year: document.getElementById("prof-academic-year").value.trim() || null,
          daily_study_goal_minutes: Number(document.getElementById("prof-goal-mins").value) || 60,
          preferred_difficulty: document.getElementById("prof-diff").value,
          learning_goal: document.getElementById("prof-learning-goal").value.trim() || null,
        });
        if (nextName) {
          const nameEl = document.getElementById("topbar-user-name");
          const ddNameEl = document.getElementById("dropdown-user-name");
          const avatarEl = document.getElementById("topbar-avatar");
          if (nameEl) nameEl.textContent = nextName;
          if (ddNameEl) ddNameEl.textContent = nextName;
          if (avatarEl) {
            avatarEl.textContent = nextName
              .split(" ")
              .filter(Boolean)
              .map((p) => p[0])
              .join("")
              .toUpperCase()
              .slice(0, 2) || "S";
          }
        }
        showToast("Profile updated in Firestore.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
    });

    document.getElementById("send-pw-reset-btn")?.addEventListener("click", async () => {
      try {
        await requestPasswordReset(profile.email);
        showToast("Password reset link sent to your email.", "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("settings-logout-btn")?.addEventListener("click", () => {
      logoutUser("./login.html");
    });
  } catch (err) {
    root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

(async () => {
  const shell = await initAppShell({ activePage: "settings", pageTitle: "Profile and Settings" });
  if (!shell) return;
  await loadSettings();
})();
