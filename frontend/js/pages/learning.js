import { initAppShell } from "../components/layout.js";
import {
  closeModal,
  confirmAction,
  openModal,
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  showToast,
  statusBadge,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { capitalize, escapeHtml, formatDate, formatDateTime, formatMinutes } from "../utils/format.js";

let subjects = [];
let topics = [];
let sessions = [];
let selectedSubjectId = "";

async function refreshData() {
  const subjectsStrip = document.getElementById("subjects-strip");
  const topicsContainer = document.getElementById("topics-table-container");
  const historyContainer = document.getElementById("study-history-container");

  topicsContainer.innerHTML = renderLoadingState("Loading subjects and topics...");

  try {
    [subjects, topics, sessions] = await Promise.all([
      api.get("/subjects"),
      api.get("/topics"),
      api.get("/study-sessions?limit=25"),
    ]);
    renderSubjectFilter();
    renderSubjects();
    renderTopics();
    renderSessions();
  } catch (err) {
    subjectsStrip.innerHTML = "";
    topicsContainer.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    historyContainer.innerHTML = "";
  }
}

function renderSubjectFilter() {
  const sel = document.getElementById("filter-subject-select");
  const prev = selectedSubjectId;
  sel.innerHTML = `<option value="">All Subjects</option>` +
    subjects.map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}</option>`).join("");
  sel.value = prev;
}

function renderSubjects() {
  const strip = document.getElementById("subjects-strip");
  if (!subjects.length) {
    strip.innerHTML = "";
    return;
  }
  strip.innerHTML = subjects
    .map(
      (s) => `
      <div class="card" style="border-top:3px solid ${escapeHtml(s.color)};">
        <div class="flex items-center justify-between gap-2">
          <div>
            <div style="font-weight:600;color:var(--navy-950);">${escapeHtml(s.name)}</div>
            <div class="text-xs text-muted">${escapeHtml(s.code || "Subject")} • ${s.completed_topic_count}/${s.topic_count} topics done</div>
          </div>
          <div class="flex gap-1">
            <button type="button" class="btn btn-ghost btn-sm edit-subject-btn" data-id="${escapeHtml(s.id)}" title="Edit Subject">
              <i data-lucide="pencil" style="width:14px;height:14px"></i>
            </button>
            <button type="button" class="btn btn-ghost btn-sm delete-subject-btn" data-id="${escapeHtml(s.id)}" title="Delete Subject" style="color:var(--red-600)">
              <i data-lucide="trash-2" style="width:14px;height:14px"></i>
            </button>
          </div>
        </div>
        ${s.description ? `<p class="text-xs text-secondary mt-2">${escapeHtml(s.description)}</p>` : ""}
        <div class="flex items-center justify-between mt-3">
          <span class="text-xs text-muted">${s.chapters.length} chapter(s)</span>
          <button type="button" class="btn btn-secondary btn-sm add-chapter-btn" data-id="${escapeHtml(s.id)}">+ Chapter</button>
        </div>
      </div>
    `
    )
    .join("");

  strip.querySelectorAll(".edit-subject-btn").forEach((btn) =>
    btn.addEventListener("click", () => openSubjectModal(subjects.find((s) => s.id === btn.dataset.id)))
  );
  strip.querySelectorAll(".delete-subject-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      const s = subjects.find((item) => item.id === btn.dataset.id);
      if (!s) return;
      confirmAction({
        title: "Delete Subject",
        message: `Delete "${s.name}" and all topics under it? This cannot be undone.`,
        onConfirm: async () => {
          await api.delete(`/subjects/${s.id}`);
          showToast("Subject deleted.", "success");
          if (selectedSubjectId === s.id) selectedSubjectId = "";
          await refreshData();
        },
      });
    })
  );
  strip.querySelectorAll(".add-chapter-btn").forEach((btn) =>
    btn.addEventListener("click", () => openChapterModal(btn.dataset.id))
  );
  renderIcons();
}

function renderTopics() {
  const container = document.getElementById("topics-table-container");
  const filtered = selectedSubjectId
    ? topics.filter((t) => t.subject_id === selectedSubjectId)
    : topics;

  if (!subjects.length) {
    container.innerHTML = renderEmptyState({
      icon: "folder-plus",
      title: "No subjects created yet",
      description: "Create your first subject (e.g. Data Structures, Operating Systems) before adding topics.",
      actionHtml: `<button type="button" class="btn btn-primary" id="empty-add-subj">Add First Subject</button>`,
    });
    document.getElementById("empty-add-subj")?.addEventListener("click", () => openSubjectModal(null));
    renderIcons();
    return;
  }

  if (!filtered.length) {
    container.innerHTML = renderEmptyState({
      icon: "book-open",
      title: "No topics found",
      description: "Add a topic to track difficulty, study sessions, and AI retention predictions.",
      actionHtml: `<button type="button" class="btn btn-primary" id="empty-add-topic">Add Topic</button>`,
    });
    document.getElementById("empty-add-topic")?.addEventListener("click", () => openTopicModal(null));
    renderIcons();
    return;
  }

  container.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>Topic</th>
            <th>Subject / Chapter</th>
            <th>Difficulty</th>
            <th>Status</th>
            <th>Last Studied</th>
            <th>Sessions</th>
            <th>Latest Quiz</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered
            .map(
              (t) => `
              <tr>
                <td style="font-weight:600;color:var(--navy-950)">${escapeHtml(t.title)}</td>
                <td>
                  <div>${escapeHtml(t.subject_name)}</div>
                  <div class="text-xs text-muted">${escapeHtml(t.chapter)}</div>
                </td>
                <td><span class="badge badge-neutral">${capitalize(t.difficulty)}</span></td>
                <td>${statusBadge(t.status)}</td>
                <td class="text-secondary">${formatDate(t.last_studied_at)}</td>
                <td>${t.total_study_sessions} (${formatMinutes(t.total_study_minutes)})</td>
                <td>${t.latest_quiz_score !== null && t.latest_quiz_score !== undefined ? `${t.latest_quiz_score}%` : "—"}</td>
                <td>
                  <div class="flex gap-1">
                    <button type="button" class="btn btn-secondary btn-sm quick-study-btn" data-id="${escapeHtml(t.id)}" title="Log study session">Study</button>
                    <button type="button" class="btn btn-ghost btn-sm edit-topic-btn" data-id="${escapeHtml(t.id)}" title="Edit topic"><i data-lucide="pencil" style="width:14px;height:14px"></i></button>
                    <button type="button" class="btn btn-ghost btn-sm delete-topic-btn" data-id="${escapeHtml(t.id)}" title="Delete topic" style="color:var(--red-600)"><i data-lucide="trash-2" style="width:14px;height:14px"></i></button>
                  </div>
                </td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;

  container.querySelectorAll(".quick-study-btn").forEach((btn) =>
    btn.addEventListener("click", () => openStudySessionModal(btn.dataset.id))
  );
  container.querySelectorAll(".edit-topic-btn").forEach((btn) =>
    btn.addEventListener("click", () => openTopicModal(topics.find((t) => t.id === btn.dataset.id)))
  );
  container.querySelectorAll(".delete-topic-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      const t = topics.find((item) => item.id === btn.dataset.id);
      if (!t) return;
      confirmAction({
        title: "Delete Topic",
        message: `Delete "${t.title}"?`,
        onConfirm: async () => {
          await api.delete(`/topics/${t.id}`);
          showToast("Topic deleted.", "success");
          await refreshData();
        },
      });
    })
  );
  renderIcons();
}

