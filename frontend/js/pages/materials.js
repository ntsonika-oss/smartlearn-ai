import { initAppShell } from "../components/layout.js";
import {
  confirmAction,
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  showToast,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { escapeHtml, formatDate, formatFileSize } from "../utils/format.js";
import { validatePdfFile, validateRequired } from "../utils/validate.js";

let subjects = [];
let topics = [];
let materials = [];
let selectedMaterialId = null;

async function refreshMaterials() {
  const listEl = document.getElementById("materials-list");
  listEl.innerHTML = renderLoadingState("Loading study materials...");

  try {
    [subjects, topics, materials] = await Promise.all([
      api.get("/subjects"),
      api.get("/topics"),
      api.get("/materials"),
    ]);
    populateUploadSelects();
    renderMaterialsList();
    if (selectedMaterialId) {
      const found = materials.find((m) => m.id === selectedMaterialId);
      if (found) renderInspector(found);
    }
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

function populateUploadSelects() {
  const subSel = document.getElementById("mat-subject");
  const topicSel = document.getElementById("mat-topic");
  const uploadBtn = document.getElementById("upload-btn");

  if (!subjects.length) {
    subSel.innerHTML = `<option value="">Create a subject in My Learning first</option>`;
    uploadBtn.disabled = true;
    return;
  }
  uploadBtn.disabled = false;
  subSel.innerHTML = subjects
    .map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.name)}</option>`)
    .join("");

  const renderTopicOptions = () => {
    const sid = subSel.value;
    const filtered = topics.filter((t) => t.subject_id === sid);
    topicSel.innerHTML = `<option value="">None</option>` +
      filtered.map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.title)}</option>`).join("");
  };
  subSel.onchange = renderTopicOptions;
  renderTopicOptions();
}

