import { initAppShell } from "../components/layout.js";
import {
  confirmAction,
  renderIcons,
  showToast,
} from "../components/ui.js";
import { api } from "../services/api.js";
import { escapeHtml } from "../utils/format.js";

let conversations = [];
let activeConversationId = null;

async function initTutor() {
  const params = new URLSearchParams(window.location.search);
  const preTopic = params.get("topic_id") || "";
  const preMaterial = params.get("material_id") || "";
  const preSubject = params.get("subject") || "VTU ECE 5th Semester";
  const preCode = params.get("code") || "";
  const prePreset = params.get("preset") || "";
  const subjectLabel = preCode ? `${preCode} (${preSubject})` : preSubject;

  const quickPrompts = [
    { key: "explain", label: "Explain Simply", mode: "explain", text: `Explain a key concept from ${subjectLabel} in simple English with an example.` },
    { key: "exam", label: "Exam Answer (10M)", mode: "explain", text: `Write a VTU exam-oriented 10-mark structured answer for an important topic in ${subjectLabel}.` },
    { key: "numerical", label: "Solve Numerical", mode: "practice", text: `Show one important university-exam numerical problem from ${subjectLabel} with step-by-step solution.` },
    { key: "important", label: "Important Qs", mode: "practice", text: `List 5 high-priority VTU exam questions for ${subjectLabel} grouped by difficulty.` },
    { key: "backlog", label: "Backlog Prep", mode: "study_plan", text: `Give a focused backlog-clearing study plan for ${subjectLabel} prioritizing high-scoring topics.` },
    { key: "notes", label: "Short Revision Notes", mode: "summary", text: `Give concise bullet-point revision notes and key formulas for ${subjectLabel}.` },
  ];

  const chipsEl = document.getElementById("ece-quick-prompts");
  if (chipsEl) {
    chipsEl.innerHTML = quickPrompts
      .map((p) => `<button type="button" class="btn btn-secondary btn-sm ece-chip-btn" data-mode="${p.mode}" data-text="${escapeHtml(p.text)}" style="font-size:0.75rem;padding:0.25rem 0.6rem;">${escapeHtml(p.label)}</button>`)
      .join("");
    chipsEl.querySelectorAll(".ece-chip-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const modeEl = document.getElementById("tutor-mode");
        const inputEl = document.getElementById("tutor-input");
        if (modeEl) modeEl.value = btn.dataset.mode;
        if (inputEl) {
          inputEl.value = btn.dataset.text;
          inputEl.focus();
        }
      });
    });
  }

  if (prePreset) {
    const match = quickPrompts.find((p) => p.key === prePreset);
    if (match) {
      const modeEl = document.getElementById("tutor-mode");
      const inputEl = document.getElementById("tutor-input");
      if (modeEl) modeEl.value = match.mode;
      if (inputEl) inputEl.value = match.text;
    }
  }

  try {
    const [topics, materials, convs] = await Promise.all([
      api.get("/topics"),
      api.get("/materials"),
      api.get("/tutor/conversations"),
    ]);
    conversations = convs;

    const topicSel = document.getElementById("tutor-topic");
    topicSel.innerHTML = `<option value="">General Engineering</option>` +
      topics.map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.title)} (${escapeHtml(t.subject_name)})</option>`).join("");
    if (preTopic) topicSel.value = preTopic;

    const matSel = document.getElementById("tutor-material");
    matSel.innerHTML = `<option value="">No document attached</option>` +
      materials.map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.title)}</option>`).join("");
    if (preMaterial) matSel.value = preMaterial;

    renderConversationList();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderConversationList() {
  const listEl = document.getElementById("conv-list");
  const clearBtn = document.getElementById("clear-conv-btn");
  clearBtn.classList.toggle("hidden", !activeConversationId);

  if (!conversations.length) {
    listEl.innerHTML = `<p class="text-xs text-muted">No previous conversations yet.</p>`;
    return;
  }

  listEl.innerHTML = conversations
    .map(
      (c) => `
      <button type="button" class="btn ${c.id === activeConversationId ? "btn-primary" : "btn-ghost"} btn-sm conv-item-btn" data-id="${escapeHtml(c.id)}" style="justify-content:flex-start;text-align:left;overflow:hidden;text-overflow:ellipsis;">
        ${escapeHtml(c.title)}
      </button>
    `
    )
    .join("");

  listEl.querySelectorAll(".conv-item-btn").forEach((btn) =>
    btn.addEventListener("click", () => loadConversation(btn.dataset.id))
  );
}

