import { initAppShell } from "../components/layout.js";
import {
  closeModal,
  openModal,
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  riskBadge,
  showToast,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { capitalize, escapeHtml, formatDate } from "../utils/format.js";

let planData = null;

async function loadPlan(includeAiTip = false) {
  const root = document.getElementById("revision-root");
  root.innerHTML = renderLoadingState("Building personalized revision schedule...");

  try {
    planData = await api.get(`/revision/plan?include_ai_tip=${includeAiTip}`);
    const tipBanner = document.getElementById("ai-tip-banner");
    if (planData.ai_strategy_tip) {
      tipBanner.textContent = `Gemini Strategy Tip: ${planData.ai_strategy_tip}`;
      tipBanner.classList.remove("hidden");
    } else if (includeAiTip) {
      tipBanner.textContent =
        "No overdue or high-risk topics detected right now—keep following your upcoming spaced-repetition schedule.";
      tipBanner.classList.remove("hidden");
    }
    renderPlan();
  } catch (err) {
    root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

function renderTaskRow(task) {
  const priorityClass =
    task.priority_label === "high"
      ? "badge-red"
      : task.priority_label === "medium"
      ? "badge-amber"
      : "badge-blue";

  return `
    <tr>
      <td>
        <div style="font-weight:600;color:var(--navy-950);">${escapeHtml(task.topic_title)}</div>
        <div class="text-xs text-muted">${escapeHtml(task.subject_name)} • ${capitalize(task.difficulty)}</div>
      </td>
      <td>${formatDate(task.scheduled_date)}</td>
      <td><span class="badge ${priorityClass}">${capitalize(task.priority_label)} (${task.priority_score})</span></td>
      <td>${riskBadge(task.risk_level)}</td>
      <td class="text-xs text-secondary" style="max-width:280px;">${escapeHtml(task.reason)}</td>
      <td>
        ${
          task.status === "completed"
            ? `<span class="badge badge-green">Completed</span>`
            : `<div class="flex gap-1">
                <button type="button" class="btn btn-primary btn-sm complete-task-btn" data-id="${escapeHtml(task.id)}">Complete</button>
                <button type="button" class="btn btn-secondary btn-sm reschedule-task-btn" data-id="${escapeHtml(task.id)}" data-date="${escapeHtml(task.scheduled_date)}">Reschedule</button>
              </div>`
        }
      </td>
    </tr>
  `;
}

function renderTaskTable(tasks, emptyMessage) {
  if (!tasks.length) {
    return `<p class="text-muted text-sm">${escapeHtml(emptyMessage)}</p>`;
  }
  return `
    <div class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>Topic &amp; Subject</th>
            <th>Scheduled Date</th>
            <th>Priority</th>
            <th>Risk</th>
            <th>Reason</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>${tasks.map(renderTaskRow).join("")}</tbody>
      </table>
    </div>
  `;
}

function renderCalendarStrip(weeklyTasks, overdueTasks) {
  const days = [];
  const today = new Date();
  for (let i = 0; i < 7; i++) {
    const d = new Date(today);
    d.setDate(today.getDate() + i);
    const iso = d.toISOString().slice(0, 10);
    const dayTasks = weeklyTasks.filter((t) => String(t.scheduled_date).slice(0, 10) === iso);
    days.push({
      iso,
      label: d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }),
      tasks: dayTasks,
    });
  }

  return `
    <div class="card mb-4">
      <div class="card-header">
        <h2>7-Day Revision Calendar</h2>
        <span class="text-xs text-muted">${overdueTasks.length} overdue • ${weeklyTasks.length} upcoming</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0.75rem;">
        ${days
          .map(
            (day, idx) => `
          <div style="border:1px solid var(--border-color);border-radius:8px;padding:0.75rem;background:${idx === 0 ? "var(--blue-50)" : "var(--bg-page)"};">
            <div style="font-weight:600;font-size:0.82rem;color:var(--navy-950);">${escapeHtml(day.label)}</div>
            <div class="mt-2" style="display:flex;flex-direction:column;gap:0.35rem;">
              ${
                day.tasks.length === 0
                  ? `<span class="text-xs text-muted">No tasks</span>`
                  : day.tasks
                      .map(
                        (t) => `
                    <div style="background:#fff;border:1px solid var(--border-color);border-radius:5px;padding:0.35rem 0.45rem;font-size:0.76rem;">
                      <div style="font-weight:600;">${escapeHtml(t.topic_title)}</div>
                      <div class="text-muted">${escapeHtml(t.risk_level.toUpperCase())} risk</div>
                    </div>
                  `
                      )
                      .join("")
              }
            </div>
          </div>
        `
          )
          .join("")}
      </div>
    </div>
  `;
}

function renderPlan() {
  const root = document.getElementById("revision-root");
  const { daily_tasks, weekly_tasks, overdue_tasks, completed_tasks } = planData;

  if (!daily_tasks.length && !weekly_tasks.length && !overdue_tasks.length && !completed_tasks.length) {
    root.innerHTML = renderEmptyState({
      icon: "calendar-clock",
      title: "No revision tasks scheduled yet",
      description: "Study a topic or complete an AI quiz in My Learning / AI Quiz Generator to generate your personalized revision schedule.",
      actionHtml: `<a href="./learning.html" class="btn btn-primary">Go to My Learning</a>`,
    });
    renderIcons();
    return;
  }

  root.innerHTML = `
    ${renderCalendarStrip(weekly_tasks, overdue_tasks)}

    ${
      overdue_tasks.length
        ? `<div class="card mb-4" style="border-left:4px solid var(--red-600);">
            <div class="card-header">
              <h2>Overdue Tasks (${overdue_tasks.length})</h2>
              <span class="badge badge-red">Needs Attention</span>
            </div>
            ${renderTaskTable(overdue_tasks, "")}
          </div>`
        : ""
    }

    <div class="card mb-4">
      <div class="card-header">
        <h2>Today's Priority Schedule (${daily_tasks.length})</h2>
      </div>
      ${renderTaskTable(daily_tasks, "No revisions scheduled specifically for today.")}
    </div>

    <div class="card mb-4">
      <div class="card-header">
        <h2>Upcoming 7-Day Tasks (${weekly_tasks.length})</h2>
      </div>
      ${renderTaskTable(weekly_tasks, "No upcoming revision tasks in the next 7 days.")}
    </div>

    <div class="card">
      <div class="card-header">
        <h2>Recently Completed (${completed_tasks.length})</h2>
      </div>
      ${renderTaskTable(completed_tasks, "Complete a revision task to build your spaced-repetition history.")}
    </div>
  `;

  root.querySelectorAll(".complete-task-btn").forEach((btn) =>
    btn.addEventListener("click", () => openCompleteModal(btn.dataset.id))
  );
  root.querySelectorAll(".reschedule-task-btn").forEach((btn) =>
    btn.addEventListener("click", () => openRescheduleModal(btn.dataset.id, btn.dataset.date))
  );
  renderIcons();
}

function openCompleteModal(taskId) {
  const modal = openModal({
    title: "Complete Revision Task",
    bodyHtml: `
      <div class="form-row">
        <div class="form-group">
          <label class="form-label" for="rev-duration">Revision Duration (min)</label>
          <input class="form-input" id="rev-duration" type="number" min="5" max="300" value="25" />
        </div>
        <div class="form-group">
          <label class="form-label" for="rev-confidence">Recall Confidence (1-5)</label>
          <select class="form-select" id="rev-confidence">
            <option value="5">5 — Mastered</option>
            <option value="4" selected>4 — Confident</option>
            <option value="3">3 — Partial Recall</option>
            <option value="2">2 — Struggled</option>
            <option value="1">1 — Forgot Most</option>
          </select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label" for="rev-notes">Revision Notes</label>
        <textarea class="form-textarea" id="rev-notes" placeholder="Key concepts reviewed"></textarea>
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="rev-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="rev-save">Mark Completed</button>
    `,
  });

  modal.querySelector("#rev-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#rev-save")?.addEventListener("click", async () => {
    const btn = modal.querySelector("#rev-save");
    btn.disabled = true;
    try {
      await api.post(`/revision/tasks/${taskId}/complete`, {
        duration_minutes: Number(modal.querySelector("#rev-duration").value) || 20,
        confidence_rating: Number(modal.querySelector("#rev-confidence").value) || 4,
        notes: modal.querySelector("#rev-notes").value.trim() || null,
      });
      showToast("Revision recorded & next interval scheduled!", "success");
      closeModal();
      await loadPlan(false);
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

function openRescheduleModal(taskId, currentDate) {
  const modal = openModal({
    title: "Reschedule Revision Task",
    bodyHtml: `
      <div class="form-group">
        <label class="form-label" for="resched-date">New Scheduled Date</label>
        <input class="form-input" id="resched-date" type="date" value="${escapeHtml(String(currentDate).slice(0, 10))}" />
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="resched-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="resched-save">Save New Date</button>
    `,
  });
  modal.querySelector("#resched-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#resched-save")?.addEventListener("click", async () => {
    const newDate = modal.querySelector("#resched-date").value;
    if (!newDate) return showToast("Please pick a valid date.", "error");
    const btn = modal.querySelector("#resched-save");
    btn.disabled = true;
    try {
      await api.post(`/revision/tasks/${taskId}/reschedule`, { new_date: newDate });
      showToast("Task rescheduled.", "success");
      closeModal();
      await loadPlan(false);
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

(async () => {
  const shell = await initAppShell({ activePage: "revision", pageTitle: "Revision Planner" });
  if (!shell) return;
  document.getElementById("sync-plan-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      await api.post("/revision/sync", {});
      showToast("Revision schedule synchronized.", "success");
      await loadPlan(false);
    } catch (err) {
      showToast(err.message || "Failed to synchronize schedule.", "error");
    } finally {
      btn.disabled = false;
    }
  });
  document.getElementById("ai-tip-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      await loadPlan(true);
    } finally {
      btn.disabled = false;
    }
  });
  await loadPlan(false);
})();
