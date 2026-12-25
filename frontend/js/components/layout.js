import { logoutUser, requireAuthenticatedUser } from "../services/auth.js";
import { api } from "../services/api.js";
import { escapeHtml } from "../utils/format.js";
import { renderIcons } from "./ui.js";

const NAV_SECTIONS = [
  {
    label: "Learning",
    items: [
      { id: "dashboard", label: "Dashboard", href: "./dashboard.html", icon: "layout-dashboard" },
      { id: "learning", label: "My Learning", href: "./learning.html", icon: "book-open" },
      { id: "memory-map", label: "Knowledge Memory Map", href: "./memory-map.html", icon: "brain-circuit" },
      { id: "revision", label: "Revision Planner", href: "./revision.html", icon: "calendar-clock" },
      { id: "syllabus-planner", label: "AI Syllabus Planner", href: "./syllabus-planner.html", icon: "calendar-check-2" },
      { id: "quizzes", label: "AI Quiz Generator", href: "./quizzes.html", icon: "clipboard-check" },
    ],
  },
  {
    label: "AI Tools",
    items: [
      { id: "tutor", label: "AI Learning Assistant", href: "./tutor.html", icon: "bot" },
      { id: "materials", label: "Study Materials", href: "./materials.html", icon: "file-text" },
      { id: "analytics", label: "Performance Analytics", href: "./analytics.html", icon: "bar-chart-3" },
    ],
  },
  {
    label: "Account",
    items: [
      { id: "settings", label: "Profile and Settings", href: "./settings.html", icon: "settings" },
    ],
  },
];