async function loadConversation(convId) {
  activeConversationId = convId;
  renderConversationList();
  try {
    const conv = await api.get(`/tutor/conversations/${convId}`);
    if (conv.topic_id) document.getElementById("tutor-topic").value = conv.topic_id;
    if (conv.material_id) document.getElementById("tutor-material").value = conv.material_id;
    renderMessages(conv.messages || []);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderMessages(messages) {
  const box = document.getElementById("chat-messages");
  if (!messages.length) {
    box.innerHTML = `
      <div class="empty-state" style="padding:1.75rem;">
        <div class="empty-state-title">New Tutor Session</div>
        <div class="empty-state-desc">Ask any question, request a concept explanation, or attach a PDF for grounded answers.</div>
      </div>
    `;
    return;
  }

  box.innerHTML = messages
    .map((m) => {
      const sourcesHtml =
        m.sources && m.sources.length
          ? `<div class="text-xs mt-2" style="border-top:1px solid var(--border-color);padding-top:0.4rem;color:var(--text-muted);">
              Sources: ${m.sources.map((s) => `Page ${s.page_number}`).join(", ")}
            </div>`
          : "";
      return `
        <div class="chat-bubble ${m.role === "user" ? "user" : "assistant"}">
          <div>${escapeHtml(m.content)}</div>
          ${sourcesHtml}
        </div>
      `;
    })
    .join("");

  box.scrollTop = box.scrollHeight;
}

function bindTutorEvents() {
  document.getElementById("new-chat-btn")?.addEventListener("click", () => {
    activeConversationId = null;
    renderConversationList();
    renderMessages([]);
  });

  document.getElementById("clear-conv-btn")?.addEventListener("click", () => {
    if (!activeConversationId) return;
    confirmAction({
      title: "Delete Conversation",
      message: "Permanently clear this tutor conversation?",
      confirmLabel: "Clear",
      onConfirm: async () => {
        await api.delete(`/tutor/conversations/${activeConversationId}`);
        conversations = conversations.filter((c) => c.id !== activeConversationId);
        activeConversationId = null;
        renderConversationList();
        renderMessages([]);
        showToast("Conversation deleted.", "success");
      },
    });
  });

  document.getElementById("tutor-input")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.getElementById("tutor-form")?.requestSubmit();
    }
  });

  document.getElementById("tutor-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("tutor-input");
    const prompt = input.value.trim();
    if (prompt.length < 2) return showToast("Please enter a question or prompt.", "error");

    const btn = document.getElementById("tutor-send-btn");
    btn.disabled = true;

    const box = document.getElementById("chat-messages");
    const loadingBubble = document.createElement("div");
    loadingBubble.className = "chat-bubble assistant";
    loadingBubble.innerHTML = `<span class="spinner" style="width:14px;height:14px;vertical-align:middle;margin-right:6px;"></span> Thinking with Gemini AI...`;

    const tempUser = document.createElement("div");
    tempUser.className = "chat-bubble user";
    tempUser.textContent = prompt;
    if (box.querySelector(".empty-state")) box.innerHTML = "";
    box.appendChild(tempUser);
    box.appendChild(loadingBubble);
    box.scrollTop = box.scrollHeight;
    input.value = "";

    try {
      const conv = await api.post("/tutor/chat", {
        prompt,
        mode: document.getElementById("tutor-mode").value,
        conversation_id: activeConversationId,
        topic_id: document.getElementById("tutor-topic").value || null,
        material_id: document.getElementById("tutor-material").value || null,
      });
      activeConversationId = conv.id;
      conversations = await api.get("/tutor/conversations");
      renderConversationList();
      renderMessages(conv.messages || []);
    } catch (err) {
      loadingBubble.remove();
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  });
}

(async () => {
  const shell = await initAppShell({ activePage: "tutor", pageTitle: "AI Learning Assistant" });
  if (!shell) return;
  renderIcons();
  bindTutorEvents();
  await initTutor();
})();
