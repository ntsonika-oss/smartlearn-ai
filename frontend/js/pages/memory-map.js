import { initAppShell } from "../components/layout.js";
import {
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  riskBadge,
  showToast,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { capitalize, escapeHtml, formatDate, formatMinutes } from "../utils/format.js";

let overviewData = null;
let selectedTopicId = null;

async function loadRetention(recalculate = false) {
  const root = document.getElementById("memory-map-root");
  root.innerHTML = renderLoadingState(
    recalculate ? "Recalculating retention predictions..." : "Analyzing study history and retention risks..."
  );

  try {
    overviewData = recalculate
      ? await api.post("/retention/recalculate", {})
      : await api.get("/retention");

    document.getElementById("disclaimer-text").textContent = overviewData.disclaimer;

    if (!overviewData.predictions.length) {
      root.innerHTML = renderEmptyState({
        icon: "brain-circuit",
        title: "No topics in your Memory Map yet",
        description: "Add subjects and topics in My Learning to view color-coded retention risks and forgetting explanations.",
        actionHtml: `<a href="./learning.html" class="btn btn-primary">Go to My Learning</a>`,
      });
      renderIcons();
      return;
    }

    if (!selectedTopicId || !overviewData.predictions.some((p) => p.topic_id === selectedTopicId)) {
      selectedTopicId = overviewData.predictions[0].topic_id;
    }

    renderMemoryMap();
    return true;
  } catch (err) {
    root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    return false;
  }
}

function renderMemoryMap() {
  const root = document.getElementById("memory-map-root");
  const counts = overviewData.risk_counts || { low: 0, medium: 0, high: 0 };

  const selectedPred = overviewData.predictions.find((p) => p.topic_id === selectedTopicId);

  root.innerHTML = `
    <section class="grid-kpi mb-4">
      <div class="kpi-card">
        <div class="kpi-label">Avg Estimated Retention</div>
        <div class="kpi-value">${overviewData.average_estimated_retention}%</div>
        <div class="kpi-sub">Model: ${escapeHtml(overviewData.model_version)}</div>
      </div>
      <div class="kpi-card" style="border-left:3px solid var(--green-600);">
        <div class="kpi-label">Low Risk (Green)</div>
        <div class="kpi-value" style="color:var(--green-700)">${counts.low || 0}</div>
        <div class="kpi-sub">&ge; 70% est. retention</div>
      </div>
      <div class="kpi-card" style="border-left:3px solid var(--amber-600);">
        <div class="kpi-label">Medium Risk (Yellow)</div>
        <div class="kpi-value" style="color:var(--amber-700)">${counts.medium || 0}</div>
        <div class="kpi-sub">45% – 69% est. retention</div>
      </div>
      <div class="kpi-card" style="border-left:3px solid var(--red-600);">
        <div class="kpi-label">High Risk (Red)</div>
        <div class="kpi-value" style="color:var(--red-700)">${counts.high || 0}</div>
        <div class="kpi-sub">&lt; 45% est. retention</div>
      </div>
    </section>

    <section class="grid-sidebar-split">
      <div style="display:flex;flex-direction:column;gap:1rem;">
        ${overviewData.memory_map
          .map(
            (group) => `
            <div class="card">
              <div class="card-header">
                <div class="flex items-center gap-2">
                  <span style="width:10px;height:10px;border-radius:50%;background:${escapeHtml(group.color)};display:inline-block;"></span>
                  <h2>${escapeHtml(group.subject_name)}</h2>
                </div>
                <span class="text-xs text-muted">Avg Retention: <strong>${group.average_retention}%</strong></span>
              </div>
              ${
                group.topics.length === 0
                  ? `<p class="text-xs text-muted">No topics in this subject yet.</p>`
                  : `<div class="memory-map-grid">
                      ${group.topics
                        .map(
                          (node) => `
                          <button type="button" class="memory-node risk-${escapeHtml(node.risk_level)} ${node.topic_id === selectedTopicId ? "selected" : ""}" data-topic-id="${escapeHtml(node.topic_id)}">
                            <div class="flex items-center justify-between gap-2">
                              <span class="text-xs text-muted">${escapeHtml(node.chapter)}</span>
                              ${riskBadge(node.risk_level)}
                            </div>
                            <div style="font-weight:600;margin-top:0.35rem;color:var(--navy-950);">${escapeHtml(node.title)}</div>
                            <div class="flex items-center justify-between mt-3 text-xs text-secondary">
                              <span>Est. ${node.estimated_retention_score}%</span>
                              <span>${capitalize(node.difficulty)}</span>
                            </div>
                          </button>
                        `
                        )
                        .join("")}
                    </div>`
              }
            </div>
          `
          )
          .join("")}
      </div>

      <aside class="card" style="height:fit-content;position:sticky;top:84px;">
        ${renderDetailPanel(selectedPred)}
      </aside>
    </section>
  `;

  root.querySelectorAll(".memory-node").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedTopicId = btn.dataset.topicId;
      renderMemoryMap();
    });
  });

  renderIcons();
}

