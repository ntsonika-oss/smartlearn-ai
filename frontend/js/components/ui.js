import { escapeHtml } from "../utils/format.js";

export function renderIcons() {
  if (typeof window !== "undefined" && window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

export function showToast(message, type = "info") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 3600);
}

export function riskBadge(riskLevel) {
  const level = (riskLevel || "medium").toLowerCase();
  const label = level === "low" ? "Low Risk" : level === "high" ? "High Risk" : "Medium Risk";
  return `<span class="badge badge-${escapeHtml(level)}">${label}</span>`;
}

export function statusBadge(status) {
  const map = {
    completed: { cls: "badge-green", label: "Completed" },
    in_progress: { cls: "badge-blue", label: "In Progress" },
    needs_revision: { cls: "badge-red", label: "Needs Revision" },
    not_started: { cls: "badge-neutral", label: "Not Started" },
  };
  const info = map[status] || map.not_started;
  return `<span class="badge ${info.cls}">${info.label}</span>`;
}

export function renderEmptyState({ icon = "inbox", title, description, actionHtml = "" }) {
  return `
    <div class="empty-state">
      <i data-lucide="${escapeHtml(icon)}" style="width:32px;height:32px;color:var(--text-muted)"></i>
      <div class="empty-state-title">${escapeHtml(title)}</div>
      <div class="empty-state-desc">${escapeHtml(description)}</div>
      ${actionHtml}
    </div>
  `;
}

export function renderLoadingState(message = "Loading...") {
  return `
    <div class="card flex items-center gap-3" style="padding:1.5rem">
      <span class="spinner"></span>
      <span class="text-secondary">${escapeHtml(message)}</span>
    </div>
  `;
}

let activeModalEscHandler = null;

export function openModal({ title, bodyHtml, footerHtml = "" }) {
  closeModal();
  const backdrop = document.createElement("div");
  backdrop.id = "active-modal-backdrop";
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `
    <div class="modal-dialog" role="dialog" aria-modal="true">
      <div class="modal-header">
        <h2>${escapeHtml(title)}</h2>
        <button type="button" class="btn btn-ghost btn-sm" id="modal-close-btn" aria-label="Close">
          <i data-lucide="x" style="width:18px;height:18px"></i>
        </button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
      ${footerHtml ? `<div class="modal-footer">${footerHtml}</div>` : ""}
    </div>
  `;
  document.body.appendChild(backdrop);
  backdrop.querySelector("#modal-close-btn")?.addEventListener("click", closeModal);
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) closeModal();
  });
  activeModalEscHandler = (e) => {
    if (e.key === "Escape") closeModal();
  };
  document.addEventListener("keydown", activeModalEscHandler);
  renderIcons();
  return backdrop;
}

export function closeModal() {
  if (activeModalEscHandler) {
    document.removeEventListener("keydown", activeModalEscHandler);
    activeModalEscHandler = null;
  }
  const existing = document.getElementById("active-modal-backdrop");
  if (existing) existing.remove();
}

export function confirmAction({ title, message, confirmLabel = "Delete", onConfirm }) {
  const modal = openModal({
    title,
    bodyHtml: `<p class="text-secondary">${escapeHtml(message)}</p>`,
    footerHtml: `
      <button type="button" class="btn btn-secondary" id="confirm-cancel-btn">Cancel</button>
      <button type="button" class="btn btn-danger" id="confirm-ok-btn">${escapeHtml(confirmLabel)}</button>
    `,
  });
  modal.querySelector("#confirm-cancel-btn")?.addEventListener("click", closeModal);
  modal.querySelector("#confirm-ok-btn")?.addEventListener("click", async () => {
    const btn = modal.querySelector("#confirm-ok-btn");
    if (btn) btn.disabled = true;
    try {
      await onConfirm();
      closeModal();
    } catch (err) {
      showToast(err.message || "Action failed.", "error");
      if (btn) btn.disabled = false;
    }
  });
}