function renderMaterialsList() {
  const listEl = document.getElementById("materials-list");
  if (!materials.length) {
    listEl.innerHTML = renderEmptyState({
      icon: "file-text",
      title: "No PDF materials uploaded yet",
      description: "Upload lecture slides or textbook chapters to generate summaries, page-cited Q&A, and PDF-grounded quizzes.",
    });
    renderIcons();
    return;
  }

  listEl.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:0.75rem;">
      ${materials
        .map(
          (m) => `
        <div class="card" style="padding:0.9rem;border:${m.id === selectedMaterialId ? "2px solid var(--blue-600)" : "1px solid var(--border-color)"};">
          <div class="flex items-center justify-between gap-2">
            <div>
              <div style="font-weight:600;color:var(--navy-950);">${escapeHtml(m.title)}</div>
              <div class="text-xs text-muted">
                ${escapeHtml(m.subject_name)}${m.topic_title ? ` • ${escapeHtml(m.topic_title)}` : ""}
              </div>
              <div class="text-xs text-secondary mt-1">
                ${m.page_count} pages${m.ocr_pages_count ? ` (${m.ocr_pages_count} OCR)` : ""} • ${m.chunk_count} indexed chunks • ${formatFileSize(m.file_size_bytes)} • ${m.storage_backend === "local_fallback" ? "Local PDF + Firestore" : "Firebase Storage"} • ${formatDate(m.created_at)}
              </div>
            </div>
            <div class="flex gap-1">
              <button type="button" class="btn btn-secondary btn-sm inspect-mat-btn" data-id="${escapeHtml(m.id)}">Open</button>
              <button type="button" class="btn btn-ghost btn-sm delete-mat-btn" data-id="${escapeHtml(m.id)}" style="color:var(--red-600)">
                <i data-lucide="trash-2" style="width:14px;height:14px"></i>
              </button>
            </div>
          </div>
        </div>
      `
        )
        .join("")}
    </div>
  `;

  listEl.querySelectorAll(".inspect-mat-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      selectedMaterialId = btn.dataset.id;
      const mat = materials.find((m) => m.id === selectedMaterialId);
      renderMaterialsList();
      renderInspector(mat);
    })
  );
  listEl.querySelectorAll(".delete-mat-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      const mat = materials.find((m) => m.id === btn.dataset.id);
      confirmAction({
        title: "Delete Study Material",
        message: `Delete "${mat.title}" from Firebase Storage and Firestore?`,
        onConfirm: async () => {
          await api.delete(`/materials/${mat.id}`);
          if (selectedMaterialId === mat.id) {
            selectedMaterialId = null;
            document.getElementById("material-inspector").innerHTML =
              `<p class="text-muted text-sm">Select an uploaded PDF to inspect.</p>`;
          }
          showToast("Study material deleted.", "success");
          await refreshMaterials();
        },
      });
    })
  );
  renderIcons();
}

function renderInspector(mat) {
  const panel = document.getElementById("material-inspector");
  panel.innerHTML = `
    <div class="mb-3">
      <div class="text-xs text-muted">${escapeHtml(mat.original_filename)}</div>
      <h2 class="mt-1">${escapeHtml(mat.title)}</h2>
      <div class="flex gap-2 mt-2 flex-wrap">
        <button type="button" class="btn btn-primary btn-sm" id="summarize-mat-btn">
          <i data-lucide="sparkles" style="width:14px;height:14px"></i> ${mat.has_summary ? "Regenerate AI Summary" : "Generate AI Summary"}
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="read-pages-btn">
          <i data-lucide="book-open" style="width:14px;height:14px"></i> Read Extracted Pages
        </button>
        ${
          mat.topic_id
            ? `<a href="./quizzes.html?topic_id=${encodeURIComponent(mat.topic_id)}&material_id=${encodeURIComponent(mat.id)}" class="btn btn-secondary btn-sm">Generate MCQs</a>`
            : `<a href="./quizzes.html?material_id=${encodeURIComponent(mat.id)}" class="btn btn-secondary btn-sm">Generate MCQs</a>`
        }
      </div>
    </div>

    <div id="mat-reader-section" class="mb-4 hidden"></div>

    <div id="mat-summary-section" class="mb-4">
      ${
        mat.ai_summary
          ? `<div style="background:var(--bg-page);border:1px solid var(--border-color);border-radius:8px;padding:0.85rem;">
              <h3>Overall Summary</h3>
              <p class="text-sm text-secondary mt-1" style="white-space:pre-wrap;">${escapeHtml(mat.ai_summary)}</p>
              ${
                mat.chapter_summaries
                  ? `<h3 class="mt-3">Section / Chapter Breakdown</h3>
                     <p class="text-sm text-secondary mt-1" style="white-space:pre-wrap;">${escapeHtml(mat.chapter_summaries)}</p>`
                  : ""
              }
            </div>`
          : `<p class="text-xs text-muted">Click "Generate AI Summary" to create overall and section-wise summaries via Gemini.</p>`
      }
    </div>

    <div style="border-top:1px solid var(--border-color);padding-top:1rem;">
      <h3>Ask or Explain Concepts From This Document</h3>
      <p class="text-xs text-muted mt-1 mb-2">Uses PyMuPDF chunk retrieval + Gemini with page citations.</p>
      <div class="flex gap-2 mb-3 flex-wrap">
        <input class="form-input" id="mat-ask-input" style="flex:1;min-width:180px;" placeholder="Ask a question or enter a concept to explain..." />
        <button type="button" class="btn btn-accent" id="mat-ask-btn">Ask</button>
        <button type="button" class="btn btn-secondary" id="mat-explain-btn">Explain Concept</button>
      </div>
      <div id="mat-qa-output"></div>
    </div>
  `;

  panel.querySelector("#summarize-mat-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const defaultLabel = mat.has_summary ? "Regenerate AI Summary" : "Generate AI Summary";
    btn.disabled = true;
    btn.textContent = "Summarizing...";
    try {
      const updated = await api.post(`/materials/${mat.id}/summarize`, {});
      showToast("AI summary generated.", "success");
      materials = materials.map((item) => (item.id === updated.id ? updated : item));
      renderInspector(updated);
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
      btn.innerHTML = `<i data-lucide="sparkles" style="width:14px;height:14px"></i> ${defaultLabel}`;
      renderIcons();
    }
  });

  panel.querySelector("#read-pages-btn")?.addEventListener("click", async (e) => {
    const readerEl = panel.querySelector("#mat-reader-section");
    if (!readerEl.classList.contains("hidden")) {
      readerEl.classList.add("hidden");
      e.currentTarget.innerHTML = `<i data-lucide="book-open" style="width:14px;height:14px"></i> Read Extracted Pages`;
      renderIcons();
      return;
    }
    readerEl.classList.remove("hidden");
    readerEl.innerHTML = renderLoadingState("Loading extracted PDF pages...");
    try {
      const docData = await api.get(`/materials/${mat.id}/pages`);
      if (!docData.pages.length) {
        readerEl.innerHTML = `<p class="text-xs text-muted">No extracted pages stored for this material.</p>`;
      } else {
        readerEl.innerHTML = `
          <div style="background:var(--bg-page);border:1px solid var(--border-color);border-radius:8px;padding:0.85rem;max-height:320px;overflow-y:auto;">
            <div class="flex items-center justify-between mb-2">
              <h3>Document Reader (${docData.pages.length} page(s))</h3>
            </div>
            <div style="display:flex;flex-direction:column;gap:0.75rem;">
              ${docData.pages
                .map(
                  (pg) => `
                  <div style="background:#fff;border:1px solid var(--border-color);border-radius:6px;padding:0.65rem;">
                    <div class="flex items-center justify-between mb-1">
                      <strong class="text-xs">Page ${pg.page_number}</strong>
                      ${pg.ocr_used ? `<span class="badge badge-violet">OCR</span>` : ""}
                    </div>
                    <p class="text-xs text-secondary" style="white-space:pre-wrap;line-height:1.55;">${escapeHtml(pg.text)}</p>
                  </div>
                `
                )
                .join("")}
            </div>
          </div>
        `;
      }
      e.currentTarget.innerHTML = `<i data-lucide="eye-off" style="width:14px;height:14px"></i> Hide Reader`;
      renderIcons();
    } catch (err) {
      readerEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    }
  });

  const runMaterialQuery = async (mode) => {
    const q = panel.querySelector("#mat-ask-input").value.trim();
    if (q.length < 2) {
      return showToast(
        mode === "explain" ? "Enter a concept name to explain." : "Enter a question about this PDF.",
        "error"
      );
    }
    const out = panel.querySelector("#mat-qa-output");
    out.innerHTML = renderLoadingState("Retrieving relevant chunks and generating grounded answer...");
    try {
      const res =
        mode === "explain"
          ? await api.post(`/materials/${mat.id}/explain`, { concept: q })
          : await api.post(`/materials/${mat.id}/ask`, { question: q });
      out.innerHTML = `
        <div style="background:var(--blue-50);border:1px solid var(--blue-100);border-radius:8px;padding:0.85rem;">
          <div class="text-sm" style="white-space:pre-wrap;">${escapeHtml(res.answer)}</div>
          <div class="mt-3 text-xs text-muted">
            <strong>Retrieved Sources:</strong>
            ${res.sources
              .map(
                (s) => `<div class="mt-1">• <strong>Page ${s.page_number}</strong> (relevance ${s.score}): "${escapeHtml(s.excerpt)}"</div>`
              )
              .join("")}
          </div>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    }
  };

  panel.querySelector("#mat-ask-btn")?.addEventListener("click", () => runMaterialQuery("ask"));
  panel.querySelector("#mat-explain-btn")?.addEventListener("click", () => runMaterialQuery("explain"));
  panel.querySelector("#mat-ask-input")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runMaterialQuery("ask");
    }
  });

  renderIcons();
}

