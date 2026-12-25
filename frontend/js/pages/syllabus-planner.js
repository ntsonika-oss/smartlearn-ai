import { initAppShell } from "../components/layout.js";
import { openModal, renderIcons, renderLoadingState, showToast } from "../components/ui.js";
import { api } from "../services/api.js";
import { escapeHtml } from "../utils/format.js";

let currentDraft = null;
let activePlan = null;

function defaultExamDate() {
  const d = new Date();
  d.setDate(d.getDate() + 21);
  return d.toISOString().slice(0, 10);
}

const TASK_TYPE_BADGES = {
  learn: { label: "Learn", cls: "badge-info" },
  revision: { label: "Revision", cls: "badge-violet" },
  mcq: { label: "MCQ", cls: "badge-warning" },
  practice: { label: "Practice", cls: "badge-neutral" },
};

function renderReviewEditor() {
  if (!currentDraft) return;
  const reviewSec = document.getElementById("review-section");
  const editor = document.getElementById("extracted-subjects-editor");
  const badge = document.getElementById("review-summary-badge");
  const totalTopics = currentDraft.subjects.reduce((acc, s) => acc + (s.topics?.length || 0), 0);

  badge.textContent = `${currentDraft.subjects.length} subject(s) • ${totalTopics} topic(s)`;
  document.getElementById("plan-exam-date").value ||= defaultExamDate();

  editor.innerHTML = currentDraft.subjects
    .map(
      (subj, sIdx) => `
      <div class="card mb-3" style="padding:1rem;border-left:4px solid #1d4ed8;">
        <div class="flex items-center justify-between flex-wrap gap-2 mb-2">
          <div>
            <strong>${escapeHtml(subj.code ? `${subj.code} — ` : "")}${escapeHtml(subj.name)}</strong>
            ${subj.credits ? `<span class="badge badge-neutral" style="margin-left:0.4rem;">${subj.credits} credits</span>` : ""}
          </div>
          <label class="flex items-center gap-2 text-xs" style="cursor:pointer;">
            <input type="checkbox" class="prio-subj-check" data-sidx="${sIdx}" checked />
            <strong>Prioritize Subject</strong>
          </label>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>Unit</th>
                <th>Topic</th>
                <th>Difficulty</th>
                <th>Minutes</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${subj.topics
                .map(
                  (t, tIdx) => `
                  <tr>
                    <td class="text-xs">${escapeHtml(t.unit)}</td>
                    <td><input class="form-input topic-title-inp" data-sidx="${sIdx}" data-tidx="${tIdx}" value="${escapeHtml(t.title)}" style="min-width:200px;" /></td>
                    <td>
                      <select class="form-select topic-diff-inp" data-sidx="${sIdx}" data-tidx="${tIdx}">
                        <option value="easy" ${t.difficulty === "easy" ? "selected" : ""}>Easy</option>
                        <option value="medium" ${t.difficulty === "medium" ? "selected" : ""}>Medium</option>
                        <option value="hard" ${t.difficulty === "hard" ? "selected" : ""}>Hard</option>
                      </select>
                    </td>
                    <td><input class="form-input topic-min-inp" type="number" min="15" max="240" data-sidx="${sIdx}" data-tidx="${tIdx}" value="${t.estimated_minutes}" style="width:76px;" /></td>
                    <td><button type="button" class="btn btn-ghost btn-sm remove-topic-btn" data-sidx="${sIdx}" data-tidx="${tIdx}" style="color:var(--red-600);">Remove</button></td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `
    )
    .join("");

  editor.querySelectorAll(".remove-topic-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sIdx = Number(btn.dataset.sidx);
      const tIdx = Number(btn.dataset.tidx);
      currentDraft.subjects[sIdx].topics.splice(tIdx, 1);
      if (currentDraft.subjects[sIdx].topics.length === 0) {
        currentDraft.subjects.splice(sIdx, 1);
      }
      renderReviewEditor();
    });
  });

  reviewSec.classList.remove("hidden");
  reviewSec.scrollIntoView({ behavior: "smooth", block: "start" });
}

function collectReviewedPayload() {
  const editor = document.getElementById("extracted-subjects-editor");
  editor.querySelectorAll(".topic-title-inp").forEach((inp) => {
    currentDraft.subjects[Number(inp.dataset.sidx)].topics[Number(inp.dataset.tidx)].title = inp.value.trim();
  });
  editor.querySelectorAll(".topic-diff-inp").forEach((inp) => {
    currentDraft.subjects[Number(inp.dataset.sidx)].topics[Number(inp.dataset.tidx)].difficulty = inp.value;
  });
  editor.querySelectorAll(".topic-min-inp").forEach((inp) => {
    currentDraft.subjects[Number(inp.dataset.sidx)].topics[Number(inp.dataset.tidx)].estimated_minutes = Math.max(15, Number(inp.value) || 60);
  });

  const priorityCodes = [];
  editor.querySelectorAll(".prio-subj-check:checked").forEach((chk) => {
    const s = currentDraft.subjects[Number(chk.dataset.sidx)];
    if (s) priorityCodes.push(s.code || s.name);
  });

  return {
    draft_id: currentDraft.draft_id,
    subjects: currentDraft.subjects.filter((s) => s.topics.length > 0),
    exam_date: document.getElementById("plan-exam-date").value,
    daily_hours: Number(document.getElementById("plan-daily-hours").value) || 3.5,
    preferred_timing: document.getElementById("plan-timing").value,
    priority_codes: priorityCodes,
  };
}

function openEditTaskModal(task) {
  openModal({
    title: `Adjust Study Task`,
    bodyHtml: `
      <form id="edit-task-form">
        <p class="text-sm mb-3"><strong>${escapeHtml(task.title)}</strong></p>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="edit-task-date">Scheduled Date</label>
            <input class="form-input" id="edit-task-date" type="date" value="${escapeHtml(task.date)}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="edit-task-mins">Duration (minutes)</label>
            <input class="form-input" id="edit-task-mins" type="number" min="10" max="300" value="${task.estimated_minutes}" required />
          </div>
        </div>
        <div class="flex justify-end gap-2 mt-4">
          <button type="submit" class="btn btn-primary btn-sm">Save Adjustment</button>
        </div>
      </form>
    `,
    onMount: (body, close) => {
      body.querySelector("#edit-task-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          activePlan = await api.patch(`/syllabus-planner/tasks/${task.id}`, {
            date: body.querySelector("#edit-task-date").value,
            estimated_minutes: Number(body.querySelector("#edit-task-mins").value) || task.estimated_minutes,
          });
          showToast("Timetable updated.", "success");
          close();
          renderActivePlan();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    },
  });
}

function renderActivePlan() {
  const sec = document.getElementById("active-plan-section");
  if (!activePlan) {
    sec.classList.add("hidden");
    return;
  }
  sec.classList.remove("hidden");

  document.getElementById("plan-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Syllabus Completion</div>
      <div class="kpi-value">${activePlan.completion_percent}%</div>
      <div class="progress-track mt-1"><div class="progress-fill" style="width:${activePlan.completion_percent}%"></div></div>
      <div class="kpi-sub">${activePlan.completed_topics} of ${activePlan.total_topics} topics done</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Exam Readiness</div>
      <div class="kpi-value">${activePlan.exam_readiness_score}%</div>
      <div class="kpi-sub">Weighted: Learning + Revision + MCQs</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Tasks Progress</div>
      <div class="kpi-value">${activePlan.completed_tasks}/${activePlan.total_tasks}</div>
      <div class="kpi-sub">${activePlan.pending_tasks} pending task(s)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Days Until Exam</div>
      <div class="kpi-value">${activePlan.days_remaining}</div>
      <div class="kpi-sub">Exam: ${escapeHtml(activePlan.exam_date)} • ${activePlan.daily_hours}h/day</div>
    </div>
  `;

  document.getElementById("plan-meta-text").textContent =
    `Exam Date: ${activePlan.exam_date} • ${activePlan.daily_hours} hrs/day • Preferred: ${activePlan.preferred_timing}`;

  const subjSel = document.getElementById("plan-filter-subject");
  const prevSubj = subjSel.value;
  const uniqueSubjs = Array.from(new Set(activePlan.tasks.map((t) => t.subject_name)));
  subjSel.innerHTML = `<option value="">All Subjects</option>` + uniqueSubjs.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join("");
  if (uniqueSubjs.includes(prevSubj)) subjSel.value = prevSubj;

  const filterSubj = subjSel.value;
  const filterStatus = document.getElementById("plan-filter-status").value;

  const filtered = activePlan.tasks.filter((t) => {
    if (filterSubj && t.subject_name !== filterSubj) return false;
    if (filterStatus === "pending" && t.completed) return false;
    if (filterStatus === "completed" && !t.completed) return false;
    return true;
  });

  const byDate = {};
  for (const t of filtered) {
    (byDate[t.date] ||= []).push(t);
  }
  const dates = Object.keys(byDate).sort();
  const container = document.getElementById("plan-timetable");

  if (!dates.length) {
    container.innerHTML = `<p class="text-muted text-sm">No tasks match the current filter.</p>`;
    return;
  }

  container.innerHTML = dates
    .map(
      (d) => `
      <div class="mb-4">
        <h3 class="mb-2" style="color:var(--navy-900);border-bottom:1px solid var(--border-color);padding-bottom:0.35rem;">${escapeHtml(d)}</h3>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>Done</th>
                <th>Time</th>
                <th>Subject</th>
                <th>Topic / Target</th>
                <th>Type</th>
                <th>Duration</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${byDate[d]
                .map((t) => {
                  const tb = TASK_TYPE_BADGES[t.task_type] || TASK_TYPE_BADGES.learn;
                  const tutorUrl = `./tutor.html?subject=${encodeURIComponent(t.subject_name)}&code=${encodeURIComponent(t.subject_code || "")}&preset=explain`;
                  return `
                    <tr style="${t.completed ? "opacity:0.65;" : ""}">
                      <td><input type="checkbox" class="task-done-chk" data-id="${escapeHtml(t.id)}" ${t.completed ? "checked" : ""} /></td>
                      <td class="text-xs" style="white-space:nowrap;">${escapeHtml(t.time_slot)}</td>
                      <td class="text-xs"><strong>${escapeHtml(t.subject_code || "")}</strong> ${escapeHtml(t.subject_name)}</td>
                      <td>
                        <div style="font-weight:500;${t.completed ? "text-decoration:line-through;" : ""}">${escapeHtml(t.title)}</div>
                        <div class="text-xs text-muted">${escapeHtml(t.unit)} • ${escapeHtml(t.difficulty)}${t.rescheduled ? " • Rescheduled" : ""}</div>
                      </td>
                      <td><span class="badge ${tb.cls}">${tb.label}</span></td>
                      <td class="text-xs">${t.estimated_minutes} min</td>
                      <td>
                        <div class="flex gap-2 flex-wrap">
                          <a href="${tutorUrl}" class="btn btn-secondary btn-sm" style="padding:0.2rem 0.5rem;font-size:0.72rem;">AI Explain</a>
                          <button type="button" class="btn btn-secondary btn-sm edit-task-btn" data-id="${escapeHtml(t.id)}" style="padding:0.2rem 0.5rem;font-size:0.72rem;">Edit</button>
                        </div>
                      </td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `
    )
    .join("");

  container.querySelectorAll(".task-done-chk").forEach((chk) => {
    chk.addEventListener("change", async () => {
      try {
        activePlan = await api.patch(`/syllabus-planner/tasks/${chk.dataset.id}`, { completed: chk.checked });
        renderActivePlan();
      } catch (err) {
        showToast(err.message, "error");
        chk.checked = !chk.checked;
      }
    });
  });

  container.querySelectorAll(".edit-task-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const task = activePlan.tasks.find((x) => x.id === btn.dataset.id);
      if (task) openEditTaskModal(task);
    });
  });

  renderIcons();
}

async function loadActivePlan() {
  try {
    activePlan = await api.get("/syllabus-planner/active");
    renderActivePlan();
    document.getElementById("upload-section").classList.add("hidden");
  } catch {
    activePlan = null;
  }
}

(async () => {
  const shell = await initAppShell({ activePage: "syllabus-planner", pageTitle: "AI Syllabus Planner" });
  if (!shell) return;

  await loadActivePlan();

  document.getElementById("new-syllabus-btn")?.addEventListener("click", () => {
    document.getElementById("upload-section").classList.remove("hidden");
    document.getElementById("upload-section").scrollIntoView({ behavior: "smooth" });
  });

  document.getElementById("syllabus-upload-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("syllabus-file");
    const file = fileInput.files?.[0];
    if (!file) return;

    const btn = document.getElementById("parse-syllabus-btn");
    const statusEl = document.getElementById("parse-status");
    btn.disabled = true;
    statusEl.classList.remove("hidden");
    statusEl.innerHTML = renderLoadingState("Parsing syllabus PDF with PyMuPDF & Google Gemini...");

    const fd = new FormData();
    fd.append("file", file);
    try {
      currentDraft = await api.post("/syllabus-planner/parse-pdf", fd);
      statusEl.innerHTML = `<div class="alert alert-success">Extracted ${currentDraft.subjects.length} subject(s) from ${escapeHtml(currentDraft.filename)} (${currentDraft.page_count} page(s)). Please review below.</div>`;
      renderReviewEditor();
    } catch (err) {
      statusEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("cancel-review-btn")?.addEventListener("click", () => {
    document.getElementById("review-section").classList.add("hidden");
  });

  document.getElementById("generate-plan-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentDraft) return;
    const btn = document.getElementById("generate-plan-btn");
    btn.disabled = true;
    btn.textContent = "Generating...";
    try {
      const payload = collectReviewedPayload();
      activePlan = await api.post("/syllabus-planner/generate", payload);
      document.getElementById("review-section").classList.add("hidden");
      document.getElementById("upload-section").classList.add("hidden");
      renderActivePlan();
      showToast("Personalized study timetable saved to Firestore!", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Generate Smart Timetable";
    }
  });

  document.getElementById("plan-filter-subject")?.addEventListener("change", renderActivePlan);
  document.getElementById("plan-filter-status")?.addEventListener("change", renderActivePlan);

  document.getElementById("reschedule-missed-btn")?.addEventListener("click", async () => {
    try {
      activePlan = await api.post("/syllabus-planner/reschedule-missed", {});
      renderActivePlan();
      showToast("Missed pending topics rescheduled without losing completed progress.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("delete-plan-btn")?.addEventListener("click", async () => {
    try {
      await api.delete("/syllabus-planner/active");
      activePlan = null;
      renderActivePlan();
      document.getElementById("upload-section").classList.remove("hidden");
      showToast("Study plan cleared.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
})();
