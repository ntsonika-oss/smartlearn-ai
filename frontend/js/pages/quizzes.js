import { initAppShell } from "../components/layout.js";
import {
  renderEmptyState,
  renderIcons,
  renderLoadingState,
  showToast,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { capitalize, escapeHtml, formatDateTime } from "../utils/format.js";

let topics = [];
let materials = [];
let activeQuiz = null;
let selectedAnswers = {};
let quizStartTime = null;

async function loadInitialData() {
  const params = new URLSearchParams(window.location.search);
  const preTopicId = params.get("topic_id") || "";
  const preMaterialId = params.get("material_id") || "";
  const preFocus = params.get("focus") || "";

  try {
    [topics, materials] = await Promise.all([
      api.get("/topics"),
      api.get("/materials"),
    ]);

    const topicSel = document.getElementById("quiz-topic");
    if (!topics.length) {
      topicSel.innerHTML = `<option value="">No topics available — create one in My Learning</option>`;
      document.getElementById("generate-quiz-btn").disabled = true;
    } else {
      topicSel.innerHTML = topics
        .map(
          (t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.title)} (${escapeHtml(t.subject_name)})</option>`
        )
        .join("");
      if (preTopicId && topics.some((t) => t.id === preTopicId)) {
        topicSel.value = preTopicId;
      }
    }

    const matSel = document.getElementById("quiz-material");
    matSel.innerHTML = `<option value="">None (Topic syllabus only)</option>` +
      materials
        .map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.title)} (${escapeHtml(m.subject_name)})</option>`)
        .join("");
    if (preMaterialId && materials.some((m) => m.id === preMaterialId)) {
      matSel.value = preMaterialId;
    }
    if (preFocus) {
      document.getElementById("quiz-focus").value = preFocus;
    }

    await loadHistory();
  } catch (err) {
    document.getElementById("quiz-workspace").innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

async function loadHistory() {
  const container = document.getElementById("quiz-history-container");
  try {
    const history = await api.get("/quizzes/history");
    if (!history.length) {
      container.innerHTML = `<p class="text-muted text-sm">No quiz attempts recorded yet.</p>`;
      return;
    }
    container.innerHTML = `
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Quiz / Topic</th>
              <th>Subject</th>
              <th>Difficulty</th>
              <th>Score</th>
              <th>Weak Concepts</th>
              <th>Completed</th>
            </tr>
          </thead>
          <tbody>
            ${history
              .map(
                (h) => `
              <tr>
                <td>
                  <div style="font-weight:600;color:var(--navy-950)">${escapeHtml(h.topic_title)}</div>
                  <div class="text-xs text-muted">${escapeHtml(h.quiz_title)}</div>
                </td>
                <td>${escapeHtml(h.subject_name)}</td>
                <td><span class="badge badge-neutral">${capitalize(h.difficulty)}</span></td>
                <td>
                  <span class="badge ${h.score_percent >= 75 ? "badge-green" : h.score_percent >= 50 ? "badge-amber" : "badge-red"}">
                    ${h.score_percent}% (${h.correct_count}/${h.total_questions})
                  </span>
                </td>
                <td class="text-xs text-secondary">${h.weak_concepts.length ? escapeHtml(h.weak_concepts.join(", ")) : "None"}</td>
                <td class="text-xs text-muted">${formatDateTime(h.completed_at)}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
  }
}

function renderActiveQuiz() {
  const ws = document.getElementById("quiz-workspace");
  ws.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2>${escapeHtml(activeQuiz.title)}</h2>
          <div class="text-xs text-muted">${escapeHtml(activeQuiz.subject_name)} • ${capitalize(activeQuiz.difficulty)} • ${activeQuiz.num_questions} questions</div>
        </div>
        <span class="badge badge-blue">In Progress</span>
      </div>
      <div id="quiz-questions-list" style="display:flex;flex-direction:column;gap:1.25rem;">
        ${activeQuiz.questions
          .map(
            (q, idx) => `
          <div style="border-bottom:1px solid var(--border-color);padding-bottom:1rem;">
            <div class="flex items-center justify-between gap-2 mb-2">
              <strong>Question ${idx + 1}</strong>
              <span class="badge badge-violet">${escapeHtml(q.concept_tag)}</span>
            </div>
            <p class="mb-3" style="font-weight:500;">${escapeHtml(q.question_text)}</p>
            <div>
              ${q.options
                .map(
                  (opt, optIdx) => `
                <label class="quiz-option ${selectedAnswers[q.id] === optIdx ? "selected" : ""}">
                  <input type="radio" name="q_${escapeHtml(q.id)}" value="${optIdx}" ${selectedAnswers[q.id] === optIdx ? "checked" : ""} data-qid="${escapeHtml(q.id)}" data-idx="${optIdx}" />
                  <span>${escapeHtml(opt)}</span>
                </label>
              `
                )
                .join("")}
            </div>
          </div>
        `
          )
          .join("")}
      </div>
      <div class="flex items-center justify-between mt-4">
        <span class="text-sm text-muted" id="quiz-progress-text">0 of ${activeQuiz.num_questions} answered</span>
        <button type="button" class="btn btn-primary" id="submit-quiz-btn">Submit Quiz for Evaluation</button>
      </div>
    </div>
  `;

  ws.querySelectorAll('input[type="radio"]').forEach((radio) => {
    radio.addEventListener("change", (e) => {
      const qid = e.target.dataset.qid;
      const idx = Number(e.target.dataset.idx);
      selectedAnswers[qid] = idx;
      e.target.closest("div").querySelectorAll(".quiz-option").forEach((lbl) => lbl.classList.remove("selected"));
      e.target.closest(".quiz-option")?.classList.add("selected");
      document.getElementById("quiz-progress-text").textContent =
        `${Object.keys(selectedAnswers).length} of ${activeQuiz.num_questions} answered`;
    });
  });

  document.getElementById("submit-quiz-btn")?.addEventListener("click", handleSubmitQuiz);
}

async function handleSubmitQuiz() {
  if (Object.keys(selectedAnswers).length < activeQuiz.questions.length) {
    return showToast("Please answer all questions before submitting.", "error");
  }
  const btn = document.getElementById("submit-quiz-btn");
  btn.disabled = true;
  btn.textContent = "Evaluating...";

  const elapsed = quizStartTime ? Math.max(1, Math.round((Date.now() - quizStartTime) / 1000)) : null;
  const answers = activeQuiz.questions.map((q) => ({
    question_id: q.id,
    selected_option_index: selectedAnswers[q.id],
  }));

  try {
    const result = await api.post(`/quizzes/${activeQuiz.quiz_id}/submit`, {
      answers,
      time_taken_seconds: elapsed,
    });
    showToast("Quiz evaluated! Retention & revision plan updated.", "success");
    renderQuizResults(result);
    await loadHistory();
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
    btn.textContent = "Submit Quiz for Evaluation";
  }
}

function renderQuizResults(result) {
  const ws = document.getElementById("quiz-workspace");
  ws.innerHTML = `
    <div class="card">
      <div class="card-header flex-wrap">
        <div>
          <h2>Quiz Result: ${result.score_percent}% (${result.correct_count}/${result.total_questions})</h2>
          <div class="text-xs text-muted">${escapeHtml(result.topic_title)} • ${escapeHtml(result.subject_name)}</div>
        </div>
        <div class="flex gap-2 flex-wrap">
          ${
            result.weak_concepts.length
              ? `<button type="button" class="btn btn-secondary btn-sm" id="practice-weak-btn">Practice Weak Concepts</button>`
              : ""
          }
          <a href="./tutor.html?topic_id=${encodeURIComponent(result.topic_id)}" class="btn btn-accent btn-sm">Review with AI Tutor</a>
        </div>
      </div>

      ${
        result.weak_concepts.length
          ? `<div class="alert alert-warning mb-4">Weak concepts detected in this attempt: <strong>${escapeHtml(result.weak_concepts.join(", "))}</strong></div>`
          : `<div class="alert alert-success mb-4">Great job! All concepts in this assessment were answered accurately.</div>`
      }

      <div style="display:flex;flex-direction:column;gap:1rem;">
        ${result.reviews
          .map(
            (r, idx) => `
          <div style="border:1px solid ${r.is_correct ? "var(--green-100)" : "var(--red-100)"};background:${r.is_correct ? "var(--green-50)" : "var(--red-50)"};border-radius:8px;padding:0.9rem;">
            <div class="flex items-center justify-between gap-2 mb-1">
              <strong>Q${idx + 1}. ${escapeHtml(r.question_text)}</strong>
              <span class="badge ${r.is_correct ? "badge-green" : "badge-red"}">${r.is_correct ? "Correct" : "Incorrect"}</span>
            </div>
            <div class="text-sm mt-2">
              <div>Your answer: <strong>${escapeHtml(r.options[r.selected_option_index])}</strong></div>
              ${!r.is_correct ? `<div>Correct answer: <strong>${escapeHtml(r.options[r.correct_option_index])}</strong></div>` : ""}
            </div>
            <p class="text-xs text-secondary mt-2"><strong>Explanation:</strong> ${escapeHtml(r.explanation)}</p>
          </div>
        `
          )
          .join("")}
      </div>
    </div>
  `;

  document.getElementById("practice-weak-btn")?.addEventListener("click", () => {
    document.getElementById("quiz-topic").value = result.topic_id;
    document.getElementById("quiz-focus").value = result.weak_concepts.join(", ");
    window.scrollTo({ top: 0, behavior: "smooth" });
    showToast("Pre-filled weak concepts. Click Generate AI Quiz to practice!", "info");
  });
}

function bindQuizForm() {
  document.getElementById("quiz-config-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const topicId = document.getElementById("quiz-topic").value;
    if (!topicId) return showToast("Please select a topic.", "error");

    const focusRaw = document.getElementById("quiz-focus").value.trim();
    const focusConcepts = focusRaw
      ? focusRaw.split(",").map((s) => s.trim()).filter(Boolean)
      : null;

    const btn = document.getElementById("generate-quiz-btn");
    btn.disabled = true;
    document.getElementById("quiz-workspace").innerHTML = renderLoadingState(
      "Generating topic-specific MCQs with Google Gemini AI..."
    );

    try {
      activeQuiz = await api.post("/quizzes/generate", {
        topic_id: topicId,
        material_id: document.getElementById("quiz-material").value || null,
        difficulty: document.getElementById("quiz-difficulty").value,
        num_questions: Number(document.getElementById("quiz-count").value),
        focus_concepts: focusConcepts,
      });
      selectedAnswers = {};
      quizStartTime = Date.now();
      renderActiveQuiz();
    } catch (err) {
      document.getElementById("quiz-workspace").innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    } finally {
      btn.disabled = false;
    }
  });
}

(async () => {
  const shell = await initAppShell({ activePage: "quizzes", pageTitle: "AI Quiz Generator" });
  if (!shell) return;
  renderIcons();
  bindQuizForm();
  await loadInitialData();
})();