function bindUploadForm() {
  document.getElementById("upload-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = document.getElementById("mat-title").value.trim();
    const subjectId = document.getElementById("mat-subject").value;
    const topicId = document.getElementById("mat-topic").value;
    const fileInput = document.getElementById("mat-file");
    const file = fileInput.files?.[0];

    const titleErr = validateRequired(title, "Title");
    if (titleErr) return showToast(titleErr, "error");
    const fileErr = validatePdfFile(file, 15);
    if (fileErr) return showToast(fileErr, "error");

    const formData = new FormData();
    formData.append("subject_id", subjectId);
    formData.append("title", title);
    if (topicId) formData.append("topic_id", topicId);
    formData.append("file", file);

    const btn = document.getElementById("upload-btn");
    btn.disabled = true;
    btn.textContent = "Uploading & Indexing...";

    try {
      const created = await api.post("/materials/upload", formData);
      showToast("PDF uploaded and indexed!", "success");
      document.getElementById("upload-form").reset();
      selectedMaterialId = created.id;
      await refreshMaterials();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<i data-lucide="upload" style="width:16px;height:16px"></i> Upload &amp; Extract Text`;
      renderIcons();
    }
  });
}

(async () => {
  const shell = await initAppShell({ activePage: "materials", pageTitle: "Study Materials" });
  if (!shell) return;
  renderIcons();
  bindUploadForm();
  await refreshMaterials();
})();
