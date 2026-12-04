/**
 * Academics module: Marks Entry & UNEB Report Cards.
 *
 * Rendered inside #page-body for the academic sections:
 *   - 'marks'      -> Marks Entry view (teacher/headteacher/director)
 *   - 'academics'  -> Academics hub with Marks Entry / Report Cards tabs
 *   - 'reports'    -> Report Cards view (teacher role only)
 *
 * Notes on backend constraints:
 *   - /classes, /terms, /academic-years require headteacher+; teachers get
 *     class/term options derived from /students, /assessments and
 *     /report-cards instead.
 *   - List endpoints do not populate nested display names, so students,
 *     classes, subjects and terms are joined client-side by ID.
 */

import { api, apiBlob, ApiError } from './api.js';
import { getRole } from './auth.js';
import { enqueueSyncMutation, isOfflineFailure } from './director_sms.js';

const ACADEMIC_ROLES = ['super_admin', 'director', 'headteacher', 'teacher'];

export function isAcademicsSection(sectionId, role) {
  if (!ACADEMIC_ROLES.includes(role)) return false;
  if (sectionId === 'marks' || sectionId === 'academics') return true;
  // 'reports' is only the UNEB report-card view for teachers; other roles
  // keep the generic placeholder for their analytics sections.
  return sectionId === 'reports' && role === 'teacher';
}

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */

function escapeHtml(str) {
  return String(str ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.setAttribute('role', 'status');
  const text = document.createElement('span');
  text.textContent = message;
  const close = document.createElement('button');
  close.type = 'button';
  close.setAttribute('aria-label', 'Dismiss');
  close.textContent = '×';
  close.addEventListener('click', () => toast.remove());
  toast.append(text, close);
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 5000);
}

function errorMessage(err, fallback = 'Something went wrong.') {
  if (err instanceof ApiError) return err.message;
  return err?.message || fallback;
}

function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('en-GB');
}

function statusBadge(status) {
  const s = String(status || 'unknown').toLowerCase();
  const cls = ['draft', 'generated', 'published', 'archived'].includes(s) ? s : 'unknown';
  return `<span class="badge-status ${cls}">${escapeHtml(status)}</span>`;
}

