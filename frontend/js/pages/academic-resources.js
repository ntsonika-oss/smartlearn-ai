import { waitForAuthState } from "../services/auth.js";
import { api } from "../services/api.js";
import { showToast } from "../components/ui.js";
import { escapeHtml } from "../utils/format.js";

const CATEGORY_LABELS = {
  notes: "Notes / Link",
  pyq: "PYQ",
  important_questions: "Important Qs",
  assignment: "Assignment",
};

const CATEGORY_BADGES = {
  notes: "badge-info",
  pyq: "badge-neutral",
  important_questions: "badge-warning",
  assignment: "badge-success",
};

let allSubjects = [];

async function loadSubjectsForResources() {
  try {
    allSubjects = await api.get("/subjects");
    const params = new URLSearchParams(window.location.search);
    const presetSubject = params.get("subject_id") || "";
    const presetCategory = params.get("category") || "";

    const subjectSel = document.getElementById("res-subject");
    const filterSubj = document.getElementById("res-filter-subject");
    const filterCat = document.getElementById("res-filter-category");
    const formCat = document.getElementById("res-category");

    if (subjectSel) {
      subjectSel.innerHTML = allSubjects.length
        ? allSubjects.map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}</option>`).join("")
        : `<option value="">Add a subject in My Learning first</option>`;
      if (presetSubject) subjectSel.value = presetSubject;
    }
    if (filterSubj) {
      filterSubj.innerHTML =
        `<option value="">All Subjects</option>` +
        allSubjects.map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}</option>`).join("");
      if (presetSubject) filterSubj.value = presetSubject;
    }
    if (filterCat && presetCategory) filterCat.value = presetCategory;
    if (formCat && presetCategory && CATEGORY_LABELS[presetCategory]) formCat.value = presetCategory;
  } catch {
    // Handled gracefully when resources list loads
  }
}

async function loadResources() {
  const listEl = document.getElementById("resources-list");
  if (!listEl) return;

  const subjectId = document.getElementById("res-filter-subject")?.value || "";
  const category = document.getElementById("res-filter-category")?.value || "";
  const qs = new URLSearchParams();
  if (subjectId) qs.set("subject_id", subjectId);
  if (category) qs.set("category", category);

  try {
    const items = await api.get(`/academic/resources${qs.toString() ? `?${qs.toString()}` : ""}`);
    if (!items.length) {
      listEl.innerHTML = `<p class="text-muted text-sm">No resources match the selected filter yet. Add a PYQ, important question set, or assignment above.</p>`;
      return;
    }

    listEl.innerHTML = `
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Subject</th>
              <th>Category</th>
              <th>Year / Due</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${items
              .map(
                (item) => `
                <tr>
                  <td>
                    <div style="font-weight:500;">${escapeHtml(item.title)}</div>
                    ${item.description ? `<div class="text-xs text-muted">${escapeHtml(item.description)}</div>` : ""}
                  </td>
                  <td class="text-secondary">${escapeHtml(item.subject_name)}</td>
                  <td><span class="badge ${CATEGORY_BADGES[item.category] || "badge-neutral"}">${escapeHtml(CATEGORY_LABELS[item.category] || item.category)}</span></td>
                  <td class="text-xs">${escapeHtml(item.exam_year || item.due_date || "—")}</td>
                  <td><span class="badge ${item.status === "completed" ? "badge-success" : "badge-neutral"}">${escapeHtml(item.status)}</span></td>
                  <td>
                    <div class="flex gap-2 flex-wrap">
                      ${item.url ? `<a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">Open</a>` : ""}
                      <button type="button" class="btn btn-secondary btn-sm toggle-res-btn" data-id="${escapeHtml(item.id)}" data-status="${escapeHtml(item.status)}">
                        ${item.status === "completed" ? "Reopen" : "Mark Done"}
                      </button>
                      <button type="button" class="btn btn-danger btn-sm del-res-btn" data-id="${escapeHtml(item.id)}">Delete</button>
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

    listEl.querySelectorAll(".toggle-res-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        const nextStatus = btn.getAttribute("data-status") === "completed" ? "pending" : "completed";
        try {
          await api.patch(`/academic/resources/${id}`, { status: nextStatus });
          await loadResources();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    listEl.querySelectorAll(".del-res-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        try {
          await api.delete(`/academic/resources/${id}`);
          showToast("Resource deleted.", "success");
          await loadResources();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

(async () => {
  const authState = await waitForAuthState();
  if (!authState.configured || !authState.user) return;

  await loadSubjectsForResources();
  await loadResources();

  document.getElementById("res-filter-subject")?.addEventListener("change", loadResources);
  document.getElementById("res-filter-category")?.addEventListener("change", loadResources);

  document.getElementById("resource-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const subjectId = document.getElementById("res-subject").value;
    if (!subjectId) {
      showToast("Add a subject in My Learning first.", "error");
      return;
    }
    const category = document.getElementById("res-category").value;
    const yearOrDue = document.getElementById("res-year").value.trim() || null;
    const btn = document.getElementById("res-submit-btn");
    btn.disabled = true;
    try {
      await api.post("/academic/resources", {
        subject_id: subjectId,
        category,
        title: document.getElementById("res-title").value.trim(),
        description: document.getElementById("res-desc").value.trim() || null,
        exam_year: category === "pyq" ? yearOrDue : null,
        due_date: category !== "pyq" ? yearOrDue : null,
        url: document.getElementById("res-url").value.trim() || null,
      });
      e.target.reset();
      showToast("Resource saved.", "success");
      await loadResources();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  });
})();
