import { initAppShell } from "../components/layout.js";
import {
  openModal,
  renderIcons,
  renderLoadingState,
  riskBadge,
  showToast,
} from "../components/ui.js";
import { renderChart } from "../charts/charts.js";
import { api } from "../services/api.js";
import { escapeHtml, formatDateTime, formatMinutes } from "../utils/format.js";

function computeFallbackAcademicYear() {
  const now = new Date();
  const start = now.getMonth() + 1 >= 6 ? now.getFullYear() : now.getFullYear() - 1;
  return `${start}-${String(start + 1).slice(-2)}`;
}

function openAttendanceModal(item, onSaved) {
  openModal({
    title: `Update Attendance — ${item.subject_name}`,
    bodyHtml: `
      <form id="att-form">
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="att-attended">Classes Attended</label>
            <input class="form-input" id="att-attended" type="number" min="0" max="500" value="${item.classes_attended}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="att-total">Total Classes Held</label>
            <input class="form-input" id="att-total" type="number" min="0" max="500" value="${item.classes_total}" required />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="att-target">Target Attendance (%)</label>
          <input class="form-input" id="att-target" type="number" min="1" max="100" step="0.5" value="${item.target_percent}" required />
        </div>
        <div class="flex justify-end gap-2 mt-4">
          <button type="submit" class="btn btn-primary btn-sm">Save Attendance</button>
        </div>
      </form>
    `,
    onMount: (body, close) => {
      body.querySelector("#att-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const attended = Number(body.querySelector("#att-attended").value);
        const total = Number(body.querySelector("#att-total").value);
        const target = Number(body.querySelector("#att-target").value) || 75;
        if (attended > total) {
          showToast("Classes attended cannot exceed total classes.", "error");
          return;
        }
        try {
          await api.put(`/academic/attendance/${item.subject_id}`, {
            classes_attended: attended,
            classes_total: total,
            target_percent: target,
          });
          showToast("Attendance updated.", "success");
          close();
          await onSaved();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    },
  });
}

async function openVtuSeedModal(onSaved) {
  let catalog;
  try {
    catalog = await api.get("/academic/vtu-ece-5-catalog");
  } catch (err) {
    showToast(err.message, "error");
    return;
  }

  openModal({
    title: "Add VTU 2022 Scheme — ECE 5th Sem Subjects",
    bodyHtml: `
      <div class="alert alert-warning mb-3" style="font-size:0.8rem;">
        ${escapeHtml(catalog.note || "Verified for VTU 2022 Scheme (CBCS).")}
      </div>
      <form id="vtu-seed-form">
        <div style="display:flex;flex-direction:column;gap:0.55rem;max-height:320px;overflow-y:auto;padding-right:0.25rem;">
          ${(catalog.subjects || [])
            .map(
              (s) => `
              <label style="display:flex;align-items:flex-start;gap:0.6rem;padding:0.55rem 0.65rem;border:1px solid var(--border-color);border-radius:8px;cursor:pointer;">
                <input type="checkbox" class="vtu-code-check" value="${escapeHtml(s.code)}" ${s.core ? "checked" : ""} style="margin-top:0.2rem;" />
                <div>
                  <div style="font-weight:600;font-size:0.86rem;">
                    ${escapeHtml(s.code)} — ${escapeHtml(s.name)}
                    <span class="badge ${s.core ? "badge-info" : "badge-neutral"}" style="margin-left:0.3rem;">${s.core ? "Core" : escapeHtml(s.category)}</span>
                  </div>
                  <div class="text-xs text-muted">${escapeHtml(s.description)} (${s.credits} credits${s.modules?.length ? ` • ${s.modules.length} modules` : ""})</div>
                </div>
              </label>
            `
            )
            .join("")}
        </div>
        <div class="flex justify-end gap-2 mt-4">
          <button type="submit" class="btn btn-primary btn-sm" id="vtu-seed-submit">Import Selected Subjects</button>
        </div>
      </form>
    `,
    onMount: (body, close) => {
      body.querySelector("#vtu-seed-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const codes = Array.from(body.querySelectorAll(".vtu-code-check:checked")).map((el) => el.value);
        if (!codes.length) {
          showToast("Select at least one subject.", "error");
          return;
        }
        const btn = body.querySelector("#vtu-seed-submit");
        btn.disabled = true;
        btn.textContent = "Importing...";
        try {
          const res = await api.post("/academic/vtu-ece-5-seed", { codes });
          showToast(
            `Added ${res.created_subjects.length} subject(s) & ${res.created_topics} module topic(s).${res.skipped_subjects.length ? ` (${res.skipped_subjects.length} already existed)` : ""}`,
            "success"
          );
          close();
          await onSaved();
        } catch (err) {
          showToast(err.message, "error");
          btn.disabled = false;
          btn.textContent = "Import Selected Subjects";
        }
      });
    },
  });
}

async function loadDashboard() {
  const container = document.getElementById("dashboard-content");
  container.innerHTML = renderLoadingState("Loading SmartLearn AI – ECE Learning Hub...");

  try {
    const data = await api.get("/dashboard");
    const profile = data.student_profile || {};
    const dept = profile.major || "Electronics and Communication Engineering (ECE)";
    const sem = profile.semester || "5th Semester";
    const university = profile.institution || "Visvesvaraya Technological University (VTU)";
    const academicYear = profile.academic_year || computeFallbackAcademicYear();
    const studentName = profile.full_name || "Student";

    const att = data.attendance_summary || {
      overall_percentage: null,
      total_attended: 0,
      total_classes: 0,
      low_attendance_count: 0,
      subjects: [],
    };
    const counts = data.resource_counts || {};
    const notesCount = counts.notes ?? data.materials_count ?? 0;
    const pyqCount = counts.pyq ?? 0;
    const impCount = counts.important_questions ?? 0;
    const assignCount = counts.assignment ?? 0;

    const welcomeBannerHtml = `
      <section class="card hero-banner-ece mb-4">
        <div class="flex items-center justify-between flex-wrap gap-3">
          <div>
            <div class="text-xs" style="opacity:0.9;letter-spacing:0.04em;text-transform:uppercase;font-weight:600;">
              SmartLearn AI – ECE Learning Hub • ${escapeHtml(university)}
            </div>
            <h2 style="color:#fff;font-size:1.38rem;margin-top:0.35rem;">Welcome back, ${escapeHtml(studentName)}</h2>
            <p class="text-sm mt-1" style="color:rgba(255,255,255,0.88);">
              ${escapeHtml(dept)} • ${escapeHtml(sem)} • Academic Year ${escapeHtml(academicYear)}
            </p>
            <div class="flex gap-2 flex-wrap mt-2">
              <span class="badge" style="background:rgba(255,255,255,0.16);color:#fff;border:1px solid rgba(255,255,255,0.28);">VTU 2022 Scheme (CBCS)</span>
              <span class="badge" style="background:rgba(255,255,255,0.12);color:rgba(255,255,255,0.92);">Confirm if batch is 2021 / 2018 scheme</span>
            </div>
          </div>
          <div class="flex gap-2 flex-wrap">
            <a href="./syllabus-planner.html" class="btn btn-secondary btn-sm" style="background:rgba(255,255,255,0.16);color:#fff;border-color:rgba(255,255,255,0.3);font-weight:600;">
              <i data-lucide="calendar-check-2" style="width:14px;height:14px"></i> AI Syllabus Planner
            </a>
            <button type="button" class="btn btn-secondary btn-sm" id="load-vtu-btn" style="background:#ffffff;color:#1e3a8a;border:none;font-weight:600;">
              <i data-lucide="download-cloud" style="width:14px;height:14px"></i> Load VTU ECE 5th Sem
            </button>
            <a href="./settings.html" class="btn btn-secondary btn-sm" style="background:rgba(255,255,255,0.12);color:#fff;border-color:rgba(255,255,255,0.25);">Edit Profile</a>
          </div>
        </div>
      </section>
    `;

    const aiAssistantPanelHtml = `
      <section class="card mb-4">
        <div class="card-header">
          <h2>AI Study Assistant — VTU ECE Exam &amp; Backlog Modes</h2>
          <a href="./tutor.html" class="btn btn-primary btn-sm">Open AI Tutor</a>
        </div>
        <div class="flex gap-2 flex-wrap">
          <a href="./tutor.html?preset=explain" class="btn btn-secondary btn-sm">Explain in Simple English</a>
          <a href="./tutor.html?preset=exam" class="btn btn-secondary btn-sm">Exam-Oriented Answer (10M)</a>
          <a href="./tutor.html?preset=numerical" class="btn btn-secondary btn-sm">Solve Numerical Step-by-Step</a>
          <a href="./tutor.html?preset=important" class="btn btn-secondary btn-sm">Generate Important Questions</a>
          <a href="./tutor.html?preset=backlog" class="btn btn-secondary btn-sm">Backlog Quick Preparation</a>
          <a href="./tutor.html?preset=notes" class="btn btn-secondary btn-sm">Short Revision Notes</a>
        </div>
      </section>
    `;

    const resourcesHubHtml = `
      <section class="card mb-4">
        <div class="card-header">
          <h2>Study Materials, PYQs &amp; Important Questions</h2>
          <a href="./materials.html#resources-section" class="btn btn-primary btn-sm">Add / Open Resources</a>
        </div>
        <div class="grid-kpi">
          <a href="./materials.html" class="kpi-card" style="text-decoration:none;color:inherit;">
            <div class="kpi-label">Notes &amp; PDFs <i data-lucide="file-text" style="width:15px;height:15px;color:var(--blue-600)"></i></div>
            <div class="kpi-value">${notesCount}</div>
            <div class="kpi-sub">Uploaded PDFs &amp; notes</div>
          </a>
          <a href="./materials.html?category=pyq#resources-section" class="kpi-card" style="text-decoration:none;color:inherit;">
            <div class="kpi-label">Question Papers (PYQ) <i data-lucide="archive" style="width:15px;height:15px;color:var(--navy-700)"></i></div>
            <div class="kpi-value">${pyqCount}</div>
            <div class="kpi-sub">Previous year papers</div>
          </a>
          <a href="./materials.html?category=important_questions#resources-section" class="kpi-card" style="text-decoration:none;color:inherit;">
            <div class="kpi-label">Important Questions <i data-lucide="star" style="width:15px;height:15px;color:#d97706"></i></div>
            <div class="kpi-value">${impCount}</div>
            <div class="kpi-sub">Exam-priority bank</div>
          </a>
          <a href="./materials.html?category=assignment#resources-section" class="kpi-card" style="text-decoration:none;color:inherit;">
            <div class="kpi-label">Assignments <i data-lucide="check-square" style="width:15px;height:15px;color:var(--violet-600)"></i></div>
            <div class="kpi-value">${assignCount}</div>
            <div class="kpi-sub">Coursework &amp; labs</div>
          </a>
        </div>
      </section>
    `;

    const examReminderHtml = `
      <section class="card mb-4">
        <div class="card-header">
          <h2>Exam Reminders, Backlog Prep &amp; Lab Learning</h2>
          <a href="./revision.html" class="text-xs">Open Revision Planner</a>
        </div>
        <div class="grid-3" style="gap:0.85rem;">
          <div style="padding:0.85rem;border:1px solid var(--border-color);border-radius:10px;background:var(--blue-50);">
            <div style="font-weight:600;font-size:0.88rem;color:var(--navy-900);">Revision &amp; High-Risk Topics</div>
            <div class="text-xs text-secondary mt-1"><strong>${data.upcoming_revision_count}</strong> due this week • <strong>${data.high_risk_count}</strong> high-risk topic(s)</div>
            <a href="./revision.html" class="btn btn-secondary btn-sm mt-2">Review Plan</a>
          </div>
          <div style="padding:0.85rem;border:1px solid var(--border-color);border-radius:10px;background:var(--amber-50);">
            <div style="font-weight:600;font-size:0.88rem;color:var(--amber-700);">Backlog Preparation Hub</div>
            <div class="text-xs text-secondary mt-1">High-weightage topics, repeated PYQs &amp; guided AI strategy</div>
            <a href="./tutor.html?preset=backlog" class="btn btn-secondary btn-sm mt-2">Start Backlog Plan</a>
          </div>
          <div style="padding:0.85rem;border:1px solid var(--border-color);border-radius:10px;background:var(--bg-subtle);">
            <div style="font-weight:600;font-size:0.88rem;color:var(--navy-900);">Practical &amp; Lab Resources</div>
            <div class="text-xs text-secondary mt-1">BECL504 Digital Communication Lab experiments &amp; viva prep</div>
            <a href="./tutor.html?subject=Digital%20Communication%20Lab&code=BECL504&preset=explain" class="btn btn-secondary btn-sm mt-2">Lab Viva Tutor</a>
          </div>
        </div>
      </section>
    `;

    if (data.total_subjects === 0 && data.total_topics === 0) {
      container.innerHTML = `
        ${welcomeBannerHtml}
        ${aiAssistantPanelHtml}
        ${resourcesHubHtml}
        ${examReminderHtml}
        <section class="card" style="text-align:center;padding:2.5rem 1.5rem;">
          <div style="display:inline-flex;align-items:center;justify-content:center;width:48px;height:48px;border-radius:12px;background:#eff6ff;color:#1d4ed8;margin-bottom:0.75rem;">
            <i data-lucide="cpu" style="width:24px;height:24px"></i>
          </div>
          <h2>Load Your Official VTU ECE 5th Semester Subjects</h2>
          <p class="text-muted text-sm mt-2 mb-4" style="max-width:590px;margin-left:auto;margin-right:auto;">
            Click below to import verified <strong>VTU 2022 Scheme (CBCS)</strong> core ECE subjects —
            <strong>BEC502</strong> (DSP), <strong>BEC503</strong> (Digital Communication),
            <strong>BECL504</strong> (DC Lab), and <strong>BEC501</strong> (TIME) — plus optional Professional Elective-I courses
            (<strong>BEC515A–D</strong>), <strong>BRMK557</strong>, and <strong>BESK508</strong>.
          </p>
          <div class="flex justify-center gap-2 flex-wrap">
            <button type="button" class="btn btn-primary" id="empty-seed-vtu-btn">Import VTU ECE 5th Sem Core Subjects</button>
            <a href="./learning.html" class="btn btn-secondary">Add Custom Subject</a>
          </div>
        </section>
      `;
      renderIcons();
      document.getElementById("load-vtu-btn")?.addEventListener("click", () => openVtuSeedModal(loadDashboard));
      document.getElementById("empty-seed-vtu-btn")?.addEventListener("click", () => openVtuSeedModal(loadDashboard));
      return;
    }

    const subjectsHubHtml = `
      <section class="card mb-4">
        <div class="card-header">
          <div>
            <h2>VTU ECE 5th Semester Subjects (${data.total_subjects})</h2>
            <span class="text-xs text-muted">Core theory, labs, PYQs, MCQs, and subject-wise AI assistant</span>
          </div>
          <div class="flex gap-2">
            <button type="button" class="btn btn-secondary btn-sm" id="add-more-vtu-btn">+ VTU Catalog</button>
            <a href="./learning.html" class="btn btn-secondary btn-sm">Manage Subjects</a>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(255px,1fr));gap:0.85rem;">
          ${data.subject_performance
            .map((s) => {
              const pct = s.topics_total > 0 ? Math.round((s.topics_completed / s.topics_total) * 100) : 0;
              const tutorUrl = `./tutor.html?subject=${encodeURIComponent(s.subject_name)}&code=${encodeURIComponent(s.subject_code || "")}`;
              return `
                <div class="card subject-card-ece" style="border-top:3px solid ${escapeHtml(s.color || "#1d4ed8")};">
                  <div class="flex items-center justify-between gap-2">
                    <div style="font-weight:600;font-size:0.94rem;">${escapeHtml(s.subject_name)}</div>
                    ${s.subject_code ? `<span class="badge badge-info">${escapeHtml(s.subject_code)}</span>` : ""}
                  </div>
                  <div class="text-xs text-muted mt-1">${s.topics_completed}/${s.topics_total} units completed • ${formatMinutes(s.study_minutes)}</div>
                  <div class="progress-track mt-2"><div class="progress-fill" style="width:${pct}%"></div></div>
                  <div class="flex gap-2 flex-wrap mt-3">
                    <a href="./learning.html" class="btn btn-secondary btn-sm" style="padding:0.25rem 0.55rem;font-size:0.74rem;">Units</a>
                    <a href="./materials.html?subject_id=${encodeURIComponent(s.subject_id)}#resources-section" class="btn btn-secondary btn-sm" style="padding:0.25rem 0.55rem;font-size:0.74rem;">Notes / PYQ</a>
                    <a href="./quizzes.html" class="btn btn-secondary btn-sm" style="padding:0.25rem 0.55rem;font-size:0.74rem;">MCQs</a>
                    <a href="${tutorUrl}" class="btn btn-primary btn-sm" style="padding:0.25rem 0.55rem;font-size:0.74rem;">AI Tutor</a>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>
    `;

    const attendanceSectionHtml = `
      <section class="card mb-4">
        <div class="card-header">
          <h2>Attendance Summary</h2>
          <span class="text-xs text-muted">${att.overall_percentage !== null ? `Overall: ${att.overall_percentage}% (${att.total_attended}/${att.total_classes})` : "No attendance logged yet"}</span>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>Subject</th>
                <th>Classes</th>
                <th>Attendance %</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${att.subjects
                .map((item) => {
                  const badgeClass =
                    item.status === "safe"
                      ? "badge-success"
                      : item.status === "warning"
                      ? "badge-danger"
                      : "badge-neutral";
                  const badgeText =
                    item.status === "safe"
                      ? "On Track"
                      : item.status === "warning"
                      ? `Below ${item.target_percent}%`
                      : "Not Set";
                  return `
                    <tr>
                      <td style="font-weight:500;">${escapeHtml(item.subject_name)}${item.subject_code ? ` <span class="text-xs text-muted">(${escapeHtml(item.subject_code)})</span>` : ""}</td>
                      <td>${item.classes_attended} / ${item.classes_total}</td>
                      <td>
                        <div class="flex items-center gap-2">
                          <span style="min-width:44px;">${item.classes_total > 0 ? `${item.percentage}%` : "—"}</span>
                          <div class="progress-track" style="width:90px;"><div class="progress-fill" style="width:${Math.min(100, item.percentage)}%;background:${item.status === "warning" ? "var(--red-600)" : "var(--blue-600)"};"></div></div>
                        </div>
                      </td>
                      <td><span class="badge ${badgeClass}">${badgeText}</span></td>
                      <td><button type="button" class="btn btn-secondary btn-sm edit-att-btn" data-subject-id="${escapeHtml(item.subject_id)}">Update</button></td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;

    container.innerHTML = `
      ${welcomeBannerHtml}

      <section class="grid-kpi mb-4">
        <div class="kpi-card">
          <div class="kpi-label">Study Progress <i data-lucide="check-circle-2" style="width:15px;height:15px;color:var(--blue-600)"></i></div>
          <div class="kpi-value">${data.overall_progress_percent}%</div>
          <div class="progress-track mt-1"><div class="progress-fill" style="width:${data.overall_progress_percent}%"></div></div>
          <div class="kpi-sub">${data.completed_topics} of ${data.total_topics} units completed</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Avg MCQ Accuracy <i data-lucide="award" style="width:15px;height:15px;color:var(--violet-600)"></i></div>
          <div class="kpi-value">${data.average_quiz_score !== null ? `${data.average_quiz_score}%` : "—"}</div>
          <div class="kpi-sub">${data.average_quiz_score !== null ? "Across quiz attempts" : "Take a quiz to track"}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Attendance <i data-lucide="calendar-check" style="width:15px;height:15px;color:${att.low_attendance_count > 0 ? "var(--red-600)" : "#16a34a"}"></i></div>
          <div class="kpi-value">${att.overall_percentage !== null ? `${att.overall_percentage}%` : "—"}</div>
          <div class="kpi-sub">${att.total_classes > 0 ? `${att.total_attended}/${att.total_classes} classes` : "Click Update below"}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">High-Risk Topics <i data-lucide="alert-triangle" style="width:15px;height:15px;color:var(--red-600)"></i></div>
          <div class="kpi-value">${data.high_risk_count}</div>
          <div class="kpi-sub">${data.average_retention_score !== null ? `Avg retention: ${data.average_retention_score}%` : "No retention data yet"}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">7-Day Study Time <i data-lucide="clock" style="width:15px;height:15px;color:var(--navy-700)"></i></div>
          <div class="kpi-value">${formatMinutes(data.total_study_minutes_7d)}</div>
          <div class="kpi-sub">${data.upcoming_revision_count} revision task(s) due</div>
        </div>
      </section>

      ${subjectsHubHtml}
      ${aiAssistantPanelHtml}
      ${examReminderHtml}
      ${resourcesHubHtml}
      ${attendanceSectionHtml}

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
            <h2>Recent Study Activity</h2>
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

    document.getElementById("load-vtu-btn")?.addEventListener("click", () => openVtuSeedModal(loadDashboard));
    document.getElementById("add-more-vtu-btn")?.addEventListener("click", () => openVtuSeedModal(loadDashboard));

    container.querySelectorAll(".edit-att-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-subject-id");
        const item = att.subjects.find((x) => x.subject_id === sid);
        if (item) openAttendanceModal(item, loadDashboard);
      });
    });

    renderChart("dash-weekly-chart", {
      type: "bar",
      data: {
        labels: data.weekly_activity.map((d) => d.label),
        datasets: [
          {
            label: "Study Minutes",
            data: data.weekly_activity.map((d) => d.study_minutes),
            backgroundColor: "#1d4ed8",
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
  const shell = await initAppShell({ activePage: "dashboard", pageTitle: "SmartLearn AI – ECE Learning Hub" });
  if (!shell) return;
  await loadDashboard();
})();