function openModal(title, bodyHtml) {
  closeModal();
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
      <div class="modal-header">
        <h3>${escapeHtml(title)}</h3>
        <button type="button" class="modal-close" aria-label="Close">&times;</button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
    </div>`;
  const close = () => closeModal();
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) close();
  });
  overlay.querySelector('.modal-close').addEventListener('click', close);
  document.addEventListener('keydown', function onKey(e) {
    if (e.key === 'Escape') {
      close();
      document.removeEventListener('keydown', onKey);
    }
  });
  document.body.appendChild(overlay);
  return overlay;
}

function closeModal() {
  document.querySelectorAll('.modal-overlay').forEach((el) => el.remove());
}

async function downloadPdf(path, fallbackName) {
  const blob = await apiBlob(path);
  const url = URL.createObjectURL(blob);
  const win = window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  if (!win) {
    const a = document.createElement('a');
    a.href = url;
    a.download = fallbackName || 'report-card.pdf';
    a.click();
  }
}

/* ------------------------------------------------------------------ */
/* Shared academic metadata                                            */
/* ------------------------------------------------------------------ */

const metaCache = {
  classes: null,     // Map class_id -> { id, name, stream }
  subjects: null,    // Map subject_id -> { id, name, code }
  assessments: null, // array of assessment rows
  students: null,    // Map student_id -> student row
  terms: null,       // array of { id, name, academic_year_id }
  academicYears: null, // Map academic_year_id -> name
  loaded: false,
};

function cleanClassName(name, stream) {
  // Seeded classes store the stream inside the name too ("S.1 North" +
  // stream "North"), and /students.class_name concatenates both. Drop a
  // duplicated trailing stream word.
  let base = `${name ?? ''}`.trim();
  if (stream && base.endsWith(` ${stream}`)) return base;
  const parts = base.split(/\s+/).filter(Boolean);
  if (parts.length > 1 && parts[parts.length - 1] === parts[parts.length - 2]) {
    base = parts.slice(0, -1).join(' ');
  }
  return base || stream || 'Class';
}

async function loadMeta() {
  if (metaCache.loaded) return;

  const [classesRes, subjectsRes, assessmentsRes, studentsRes, termsRes, yearsRes] =
    await Promise.allSettled([
      api.get('/classes?limit=100'),
      api.get('/subjects?limit=1000'),
      api.get('/assessments?limit=1000'),
      api.get('/students?limit=100'),
      api.get('/terms?limit=100'),
      api.get('/academic-years?limit=100'),
    ]);

  // Classes: prefer /classes (headteacher+). Fall back to class ids/names
  // seen on students and assessments for teachers.
  const classes = new Map();
  if (classesRes.status === 'fulfilled') {
    for (const c of classesRes.value || []) {
      classes.set(c.id, { id: c.id, name: cleanClassName(c.name, c.stream), stream: c.stream });
    }
  }

  const studentsRows =
    studentsRes.status === 'fulfilled'
      ? studentsRes.value?.students || studentsRes.value || []
      : [];
  const students = new Map();
  for (const s of studentsRows) {
    students.set(s.id, s);
    if (s.class_id && !classes.has(s.class_id)) {
      classes.set(s.class_id, {
        id: s.class_id,
        name: cleanClassName(s.class_name, null),
        stream: null,
      });
    }
  }

  const assessments =
    assessmentsRes.status === 'fulfilled' ? assessmentsRes.value?.assessments || [] : [];
  for (const a of assessments) {
    if (a.class_id && !classes.has(a.class_id)) {
      classes.set(a.class_id, { id: a.class_id, name: `Class ${String(a.class_id).slice(0, 8)}`, stream: null });
    }
  }

  const subjects = new Map();
  if (subjectsRes.status === 'fulfilled') {
    for (const s of subjectsRes.value?.subjects || subjectsRes.value || []) {
      subjects.set(s.id, s);
    }
  }
  // Subjects referenced by assessments but missing from /subjects.
  for (const a of assessments) {
    if (a.subject_id && !subjects.has(a.subject_id)) {
      subjects.set(a.subject_id, { id: a.subject_id, name: 'Subject', code: '' });
    }
  }

  // Terms: prefer /terms (headteacher+). Otherwise derive ids from
  // report cards / assessments; names are unavailable to teachers, so they
  // are labelled by short id.
  const terms = [];
  const termSeen = new Set();
  if (termsRes.status === 'fulfilled') {
    const years = new Map();
    if (yearsRes.status === 'fulfilled') {
      for (const y of yearsRes.value || []) years.set(y.id, y.name);
    }
    for (const t of termsRes.value || []) {
      const yearName = years.get(t.academic_year_id);
      terms.push({
        id: t.id,
        name: yearName ? `${t.name} (${yearName})` : t.name,
        academic_year_id: t.academic_year_id,
      });
      termSeen.add(t.id);
    }
    metaCache.academicYears = years;
  } else {
    metaCache.academicYears = new Map();
  }

  // Derive term options from report cards so teacher sessions still get a
  // usable term filter (paired with the academic year on the same row).
  try {
    const rcData = await api.get('/report-cards?limit=1000');
    const pair = new Map(); // term_id -> academic_year_id
    for (const rc of rcData.report_cards || []) {
      if (rc.term_id && !termSeen.has(rc.term_id)) {
        pair.set(rc.term_id, rc.academic_year_id);
        termSeen.add(rc.term_id);
      }
    }
    for (const a of assessments) {
      if (a.term_id && !termSeen.has(a.term_id)) {
        pair.set(a.term_id, a.academic_year_id);
        termSeen.add(a.term_id);
      }
    }
    for (const [termId, ayId] of pair) {
      terms.push({
        id: termId,
        name: `Term ${String(termId).slice(0, 8)}`,
        academic_year_id: ayId,
      });
    }
  } catch {
    /* report cards unavailable — terms list stays as-is */
  }

  metaCache.classes = classes;
  metaCache.subjects = subjects;
  metaCache.assessments = assessments;
  metaCache.students = students;
  metaCache.terms = terms;
  metaCache.loaded = true;
}

function sortedClasses() {
  return [...(metaCache.classes?.values() || [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );
}

function classAssessments(classId) {
  return (metaCache.assessments || []).filter((a) => a.class_id === classId);
}

function studentName(s) {
  if (!s) return '—';
  return [s.first_name, s.other_names, s.last_name].filter(Boolean).join(' ');
}

/* ------------------------------------------------------------------ */
/* Marks Entry view                                                    */
/* ------------------------------------------------------------------ */

const marksState = {
  classId: '',
  subjectId: '',
  assessmentId: '',
  students: [],
  marksByStudent: new Map(),
  maxMarks: 100,
  loading: false,
  saving: false,
  loadError: '',
};

function marksShellHtml() {
  return `
    <div class="academics">
      <div class="academics-toolbar">
        <div class="academics-filters">
          <div class="filter-field">
            <label for="mk-class">Class</label>
            <select id="mk-class" class="academics-select" ${marksState.loading ? 'disabled' : ''}></select>
          </div>
          <div class="filter-field">
            <label for="mk-subject">Subject</label>
            <select id="mk-subject" class="academics-select" disabled></select>
          </div>
          <div class="filter-field">
            <label for="mk-assessment">Assessment</label>
            <select id="mk-assessment" class="academics-select" disabled></select>
          </div>
        </div>
        <button type="button" id="mk-save" class="btn btn-primary" disabled>Save Marks</button>
      </div>

      <div id="mk-meta" class="assessment-meta muted"></div>
      ${marksState.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(marksState.loadError)}</div>` : ''}
      <div id="mk-table-wrap" class="academics-table-wrap"></div>
    </div>`;
}

