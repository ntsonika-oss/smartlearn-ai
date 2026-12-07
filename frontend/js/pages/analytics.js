import { initAppShell } from "../components/layout.js";
import {
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  riskBadge,
} from "../components/ui.js";
import { renderChart } from "../charts/charts.js";
import { api } from "../services/api.js";
import { capitalize, escapeHtml, formatMinutes } from "../utils/format.js";

async function loadAnalytics(days = 14) {
  const root = document.getElementById("analytics-root");
  root.innerHTML = renderLoadingState("Calculating analytics and weakness diagnostics...");

  try {
    const data = await api.get(`/analytics?days=${days}`);
    const weakness = data.weakness_report;

    if (!data.topic_performance.length && data.total_quiz_attempts === 0) {
      root.innerHTML = renderEmptyState({
        icon: "bar-chart-3",
        title: "Not enough learning data yet",
        description: "Add topics, log study sessions, and complete AI quizzes to unlock subject-wise analytics and weakness detection.",
        actionHtml: `<a href="./learning.html" class="btn btn-primary">Start Studying</a>`,
      });
      renderIcons();
      return;
    }

    root.innerHTML = `
      <section class="grid-kpi mb-4">
        <div class="kpi-card">
          <div class="kpi-label">Quiz Accuracy (${days}d)</div>
          <div class="kpi-value">${data.overall_quiz_accuracy !== null ? `${data.overall_quiz_accuracy}%` : "—"}</div>
          <div class="kpi-sub">${data.total_quiz_attempts} total attempt(s)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Total Study Time</div>
          <div class="kpi-value">${formatMinutes(data.total_study_minutes)}</div>
          <div class="kpi-sub">Logged across all topics</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Completed Revisions</div>
          <div class="kpi-value">${data.total_revisions}</div>
          <div class="kpi-sub">Spaced-repetition cycles</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Detected Weak Topics</div>
          <div class="kpi-value" style="color:var(--red-700)">${weakness.weak_topics.length}</div>
          <div class="kpi-sub">Min ${weakness.minimum_attempts_threshold} quiz attempts required</div>
        </div>
      </section>

      <div class="alert alert-info mb-4">
        <i data-lucide="sparkles" style="width:18px;height:18px;flex-shrink:0;margin-top:2px;"></i>
        <div><strong>Weakness Analysis Summary:</strong> ${escapeHtml(weakness.summary_recommendation)}</div>
      </div>

      <section class="grid-2 mb-4">
        <div class="card">
          <div class="card-header"><h2>Subject-wise Quiz Performance</h2></div>
          <div class="chart-box"><canvas id="an-subject-chart"></canvas></div>
        </div>
        <div class="card">
          <div class="card-header"><h2>Quiz Accuracy Improvement Trend</h2></div>
          <div class="chart-box"><canvas id="an-trend-chart"></canvas></div>
        </div>
      </section>

      <section class="card mb-4">
        <div class="card-header">
          <h2>Study Time &amp; Revision Frequency (${days}d)</h2>
        </div>
        <div class="chart-box"><canvas id="an-weekly-chart"></canvas></div>
      </section>

      <section class="grid-2 mb-4">
        <div class="card">
          <div class="card-header">
            <h2>Weak Topics &amp; Practice Needed</h2>
            <span class="badge badge-red">${weakness.weak_topics.length + weakness.topics_requiring_practice.length}</span>
          </div>
          ${renderWeaknessList([...weakness.weak_topics, ...weakness.topics_requiring_practice], "No weak topics detected above the minimum observation threshold.")}
        </div>
        <div class="card">
          <div class="card-header">
            <h2>Strong Topics</h2>
            <span class="badge badge-green">${weakness.strong_topics.length}</span>
          </div>
          ${renderWeaknessList(weakness.strong_topics, "Complete at least 2 quizzes per topic to identify strong mastery areas.")}
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <h2>Topic-wise Accuracy Breakdown</h2>
          <span class="text-xs text-muted">${weakness.insufficient_data_topics_count} topic(s) need more quiz attempts for weakness classification</span>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>Topic</th>
                <th>Subject</th>
                <th>Difficulty</th>
                <th>Quiz Avg</th>
                <th>Attempts</th>
                <th>Revisions</th>
                <th>Retention Risk</th>
              </tr>
            </thead>
            <tbody>
              ${data.topic_performance
                .map(
                  (tp) => `
                <tr>
                  <td style="font-weight:600">${escapeHtml(tp.topic_title)}</td>
                  <td>${escapeHtml(tp.subject_name)}</td>
                  <td>${capitalize(tp.difficulty)}</td>
                  <td>${tp.average_quiz_score !== null ? `${tp.average_quiz_score}%` : "—"}</td>
                  <td>${tp.quiz_attempts}</td>
                  <td>${tp.revision_count}</td>
                  <td>${tp.risk_level ? riskBadge(tp.risk_level) : "—"}</td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;

    renderIcons();

    renderChart("an-subject-chart", {
      type: "bar",
      data: {
        labels: data.subject_scores.map((s) => s.subject_name),
        datasets: [
          {
            label: "Average Quiz Score %",
            data: data.subject_scores.map((s) => s.average_quiz_score ?? 0),
            backgroundColor: "#1e3a8a",
            borderRadius: 5,
          },
        ],
      },
      options: { scales: { y: { beginAtZero: true, max: 100 } } },
    });

    renderChart("an-trend-chart", {
      type: "line",
      data: {
        labels: data.quiz_trends.map((q) => `${q.date} (${q.topic_title})`),
        datasets: [
          {
            label: "Quiz Score %",
            data: data.quiz_trends.map((q) => q.score_percent),
            borderColor: "#6d28d9",
            backgroundColor: "rgba(109, 40, 217, 0.12)",
            fill: true,
            tension: 0.25,
          },
        ],
      },
      options: { scales: { y: { beginAtZero: true, max: 100 } } },
    });

    renderChart("an-weekly-chart", {
      type: "bar",
      data: {
        labels: data.weekly_progress.map((w) => w.label),
        datasets: [
          {
            label: "Study Minutes",
            data: data.weekly_progress.map((w) => w.study_minutes),
            backgroundColor: "#2563eb",
            borderRadius: 4,
          },
          {
            label: "Revisions Completed",
            data: data.weekly_progress.map((w) => w.revisions_completed),
            backgroundColor: "#16a34a",
            borderRadius: 4,
          },
        ],
      },
      options: { scales: { y: { beginAtZero: true } } },
    });
  } catch (err) {
    root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

function renderWeaknessList(items, emptyText) {
  if (!items.length) {
    return `<p class="text-sm text-muted">${escapeHtml(emptyText)}</p>`;
  }
  return `
    <div style="display:flex;flex-direction:column;gap:0.75rem;">
      ${items
        .map(
          (item) => `
        <div style="border:1px solid var(--border-color);border-radius:8px;padding:0.8rem;">
          <div class="flex items-center justify-between gap-2">
            <strong>${escapeHtml(item.topic_title)}</strong>
            <span class="badge ${item.average_score >= 78 ? "badge-green" : item.average_score < 65 ? "badge-red" : "badge-amber"}">
              ${item.average_score}% avg (${item.attempts_count} attempts)
            </span>
          </div>
          <p class="text-xs text-secondary mt-1">${escapeHtml(item.recommendation)}</p>
          ${
            item.repeated_weak_concepts.length
              ? `<div class="text-xs text-muted mt-1">Repeated missed concepts: ${escapeHtml(item.repeated_weak_concepts.join(", "))}</div>`
              : ""
          }
          ${
            item.improvement_after_revision !== null && item.improvement_after_revision !== undefined
              ? `<div class="text-xs mt-1" style="color:var(--green-700)">Change after revision: ${item.improvement_after_revision >= 0 ? "+" : ""}${item.improvement_after_revision}%</div>`
              : ""
          }
        </div>
      `
        )
        .join("")}
    </div>
  `;
}

(async () => {
  const shell = await initAppShell({ activePage: "analytics", pageTitle: "Performance Analytics" });
  if (!shell) return;
  const filter = document.getElementById("analytics-days");
  filter?.addEventListener("change", () => loadAnalytics(Number(filter.value)));
  await loadAnalytics(14);
})();