export async function initAppShell({ activePage, pageTitle }) {
  const firebaseUser = await requireAuthenticatedUser("./login.html");
  if (!firebaseUser) return null;

  const displayName = firebaseUser.displayName || firebaseUser.email?.split("@")[0] || "Student";
  const initials = displayName
    .split(" ")
    .map((p) => p[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);

  const navHtml = NAV_SECTIONS.map(
    (section) => `
      <div class="nav-section">
        <div class="nav-section-label">${escapeHtml(section.label)}</div>
        ${section.items
          .map(
            (item) => `
            <a class="nav-link ${item.id === activePage ? "active" : ""}" href="${item.href}">
              <i data-lucide="${item.icon}"></i>
              <span class="nav-label">${escapeHtml(item.label)}</span>
            </a>
          `
          )
          .join("")}
      </div>
    `
  ).join("");

  const shell = document.getElementById("app-shell");
  const mainSlot = document.getElementById("page-root");

  const collapsed = localStorage.getItem("smartlearn_sidebar_collapsed") === "true";

  shell.className = `app-shell ${collapsed ? "sidebar-collapsed" : ""}`;
  shell.innerHTML = `
    <div class="sidebar-backdrop" id="sidebar-backdrop"></div>
    <aside class="sidebar">
      <div class="sidebar-brand">
        <a href="./dashboard.html" class="brand-mark" style="text-decoration:none">
          <span class="brand-icon"><i data-lucide="graduation-cap" style="width:18px;height:18px"></i></span>
          <span class="brand-text">ECE Learning Hub</span>
        </a>
        <button type="button" class="sidebar-toggle-btn" id="sidebar-collapse-btn" title="Toggle sidebar">
          <i data-lucide="panel-left-close" style="width:18px;height:18px"></i>
        </button>
      </div>
      <nav class="sidebar-nav">${navHtml}</nav>
    </aside>
    <div class="main-wrapper" id="shell-main-wrapper">
      <header class="topbar">
        <div class="topbar-left">
          <button type="button" class="mobile-menu-btn" id="mobile-menu-btn" aria-label="Open menu">
            <i data-lucide="menu" style="width:18px;height:18px"></i>
          </button>
          <span class="topbar-title">${escapeHtml(pageTitle)}</span>
        </div>
        <div class="user-menu">
          <button type="button" class="user-menu-trigger" id="user-menu-trigger">
            <span class="user-avatar" id="topbar-avatar">${escapeHtml(initials)}</span>
            <span class="text-sm" id="topbar-user-name" style="font-weight:500">${escapeHtml(displayName)}</span>
            <i data-lucide="chevron-down" style="width:15px;height:15px;color:var(--text-muted)"></i>
          </button>
          <div class="user-dropdown hidden" id="user-dropdown">
            <div class="user-dropdown-header">
              <div style="font-weight:600;font-size:0.86rem" id="dropdown-user-name">${escapeHtml(displayName)}</div>
              <div class="text-xs text-muted">${escapeHtml(firebaseUser.email || "")}</div>
            </div>
            <a href="./settings.html" class="user-dropdown-item">
              <i data-lucide="user" style="width:15px;height:15px"></i>
              Profile &amp; Settings
            </a>
            <button type="button" class="user-dropdown-item" id="topbar-logout-btn" style="color:var(--red-700)">
              <i data-lucide="log-out" style="width:15px;height:15px"></i>
              Sign Out
            </button>
          </div>
        </div>
      </header>
    </div>
  `;

  // Preserve the original #page-root element so any attached listeners stay intact
  const mainWrapper = document.getElementById("shell-main-wrapper");
  if (mainSlot && mainWrapper) {
    mainSlot.className = "page-content";
    mainWrapper.appendChild(mainSlot);
  } else if (mainWrapper) {
    const fallbackMain = document.createElement("main");
    fallbackMain.className = "page-content";
    fallbackMain.id = "page-root";
    mainWrapper.appendChild(fallbackMain);
  }

  // Wire sidebar collapse, mobile menu, and profile menu
  document.getElementById("sidebar-collapse-btn")?.addEventListener("click", () => {
    const isNowCollapsed = shell.classList.toggle("sidebar-collapsed");
    localStorage.setItem("smartlearn_sidebar_collapsed", String(isNowCollapsed));
  });

  document.getElementById("mobile-menu-btn")?.addEventListener("click", () => {
    shell.classList.toggle("mobile-open");
  });

  document.getElementById("sidebar-backdrop")?.addEventListener("click", () => {
    shell.classList.remove("mobile-open");
  });

  const trigger = document.getElementById("user-menu-trigger");
  const dropdown = document.getElementById("user-dropdown");
  trigger?.addEventListener("click", (e) => {
    e.stopPropagation();
    dropdown?.classList.toggle("hidden");
  });
  document.addEventListener("click", () => dropdown?.classList.add("hidden"));

  document.getElementById("topbar-logout-btn")?.addEventListener("click", () => {
    logoutUser("./login.html");
  });

  renderIcons();

  // Best-effort profile sync with backend so Firestore user doc always exists
  try {
    let pendingProfile = null;
    try {
      const rawPending = sessionStorage.getItem("smartlearn_pending_profile");
      if (rawPending) pendingProfile = JSON.parse(rawPending);
    } catch {
      pendingProfile = null;
    }

    const profile = pendingProfile
      ? await api.post("/auth/sync", pendingProfile)
      : await api.get("/auth/me");
    if (pendingProfile) {
      try {
        sessionStorage.removeItem("smartlearn_pending_profile");
      } catch {
        // Ignore storage restrictions
      }
    }
    if (profile?.full_name) {
      const nameEl = document.getElementById("topbar-user-name");
      const ddNameEl = document.getElementById("dropdown-user-name");
      const avatarEl = document.getElementById("topbar-avatar");
      if (nameEl) nameEl.textContent = profile.full_name;
      if (ddNameEl) ddNameEl.textContent = profile.full_name;
      if (avatarEl) {
        avatarEl.textContent = profile.full_name
          .split(" ")
          .filter(Boolean)
          .map((p) => p[0])
          .join("")
          .toUpperCase()
          .slice(0, 2) || "S";
      }
    }
    return { firebaseUser, profile };
  } catch {
    return { firebaseUser, profile: null };
  }
}