function renderMarksView(container) {
  container.innerHTML = marksShellHtml();

  const classSel = container.querySelector('#mk-class');
  const subjectSel = container.querySelector('#mk-subject');
  const assessmentSel = container.querySelector('#mk-assessment');
  const saveBtn = container.querySelector('#mk-save');
  const metaEl = container.querySelector('#mk-meta');
  const tableWrap = container.querySelector('#mk-table-wrap');

  const classes = sortedClasses();
  classSel.innerHTML =
    '<option value="">Select a class…</option>' +
    classes.map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join('');

  function populateSubjects() {
    const seen = new Map();
    for (const a of classAssessments(marksState.classId)) {
      if (a.subject_id && !seen.has(a.subject_id)) seen.set(a.subject_id, a.subject_id);
    }
    const ids = [...seen.values()];
    subjectSel.innerHTML = ids.length
      ? '<option value="">Select a subject…</option>' +
        ids
          .map((id) => {
            const s = metaCache.subjects.get(id);
            return `<option value="${escapeHtml(id)}">${escapeHtml(s?.name || 'Subject')}</option>`;
          })
          .join('')
      : '<option value="">No subjects for this class</option>';
    // Sort by label after building options.
    [...subjectSel.options].sort((a, b) => a.text.localeCompare(b.text)).forEach((o) => subjectSel.appendChild(o));
    subjectSel.disabled = !ids.length;
    marksState.subjectId = '';
    populateAssessments();
  }

  function populateAssessments() {
    const list = classAssessments(marksState.classId).filter(
      (a) => !marksState.subjectId || a.subject_id === marksState.subjectId,
    );
    assessmentSel.innerHTML = list.length
      ? '<option value="">Select an assessment…</option>' +
        list
          .map(
            (a) =>
              `<option value="${escapeHtml(a.id)}">${escapeHtml(a.name)} (max ${escapeHtml(a.max_marks)})</option>`,
          )
          .join('')
      : '<option value="">No assessments found</option>';
    assessmentSel.disabled = !list.length;
    marksState.assessmentId = '';
    saveBtn.disabled = true;
    metaEl.textContent = '';
    tableWrap.innerHTML = '';
  }

  async function loadSheet() {
    const assessment = (metaCache.assessments || []).find(
      (a) => a.id === marksState.assessmentId,
    );
    if (!assessment) return;
    marksState.maxMarks = Number(assessment.max_marks) || 100;

    marksState.loading = true;
    marksState.loadError = '';
    tableWrap.innerHTML = '<p class="muted">Loading class list…</p>';
    saveBtn.disabled = true;

    try {
      const [studentsData, marksData] = await Promise.all([
        api.get(`/students?class_id=${marksState.classId}&limit=100`),
        api.get(`/marks/assessment/${marksState.assessmentId}`).catch(() => []),
      ]);
      const rows = studentsData.students || studentsData || [];
      marksState.students = rows.filter((s) => s.status !== 'inactive' && s.status !== 'transferred');
      marksState.marksByStudent = new Map(
        (Array.isArray(marksData) ? marksData : []).map((m) => [
          m.student_id,
          m.marks_obtained,
        ]),
      );
      renderMarksTable();
      saveBtn.disabled = false;
    } catch (err) {
      marksState.loadError = errorMessage(err, 'Failed to load the marksheet.');
      tableWrap.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(marksState.loadError)}</div>`;
    } finally {
      marksState.loading = false;
    }
    renderMetaLine(assessment);
  }

  function renderMetaLine(assessment) {
    const cls = metaCache.classes.get(marksState.classId);
    const subj = metaCache.subjects.get(assessment.subject_id);
    metaEl.innerHTML = `
      ${escapeHtml(cls?.name || 'Class')} · ${escapeHtml(subj?.name || 'Subject')} ·
      ${escapeHtml(assessment.name)} · Max ${escapeHtml(assessment.max_marks)} ·
      ${fmtDate(assessment.assessment_date)} ·
      ${assessment.is_published ? '<span class="badge-status published">published</span>' : '<span class="badge-status draft">draft</span>'}
      · ${marksState.students.length} student(s)`;
  }

  function renderMarksTable() {
    if (!marksState.students.length) {
      tableWrap.innerHTML =
        '<div class="academics-table-wrap"><table class="billing-table"><tbody><tr><td class="empty-cell">No active students in this class.</td></tr></tbody></table></div>';
      return;
    }
    tableWrap.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table academics-marks-table">
          <thead>
            <tr>
              <th>Admission No.</th>
              <th>Student</th>
              <th class="num">Score</th>
              <th class="num">Max</th>
            </tr>
          </thead>
          <tbody>
            ${marksState.students
              .map((s) => {
                const existing = marksState.marksByStudent.get(s.id);
                const value =
                  existing !== undefined && existing !== null ? escapeHtml(existing) : '';
                return `
                <tr>
                  <td><code>${escapeHtml(s.admission_number)}</code></td>
                  <td>
                    <div class="student-cell">
                      <span class="student-name">${escapeHtml(studentName(s))}</span>
                    </div>
                  </td>
                  <td class="num">
                    <input
                      type="number"
                      class="score-input"
                      data-student-id="${escapeHtml(s.id)}"
                      min="0"
                      max="${escapeHtml(marksState.maxMarks)}"
                      step="0.5"
                      value="${value}"
                      placeholder="—"
                      aria-label="Score for ${escapeHtml(studentName(s))}"
                    >
                  </td>
                  <td class="num">${escapeHtml(marksState.maxMarks)}</td>
                </tr>`;
              })
              .join('')}
          </tbody>
        </table>
      </div>`;
  }

  async function saveMarks() {
    if (marksState.saving || !marksState.assessmentId) return;

    const inputs = [...tableWrap.querySelectorAll('.score-input')];
    const entries = [];
    const invalid = [];

    for (const input of inputs) {
      const raw = input.value.trim();
      input.classList.remove('input-error');
      const studentId = input.dataset.studentId;
      const hadMark = marksState.marksByStudent.has(studentId);

      if (raw === '') {
        // Cleared score: only submit if a mark already exists.
        if (hadMark) {
          entries.push({ student_id: studentId, marks_obtained: null });
        }
        continue;
      }

      const value = Number(raw);
      if (!Number.isFinite(value) || value < 0 || value > marksState.maxMarks) {
        invalid.push(input);
        input.classList.add('input-error');
        continue;
      }
      entries.push({ student_id: studentId, marks_obtained: value });
    }

    if (invalid.length) {
      showToast(
        `${invalid.length} score(s) are outside the allowed range 0–${marksState.maxMarks}.`,
        'error',
      );
      invalid[0].focus();
      return;
    }
    if (!entries.length) {
      showToast('No mark changes to save.', 'info');
      return;
    }

    marksState.saving = true;
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving…';

    try {
      await api.post('/marks/entry/batch', {
        assessment_id: marksState.assessmentId,
        marks: entries.map((e) => ({
          student_id: e.student_id,
          assessment_id: marksState.assessmentId,
          marks_obtained: e.marks_obtained,
          client_mutation_id: crypto.randomUUID(),
        })),
      });
      showToast(`Saved ${entries.length} mark(s).`, 'success');
      marksState.marksByStudent = new Map(
        entries.map((e) => [e.student_id, e.marks_obtained]),
      );
    } catch (err) {
      if (isOfflineFailure(err)) {
        // Offline / network down: queue each mark for /sync/push later.
        for (const e of entries) {
          enqueueSyncMutation({
            entity_type: 'mark',
            operation: 'create',
            payload: {
              student_id: e.student_id,
              assessment_id: marksState.assessmentId,
              marks_obtained: e.marks_obtained,
            },
          });
        }
        marksState.marksByStudent = new Map(
          entries.map((e) => [e.student_id, e.marks_obtained]),
        );
        showToast(
          `Offline — ${entries.length} mark(s) saved to the sync queue and will upload when you're back online.`,
          'info',
        );
      } else {
        showToast(errorMessage(err, 'Failed to save marks.'), 'error');
      }
    } finally {
      marksState.saving = false;
      saveBtn.disabled = false;
      saveBtn.textContent = 'Save Marks';
    }
  }

  classSel.addEventListener('change', () => {
    marksState.classId = classSel.value;
    marksState.students = [];
    marksState.marksByStudent = new Map();
    populateSubjects();
  });
  subjectSel.addEventListener('change', () => {
    marksState.subjectId = subjectSel.value;
    populateAssessments();
  });
  assessmentSel.addEventListener('change', () => {
    marksState.assessmentId = assessmentSel.value;
    if (marksState.assessmentId) loadSheet();
  });
  saveBtn.addEventListener('click', saveMarks);
}