function renderSessions() {
  const container = document.getElementById("study-history-container");
  if (!sessions.length) {
    container.innerHTML = `<p class="text-muted text-sm">No study sessions logged yet.</p>`;
    return;
  }
  container.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>Topic</th>
            <th>Subject</th>
            <th>Duration</th>
            <th>Focus</th>
            <th>Studied At</th>
            <th>Notes</th>
          </tr>
        </thead>
        <tbody>
          ${sessions
            .map(
              (s) => `
              <tr>
                <td style="font-weight:500">${escapeHtml(s.topic_title)}</td>
                <td class="text-secondary">${escapeHtml(s.subject_name)}</td>
                <td>${formatMinutes(s.duration_minutes)}</td>
                <td>${s.focus_rating}/5</td>
                <td class="text-secondary">${formatDateTime(s.studied_at)}</td>
                <td class="text-muted text-xs">${escapeHtml(s.notes || "—")}</td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function openSubjectModal(existing = null) {
  const isEdit = Boolean(existing);
  const modal = openModal({
    title: isEdit ? "Edit Subject" : "Add Subject",
    bodyHtml: `
      <form id="subject-form">
        <div class="form-group">
          <label class="form-label" for="subj-name">Subject Name</label>
          <input class="form-input" id="subj-name" value="${escapeHtml(existing?.name || "")}" placeholder="e.g. Data Structures & Algorithms" required />
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="subj-code">Course Code</label>
            <input class="form-input" id="subj-code" value="${escapeHtml(existing?.code || "")}" placeholder="CS301" />
          </div>
          <div class="form-group">
            <label class="form-label" for="subj-color">Accent Color</label>
            <input class="form-input" id="subj-color" type="color" value="${escapeHtml(existing?.color || "#1e3a8a")}" style="height:38px;padding:2px;" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="subj-hours">Target Study Hours</label>
          <input class="form-input" id="subj-hours" type="number" min="1" max="500" step="0.5" value="${existing?.target_hours ?? 15}" />
        </div>
        <div class="form-group">
          <label class="form-label" for="subj-desc">Description</label>
          <textarea class="form-textarea" id="subj-desc" placeholder="Optional syllabus notes">${escapeHtml(existing?.description || "")}</textarea>
        </div>
      </form>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="modal-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="modal-save">${isEdit ? "Save Changes" : "Create Subject"}</button>
    `,
  });

  modal.querySelector("#modal-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#modal-save")?.addEventListener("click", async () => {
    const name = modal.querySelector("#subj-name").value.trim();
    if (name.length < 2) return showToast("Subject name must be at least 2 characters.", "error");
    const payload = {
      name,
      code: modal.querySelector("#subj-code").value.trim() || null,
      color: modal.querySelector("#subj-color").value,
      target_hours: Number(modal.querySelector("#subj-hours").value) || 10,
      description: modal.querySelector("#subj-desc").value.trim() || null,
    };
    const btn = modal.querySelector("#modal-save");
    btn.disabled = true;
    try {
      if (isEdit) {
        await api.patch(`/subjects/${existing.id}`, payload);
        showToast("Subject updated.", "success");
      } else {
        await api.post("/subjects", payload);
        showToast("Subject created.", "success");
      }
      closeModal();
      await refreshData();
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

function openChapterModal(subjectId) {
  const modal = openModal({
    title: "Add Chapter",
    bodyHtml: `
      <div class="form-group">
        <label class="form-label" for="chap-name">Chapter Name</label>
        <input class="form-input" id="chap-name" placeholder="e.g. Chapter 3: Trees and Graphs" />
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="chap-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="chap-save">Add Chapter</button>
    `,
  });
  modal.querySelector("#chap-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#chap-save")?.addEventListener("click", async () => {
    const name = modal.querySelector("#chap-name").value.trim();
    if (!name) return showToast("Enter a chapter name.", "error");
    const btn = modal.querySelector("#chap-save");
    btn.disabled = true;
    try {
      await api.post(`/subjects/${subjectId}/chapters`, { chapter_name: name });
      showToast("Chapter added.", "success");
      closeModal();
      await refreshData();
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

function openTopicModal(existing = null) {
  if (!subjects.length) {
    return showToast("Create a subject first before adding a topic.", "error");
  }
  const isEdit = Boolean(existing);
  const defaultSubId = existing?.subject_id || selectedSubjectId || subjects[0].id;
  const currentSubj = subjects.find((s) => s.id === defaultSubId) || subjects[0];

  const modal = openModal({
    title: isEdit ? "Edit Topic" : "Add Topic",
    bodyHtml: `
      <div class="form-group">
        <label class="form-label" for="top-subj">Subject</label>
        <select class="form-select" id="top-subj" ${isEdit ? "disabled" : ""}>
          ${subjects.map((s) => `<option value="${escapeHtml(s.id)}" ${s.id === defaultSubId ? "selected" : ""}>${escapeHtml(s.name)}</option>`).join("")}
        </select>
      </div>
      <div class="form-group">
        <label class="form-label" for="top-chapter">Chapter</label>
        <input class="form-input" id="top-chapter" list="chapter-suggestions" value="${escapeHtml(existing?.chapter || currentSubj.chapters[0] || "General")}" />
        <datalist id="chapter-suggestions">
          ${(currentSubj.chapters || []).map((c) => `<option value="${escapeHtml(c)}"></option>`).join("")}
        </datalist>
      </div>
      <div class="form-group">
        <label class="form-label" for="top-title">Topic Title</label>
        <input class="form-input" id="top-title" value="${escapeHtml(existing?.title || "")}" placeholder="e.g. AVL Trees & Rotations" />
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label" for="top-diff">Difficulty</label>
          <select class="form-select" id="top-diff">
            <option value="easy" ${existing?.difficulty === "easy" ? "selected" : ""}>Easy</option>
            <option value="medium" ${!existing || existing?.difficulty === "medium" ? "selected" : ""}>Medium</option>
            <option value="hard" ${existing?.difficulty === "hard" ? "selected" : ""}>Hard</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="top-status">Study Status</label>
          <select class="form-select" id="top-status">
            <option value="not_started" ${existing?.status === "not_started" ? "selected" : ""}>Not Started</option>
            <option value="in_progress" ${existing?.status === "in_progress" ? "selected" : ""}>In Progress</option>
            <option value="completed" ${existing?.status === "completed" ? "selected" : ""}>Completed</option>
            <option value="needs_revision" ${existing?.status === "needs_revision" ? "selected" : ""}>Needs Revision</option>
          </select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label" for="top-desc">Description / Key Concepts</label>
        <textarea class="form-textarea" id="top-desc" placeholder="Core concepts to cover">${escapeHtml(existing?.description || "")}</textarea>
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="top-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="top-save">${isEdit ? "Save Changes" : "Create Topic"}</button>
    `,
  });

  modal.querySelector("#top-subj")?.addEventListener("change", (e) => {
    const picked = subjects.find((s) => s.id === e.target.value);
    const list = modal.querySelector("#chapter-suggestions");
    if (list && picked) {
      list.innerHTML = (picked.chapters || []).map((c) => `<option value="${escapeHtml(c)}"></option>`).join("");
    }
  });
  modal.querySelector("#top-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#top-save")?.addEventListener("click", async () => {
    const title = modal.querySelector("#top-title").value.trim();
    if (title.length < 2) return showToast("Topic title must be at least 2 characters.", "error");

    const payload = {
      subject_id: modal.querySelector("#top-subj").value,
      chapter: modal.querySelector("#top-chapter").value.trim() || "General",
      title,
      difficulty: modal.querySelector("#top-diff").value,
      status: modal.querySelector("#top-status").value,
      description: modal.querySelector("#top-desc").value.trim() || null,
    };

    const btn = modal.querySelector("#top-save");
    btn.disabled = true;
    try {
      if (isEdit) {
        delete payload.subject_id;
        await api.patch(`/topics/${existing.id}`, payload);
        showToast("Topic updated.", "success");
      } else {
        await api.post("/topics", payload);
        showToast("Topic created.", "success");
      }
      closeModal();
      await refreshData();
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

function openStudySessionModal(preselectedTopicId = "") {
  if (!topics.length) {
    return showToast("Add a topic before logging a study session.", "error");
  }
  const modal = openModal({
    title: "Log Study Session",
    bodyHtml: `
      <div class="form-group">
        <label class="form-label" for="sess-topic">Topic</label>
        <select class="form-select" id="sess-topic">
          ${topics
            .map(
              (t) => `<option value="${escapeHtml(t.id)}" ${t.id === preselectedTopicId ? "selected" : ""}>${escapeHtml(t.title)} (${escapeHtml(t.subject_name)})</option>`
            )
            .join("")}
        </select>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label" for="sess-duration">Duration (minutes)</label>
          <input class="form-input" id="sess-duration" type="number" min="5" max="600" value="45" />
        </div>
        <div class="form-group">
          <label class="form-label" for="sess-focus">Focus Rating (1-5)</label>
          <select class="form-select" id="sess-focus">
            <option value="5">5 — Deep Focus</option>
            <option value="4" selected>4 — Good Focus</option>
            <option value="3">3 — Moderate</option>
            <option value="2">2 — Distracted</option>
            <option value="1">1 — Low Focus</option>
          </select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label" for="sess-notes">Session Notes</label>
        <textarea class="form-textarea" id="sess-notes" placeholder="What did you cover?"></textarea>
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="sess-cancel">Cancel</button>
      <button type="button" class="btn btn-primary" id="sess-save">Save Session</button>
    `,
  });

  modal.querySelector("#sess-cancel")?.addEventListener("click", closeModal);
  modal.querySelector("#sess-save")?.addEventListener("click", async () => {
    const duration = Number(modal.querySelector("#sess-duration").value);
    if (!duration || duration < 5) return showToast("Duration must be at least 5 minutes.", "error");

    const btn = modal.querySelector("#sess-save");
    btn.disabled = true;
    try {
      await api.post("/study-sessions", {
        topic_id: modal.querySelector("#sess-topic").value,
        duration_minutes: duration,
        focus_rating: Number(modal.querySelector("#sess-focus").value),
        notes: modal.querySelector("#sess-notes").value.trim() || null,
      });
      showToast("Study session logged & retention updated.", "success");
      closeModal();
      await refreshData();
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });
}

(async () => {
  const shell = await initAppShell({ activePage: "learning", pageTitle: "My Learning" });
  if (!shell) return;
  document.getElementById("add-subject-btn")?.addEventListener("click", () => openSubjectModal(null));
  document.getElementById("add-topic-btn")?.addEventListener("click", () => openTopicModal(null));
  document.getElementById("log-session-btn")?.addEventListener("click", () => openStudySessionModal(""));
  document.getElementById("filter-subject-select")?.addEventListener("change", (e) => {
    selectedSubjectId = e.target.value;
    renderTopics();
  });
  await refreshData();
})();