function renderDetailPanel(pred) {
  if (!pred) {
    return `<p class="text-muted text-sm">Select a topic from the Memory Map to inspect retention factors.</p>`;
  }
  const factors = pred.factor_contributions || {};
  return `
    <div class="flex items-center justify-between gap-2 mb-3">
      <div>
        <div class="text-xs text-muted">${escapeHtml(pred.subject_name)} • ${escapeHtml(pred.chapter)}</div>
        <h2 class="mt-1">${escapeHtml(pred.topic_title)}</h2>
      </div>
      ${riskBadge(pred.risk_level)}
    </div>

    <div style="background:var(--bg-page);border:1px solid var(--border-color);border-radius:var(--radius-sm);padding:0.9rem;" class="mb-4">
      <div class="flex items-center justify-between">
        <span class="text-sm text-secondary">Estimated Retention Score</span>
        <strong style="font-size:1.25rem;color:var(--navy-950);">${pred.estimated_retention_score}%</strong>
      </div>
      <div class="progress-track mt-2">
        <div class="progress-fill" style="width:${pred.estimated_retention_score}%"></div>
      </div>
      <div class="text-xs text-muted mt-2">
        Estimated forgetting risk: ${pred.risk_score}% • Stability: ${pred.stability_days} days
      </div>
    </div>

    <div class="grid-2 mb-4" style="gap:0.65rem;">
      <div style="border:1px solid var(--border-color);border-radius:6px;padding:0.6rem;">
        <div class="text-xs text-muted">Last Studied</div>
        <div style="font-weight:600;font-size:0.86rem;">${formatDate(pred.last_studied_at)}</div>
      </div>
      <div style="border:1px solid var(--border-color);border-radius:6px;padding:0.6rem;">
        <div class="text-xs text-muted">Next Revision</div>
        <div style="font-weight:600;font-size:0.86rem;">${formatDate(pred.next_recommended_revision)} (every ${pred.recommended_interval_days}d)</div>
      </div>
      <div style="border:1px solid var(--border-color);border-radius:6px;padding:0.6rem;">
        <div class="text-xs text-muted">Revision Frequency</div>
        <div style="font-weight:600;font-size:0.86rem;">${pred.revision_count} revision(s) • ${pred.total_study_sessions} session(s)</div>
      </div>
      <div style="border:1px solid var(--border-color);border-radius:6px;padding:0.6rem;">
        <div class="text-xs text-muted">Study Time</div>
        <div style="font-weight:600;font-size:0.86rem;">${formatMinutes(pred.total_study_minutes)}</div>
      </div>
    </div>

    <div class="mb-4">
      <h3>Previous Quiz Scores</h3>
      <p class="text-sm text-secondary mt-1">
        ${
          pred.quiz_scores_history.length
            ? pred.quiz_scores_history.map((s) => `${s}%`).join(" → ") + ` (Avg: ${pred.avg_quiz_score}%)`
            : "No quizzes taken yet for this topic."
        }
      </p>
    </div>

    <div class="mb-4">
      <h3>Why This Prediction?</h3>
      <ul style="margin:0.45rem 0 0 1.1rem;padding:0;color:var(--text-secondary);font-size:0.85rem;">
        ${(pred.reasons || []).map((r) => `<li style="margin-bottom:0.3rem;">${escapeHtml(r)}</li>`).join("")}
      </ul>
    </div>

    <div class="mb-4">
      <h3>Model Factor Contributions</h3>
      <div class="text-xs text-secondary mt-2" style="display:grid;grid-template-columns:1fr auto;gap:0.3rem 0.75rem;">
        <span>Time Decay</span><strong>${factors.time_decay ?? 0}</strong>
        <span>Quiz Mastery</span><strong>${factors.quiz_mastery ?? 0}</strong>
        <span>Revision Reinforcement</span><strong>+${factors.revision_reinforcement ?? 0}</strong>
        <span>Difficulty Load</span><strong>${factors.difficulty_load ?? 0}</strong>
        <span>Performance Trend</span><strong>${factors.performance_trend ?? 0}</strong>
      </div>
    </div>

    <div class="flex gap-2 flex-wrap">
      <a href="./quizzes.html?topic_id=${encodeURIComponent(pred.topic_id)}" class="btn btn-primary btn-sm">Practice Quiz</a>
      <a href="./tutor.html?topic_id=${encodeURIComponent(pred.topic_id)}" class="btn btn-secondary btn-sm">Ask AI Tutor</a>
    </div>
  `;
}

(async () => {
  const shell = await initAppShell({ activePage: "memory-map", pageTitle: "Knowledge Memory Map" });
  if (!shell) return;
  document.getElementById("recalculate-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const ok = await loadRetention(true);
      if (ok) {
        showToast("Retention predictions updated in Firestore.", "success");
      }
    } finally {
      btn.disabled = false;
    }
  });
  await loadRetention(false);
})();