/* ------------------------------------------------------------------ */
/* Report Cards view                                                   */
/* ------------------------------------------------------------------ */

const rcState = {
  classId: '',
  termId: '',
  reportCards: [],
  classStudentIds: null, // Set when a class filter is applied
  loading: false,
  loadError: '',
};

function reportCardsShellHtml() {
  const classes = sortedClasses();
  const terms = metaCache.terms || [];
  return `
    <div class="academics">
      <div class="academics-toolbar">
        <div class="academics-filters">
          <div class="filter-field">
            <label for="rc-class">Class</label>
            <select id="rc-class" class="academics-select">
              <option value="">All classes</option>
              ${classes.map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join('')}
            </select>
          </div>
          <div class="filter-field">
            <label for="rc-term">Term</label>
            <select id="rc-term" class="academics-select">
              <option value="">All terms</option>
              ${terms.map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="academics-actions">
          <button type="button" id="rc-generate" class="btn btn-primary" disabled
                  title="Generate or recalculate report cards for the selected class and term">
            Generate / Recalculate
          </button>
          <button type="button" id="rc-publish-all" class="btn btn-secondary" disabled>
            Publish Drafts
          </button>
          <button type="button" id="rc-refresh" class="btn btn-secondary btn-sm">Refresh</button>
        </div>
      </div>

      <div id="rc-hint" class="muted"></div>
      ${rcState.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(rcState.loadError)}</div>` : ''}
      <div id="rc-table-wrap"></div>
    </div>`;
}

function renderReportCardsView(container) {
  container.innerHTML = reportCardsShellHtml();

  const classSel = container.querySelector('#rc-class');
  const termSel = container.querySelector('#rc-term');
  const generateBtn = container.querySelector('#rc-generate');
  const publishAllBtn = container.querySelector('#rc-publish-all');
  const refreshBtn = container.querySelector('#rc-refresh');
  const hintEl = container.querySelector('#rc-hint');
  const tableWrap = container.querySelector('#rc-table-wrap');

  classSel.value = rcState.classId;
  termSel.value = rcState.termId;

  function isPublishable(rc) {
    return rc.status === 'draft' || rc.status === 'generated';
  }

  function visibleCards() {
    return rcState.reportCards.filter((rc) => {
      if (rcState.termId && rc.term_id !== rcState.termId) return false;
      if (rcState.classStudentIds) {
        return rcState.classStudentIds.has(rc.student_id);
      }
      return true;
    });
  }

  function renderTable() {
    const rows = visibleCards();
    const unpublished = rows.filter(isPublishable);
    publishAllBtn.disabled = !unpublished.length || rcState.loading;

    if (!rows.length) {
      tableWrap.innerHTML = `
        <div class="academics-table-wrap">
          <table class="billing-table"><tbody>
            <tr><td class="empty-cell">${rcState.loading ? 'Loading report cards…' : 'No report cards found for the selected filters.'}</td></tr>
          </tbody></table>
        </div>`;
      return;
    }

    tableWrap.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr>
              <th>Admission No.</th>
              <th>Student</th>
              <th class="num">Mean Grade</th>
              <th class="num">Mean Pts</th>
              <th class="num">Rank</th>
              <th>Status</th>
              <th>Generated</th>
              <th class="actions-col">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map((rc) => {
                const st = metaCache.students.get(rc.student_id);
                const name = st?.first_name
                  ? studentName(st)
                  : `Student ${String(rc.student_id).slice(0, 8)}`;
                const adm = st?.admission_number || '—';
                const publishable = isPublishable(rc);
                return `
                <tr>
                  <td><code>${escapeHtml(adm)}</code></td>
                  <td><span class="student-name">${escapeHtml(name)}</span></td>
                  <td class="num">${escapeHtml(rc.mean_grade ?? '—')}</td>
                  <td class="num">${rc.mean_points != null ? escapeHtml(Number(rc.mean_points).toFixed(2)) : '—'}</td>
                  <td class="num">${rc.class_rank != null ? escapeHtml(rc.class_rank) : '—'}</td>
                  <td>${statusBadge(rc.status)}</td>
                  <td>${fmtDate(rc.generated_at || rc.created_at)}</td>
                  <td class="actions-col">
                    <button type="button" class="btn btn-secondary btn-sm" data-action="pdf" data-rc-id="${escapeHtml(rc.id)}">PDF</button>
                    ${publishable ? `<button type="button" class="btn btn-primary btn-sm" data-action="publish" data-rc-id="${escapeHtml(rc.id)}">Publish</button>` : ''}
                  </td>
                </tr>`;
              })
              .join('')}
          </tbody>
        </table>
      </div>`;

    tableWrap.querySelectorAll('[data-action="pdf"]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        btn.textContent = '…';
        try {
          const rc = rows.find((r) => r.id === btn.dataset.rcId);
          const st = rc ? metaCache.students.get(rc.student_id) : null;
          await downloadPdf(
            `/report-cards/${btn.dataset.rcId}/pdf`,
            `report-card-${st?.admission_number || btn.dataset.rcId}.pdf`,
          );
        } catch (err) {
          showToast(errorMessage(err, 'Failed to download report card.'), 'error');
        } finally {
          btn.disabled = false;
          btn.textContent = 'PDF';
        }
      }),
    );
    tableWrap.querySelectorAll('[data-action="publish"]').forEach((btn) =>
      btn.addEventListener('click', () => publishCards([btn.dataset.rcId])),
    );
  }

  function updateGenerateState() {
    const term = (metaCache.terms || []).find((t) => t.id === rcState.termId);
    generateBtn.disabled = !rcState.classId || !rcState.termId || rcState.loading || !term?.academic_year_id;
    hintEl.textContent = rcState.classId && rcState.termId && !term?.academic_year_id
      ? 'Cannot determine the academic year for this term.'
      : rcState.classId && !rcState.termId
        ? 'Select a term to enable generation.'
        : '';
  }

  async function loadReportCards() {
    rcState.loading = true;
    rcState.loadError = '';
    renderTable();
    updateGenerateState();
    try {
      const data = await api.get('/report-cards?limit=1000');
      rcState.reportCards = data.report_cards || [];
    } catch (err) {
      rcState.loadError = errorMessage(err, 'Failed to load report cards.');
      rcState.reportCards = [];
    } finally {
      rcState.loading = false;
      renderTable();
      updateGenerateState();
    }
  }

  async function applyClassFilter() {
    rcState.classStudentIds = null;
    if (!rcState.classId) {
      renderTable();
      updateGenerateState();
      return;
    }
    try {
      const data = await api.get(`/students?class_id=${rcState.classId}&limit=100`);
      const rows = data.students || data || [];
      rcState.classStudentIds = new Set(rows.map((s) => s.id));
      // Cache student details for name resolution.
      for (const s of rows) metaCache.students.set(s.id, s);
    } catch {
      rcState.classStudentIds = new Set();
    }
    renderTable();
    updateGenerateState();
  }

  async function generateCards() {
    const term = (metaCache.terms || []).find((t) => t.id === rcState.termId);
    if (!rcState.classId || !term?.academic_year_id) return;

    generateBtn.disabled = true;
    generateBtn.textContent = 'Generating…';
    try {
      const data = await api.get(`/students?class_id=${rcState.classId}&limit=100&status=active`);
      const rows = data.students || data || [];
      const studentIds = rows.map((s) => s.id);
      if (!studentIds.length) {
        showToast('No active students in this class.', 'error');
        return;
      }
      const created = await api.post('/report-cards/generate', {
        academic_year_id: term.academic_year_id,
        term_id: rcState.termId,
        student_ids: studentIds,
      });
      showToast(`Generated/recalculated ${Array.isArray(created) ? created.length : 0} report card(s).`, 'success');
      await loadReportCards();
    } catch (err) {
      showToast(errorMessage(err, 'Failed to generate report cards.'), 'error');
    } finally {
      generateBtn.disabled = false;
      generateBtn.textContent = 'Generate / Recalculate';
      updateGenerateState();
    }
  }

  async function publishCards(ids) {
    try {
      const res = await api.post('/report-cards/publish', { report_card_ids: ids });
      showToast(`Published ${res?.published ?? ids.length} report card(s).`, 'success');
      await loadReportCards();
    } catch (err) {
      showToast(errorMessage(err, 'Failed to publish report cards.'), 'error');
    }
  }

  classSel.addEventListener('change', () => {
    rcState.classId = classSel.value;
    applyClassFilter();
    updateGenerateState();
  });
  termSel.addEventListener('change', () => {
    rcState.termId = termSel.value;
    renderTable();
    updateGenerateState();
  });
  generateBtn.addEventListener('click', generateCards);
  publishAllBtn.addEventListener('click', () => {
    const ids = visibleCards().filter(isPublishable).map((r) => r.id);
    if (ids.length) publishCards(ids);
  });
  refreshBtn.addEventListener('click', loadReportCards);

  loadReportCards();
  updateGenerateState();
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

