import { initAppShell } from "../components/layout.js";
import {
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  riskBadge,
} from "../components/ui.js";
import { renderChart } from "../charts/charts.js";
import { api } from "../services/api.js";
import { escapeHtml, formatDateTime, formatMinutes } from "../utils/format.js";

async function loadDashboard() {
  const container = document.getElementById("dashboard-content");
  container.innerHTML = renderLoadingState("Loading your Firebase learning metrics...");

  try {
    const data = await api.get("/dashboard");

    if (data.total_subjects === 0 && data.total_topics === 0) {
      container.innerHTML = renderEmptyState({
        icon: "book-open",
        title: "Welcome to SmartLearn AI",
        description:
          "Start by adding your first engineering subject and topics in My Learning. Your study sessions, retention predictions, and revision schedules will appear here.",
        actionHtml: `<a href="./learning.html" class="btn btn-primary">Add Your First Subject</a>`,
      });
      renderIcons();
      return;
    }

    container.innerHTML = `
      <section class="grid-kpi mb-4">
        <div class="kpi-card">
          <div class="kpi-label">Overall Progress <i data-lucide="check-circle-2" style="width:15px;height:15px;color:var(--blue-600)"></i></div>
          <div class="kpi-value">${data.overall_progress_percent}%</div>
          <div class="progress-track mt-1"><div class="progress-fill" style="width:${data.overall_progress_percent}%"></div></div>
          <div class="kpi-sub">${data.completed_topics} of ${data.total_topics} topics completed (${data.total_subjects} subjects)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Avg Quiz Accuracy <i data-lucide="award" style="width:15px;height:15px;color:var(--violet-600)"></i></div>
          <div class="kpi-value">${data.average_quiz_score !== null ? `${data.average_quiz_score}%` : "—"}</div>
          <div class="kpi-sub">${data.average_quiz_score !== null ? "Across recorded quiz attempts" : "Complete a quiz to track accuracy"}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">High-Risk Topics <i data-lucide="alert-triangle" style="width:15px;height:15px;color:var(--red-600)"></i></div>
          <div class="kpi-value">${data.high_risk_count}</div>
          <div class="kpi-sub">${data.average_retention_score !== null ? `Avg est. retention: ${data.average_retention_score}%` : "No retention data yet"}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">7-Day Study Time <i data-lucide="clock" style="width:15px;height:15px;color:var(--navy-700)"></i></div>
          <div class="kpi-value">${formatMinutes(data.total_study_minutes_7d)}</div>
          <div class="kpi-sub">${data.upcoming_revision_count} revision task(s) due this week</div>
        </div>
      </section>

      <section class="grid-2 mb-4">
        <div class="card">
          <div class="card-header">
            <h2>Weekly Learning Activity</h2>
            <span class="text-xs text-muted">Study minutes &amp; assessments (7d)</span>
          </div>
          <div class="chart-box"><canvas id="dash-weekly-chart"></canvas></div>
        </div>
        <div class="card">
          <div class="card-header">
            <h2>Subject-wise Performance</h2>
            <span class="text-xs text-muted">Avg quiz score &amp; retention</span>
          </div>
          <div class="chart-box"><canvas id="dash-subject-chart"></canvas></div>
        </div>
      </section>

      <section class="card mb-4">
        <div class="card-header">
          <h2>Quick Study Workspace</h2>
          <span class="text-xs text-muted">Jump straight into any SmartLearn AI module</span>
        </div>
        <div class="flex gap-2 flex-wrap">
          <a href="./learning.html" class="btn btn-secondary btn-sm"><i data-lucide="book-open" style="width:14px;height:14px"></i> Subjects &amp; Study Sessions</a>
          <a href="./memory-map.html" class="btn btn-secondary btn-sm"><i data-lucide="brain-circuit" style="width:14px;height:14px"></i> Knowledge Memory Map</a>
          <a href="./revision.html" class="btn btn-secondary btn-sm"><i data-lucide="calendar-clock" style="width:14px;height:14px"></i> Revision Planner</a>
          <a href="./materials.html" class="btn btn-secondary btn-sm"><i data-lucide="file-text" style="width:14px;height:14px"></i> PDF Reader &amp; Notes</a>
          <a href="./tutor.html" class="btn btn-secondary btn-sm"><i data-lucide="bot" style="width:14px;height:14px"></i> AI Tutor</a>
          <a href="./analytics.html" class="btn btn-secondary btn-sm"><i data-lucide="bar-chart-3" style="width:14px;height:14px"></i> Analytics</a>
        </div>
      </section>

      <section class="grid-sidebar-split">
        <div class="card">
          <div class="card-header">
            <h2>Topics Requiring Attention</h2>
            <a href="./memory-map.html" class="text-xs">Open Memory Map</a>
          </div>
          ${
            data.topics_requiring_attention.length === 0
              ? `<p class="text-muted text-sm">All studied topics are currently at low retention risk.</p>`
              : `<div class="table-wrap">
                  <table class="table">
                    <thead>
                      <tr>
                        <th>Topic</th>
                        <th>Subject</th>
                        <th>Est. Retention</th>
                        <th>Risk</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${data.topics_requiring_attention
                        .map(
                          (t) => `
                          <tr>
                            <td style="font-weight:500">${escapeHtml(t.topic_title)}</td>
                            <td class="text-secondary">${escapeHtml(t.subject_name)}</td>
                            <td>${t.estimated_retention_score !== null ? `${t.estimated_retention_score}%` : "—"}</td>
                            <td>${riskBadge(t.risk_level)}</td>
                          </tr>
                        `
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>`
          }
        </div>

        <div class="card">
          <div class="card-header">
            <h2>Recent Learning Activity</h2>
            <a href="./revision.html" class="text-xs">Revision Plan</a>
          </div>
          ${
            data.recent_activity.length === 0
              ? `<p class="text-muted text-sm">Log a study session or complete a quiz to see your activity timeline.</p>`
              : `<div style="display:flex;flex-direction:column;gap:0.75rem;">
                  ${data.recent_activity
                    .map(
                      (ev) => `
                    <div style="display:flex;justify-content:space-between;gap:0.75rem;border-bottom:1px solid var(--border-color);padding-bottom:0.55rem;">
                      <div>
                        <div style="font-weight:500;font-size:0.86rem;">${escapeHtml(ev.title)}</div>
                        <div class="text-xs text-muted">${escapeHtml(ev.detail)}</div>
                      </div>
                      <span class="text-xs text-muted" style="white-space:nowrap">${formatDateTime(ev.timestamp)}</span>
                    </div>
                  `
                    )
                    .join("")}
                </div>`
          }
        </div>
      </section>
    `;

    renderIcons();

    renderChart("dash-weekly-chart", {
      type: "bar",
      data: {
        labels: data.weekly_activity.map((d) => d.label),
        datasets: [
          {
            label: "Study Minutes",
            data: data.weekly_activity.map((d) => d.study_minutes),
            backgroundColor: "#1e3a8a",
            borderRadius: 5,
          },
          {
            label: "Quizzes + Revisions",
            data: data.weekly_activity.map((d) => (d.quizzes_taken + d.revisions_completed) * 15),
            backgroundColor: "#6d28d9",
            borderRadius: 5,
          },
        ],
      },
      options: { scales: { y: { beginAtZero: true } } },
    });

    renderChart("dash-subject-chart", {
      type: "bar",
      data: {
        labels: data.subject_performance.map((s) => s.subject_name),
        datasets: [
          {
            label: "Avg Quiz %",
            data: data.subject_performance.map((s) => s.average_quiz_score ?? 0),
            backgroundColor: "#2563eb",
            borderRadius: 5,
          },
          {
            label: "Est. Retention %",
            data: data.subject_performance.map((s) => s.average_retention_score ?? 0),
            backgroundColor: "#93c5fd",
            borderRadius: 5,
          },
        ],
      },
      options: { scales: { y: { beginAtZero: true, max: 100 } } },
    });
  } catch (err) {
    container.innerHTML = `
      <div class="card">
        <div class="alert alert-danger mb-3">${escapeHtml(err.message)}</div>
        <button type="button" class="btn btn-primary btn-sm" id="dash-retry-btn">
          <i data-lucide="refresh-cw" style="width:14px;height:14px"></i> Retry Connection
        </button>
      </div>
    `;
    renderIcons();
    document.getElementById("dash-retry-btn")?.addEventListener("click", loadDashboard);
  }
}

(async () => {
  const shell = await initAppShell({ activePage: "dashboard", pageTitle: "Dashboard" });
  if (!shell) return;
  await loadDashboard();
})();