export async function renderAcademics(sectionId) {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;

  pageBody.innerHTML = '<div id="academics-root"><p class="muted">Loading academics…</p></div>';
  const root = document.getElementById('academics-root');

  try {
    await loadMeta();
  } catch (err) {
    root.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load academic data.'))}</div>`;
    return;
  }

  const role = getRole();

  if (sectionId === 'marks') {
    renderMarksView(root);
    return;
  }

  if (sectionId === 'reports') {
    renderReportCardsView(root);
    return;
  }

  // 'academics' hub: tabbed Marks Entry / Report Cards.
  const defaultTab = role === 'teacher' ? 'marks' : 'report-cards';
  root.innerHTML = `
    <div class="academics-hub">
      <div class="academics-tabs" role="tablist">
        <button type="button" class="academics-tab" role="tab" data-tab="marks">Marks Entry</button>
        <button type="button" class="academics-tab" role="tab" data-tab="report-cards">Report Cards</button>
      </div>
      <div id="academics-tab-body"></div>
    </div>`;

  const body = root.querySelector('#academics-tab-body');
  const tabs = [...root.querySelectorAll('.academics-tab')];

  function activate(tab) {
    tabs.forEach((t) => {
      const active = t.dataset.tab === tab;
      t.classList.toggle('active', active);
      t.setAttribute('aria-selected', String(active));
    });
    body.innerHTML = '';
    if (tab === 'marks') renderMarksView(body);
    else renderReportCardsView(body);
  }

  tabs.forEach((t) => t.addEventListener('click', () => activate(t.dataset.tab)));
  activate(defaultTab);
}
