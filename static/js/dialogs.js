import { today, alerts, ampm, relative, late, reminders, duration } from './model.js';
import { selectionBar, setupSelection } from './multiselect.js';
import { practiceChoices } from './selection.js';
import { permissionControl } from './reminders.js';
import {
  $,
  ui,
  db,
  esc,
  icon,
  btn,
  button,
  options,
  empty,
  courseOptions,
  courseTag,
  course,
  modes,
  sessionName,
} from './views.js';

export const dialog = $('#dialog');
export function modal(title, content, wide = false) {
  dialog.className = wide ? 'wide' : '';
  dialog.innerHTML =
    `<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2>${button('close', 'x', 'Close')}</div>` +
    content;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  const focus = dialog.querySelector('[autofocus]') || dialog.querySelector('button');
  focus?.focus({ preventScroll: true });
}
const footer = (label, del = '') =>
  `<div class="form-error" role="alert"></div><div class="actions form-foot">${del}<div class="spacer"></div>${btn('close', 'Cancel', '', 'secondary')}<button class="btn primary" type="submit">${label}</button></div>`;
export function confirmDelete(title, message, action, id) {
  modal(
    title,
    `<form id="confirm-form" data-url="/api/${action}/${id}"><p>${message}</p>${footer('Delete')}</form>`,
  );
}

export function confirmCourse(id) {
  const selected = course(id);
  const tasks = db.tasks.filter((t) => t.course === id).length;
  const documents = db.documents.filter((d) => d.course === id).length;
  const sessions = db.sessions.filter((s) => s.course === id).length;
  modal(
    'Remove Course',
    `<form id="confirm-form" data-url="/api/courses/${id}" data-course="${id}">
    <h3 class="filename">Remove “${esc(selected.name)}”?</h3>
    <p>This permanently removes the course, <strong>${tasks} task${tasks === 1 ? '' : 's'}</strong> (including completed work and reminders) and <strong>${documents} document${documents === 1 ? '' : 's'}</strong>.</p>
    <p>${sessions ? sessions + ' scheduled study session' + (sessions === 1 ? '' : 's') + ' will also be removed. ' : ''}Related practice sets, explanations and exams will also be removed, including shared sets. Tasks moved to another course stay, without the original source excerpt.</p>
    <div class="warning">This action can’t be undone.</div>
    ${footer('Remove Course')}</form>`,
  );
}

export function settings() {
  const p = db.profile;
  modal(
    'Settings',
    `<form id="settings-form">
    <div class="actions">${btn('account', 'Profile & privacy', 'circle-user-round', 'secondary small')}${btn('logout', 'Sign out', 'log-out', 'secondary small')}</div>
    <label>Student name<input required name="name" maxlength="50" value="${esc(p.name)}"></label>
    <h3>Study schedule</h3>
    <div class="field-pair"><label>Start time<input type="time" required name="start" value="${p.start}"></label>
    <label>Daily goal (minutes)<input type="number" required name="dailyMinutes" min="1" max="720" value="${p.dailyMinutes}"></label></div>
    <h3>Reminders</h3>
    <label class="tick"><input type="checkbox" name="reminders" ${p.reminders ? 'checked' : ''}>Show reminders</label>
    <label>Default for new tasks<select name="defaultReminder">${options(reminders, p.defaultReminder)}</select></label>
    <div class="desktop-option">
    <label class="tick"><input type="checkbox" name="desktop" ${p.desktop !== false ? 'checked' : ''}>Windows desktop alerts</label>
    <p>${db.desktopOnline ? 'The reminder process is running. Alerts and a short beep work with StudyFlow closed while you’re signed in and the PC is awake.' : 'The desktop process is offline. Browser alerts work while this page stays open. See README.md for Windows setup.'}</p>
    ${db.desktopOnline ? btn('desktop-test', 'Test desktop alert', 'bell-ring', 'secondary small') : ''}
    <span role="status" id="test-result"></span></div>
    <p>Tasks with reminders get an extra alert when less than 10 minutes remain. Times use your local time zone. Browser sound requires a click or tap.</p>
    <div id="permission">${permissionControl()}</div>
    ${p.hasDemo ? btn('clear-demo', 'Remove sample data', 'trash-2', 'remove') : ''}
    ${footer('Save changes')}</form>`,
  );
}
export function courseForm(id = '', resume = '') {
  const c = db.courses.find((x) => x._id === id);
  const colors = ['violet', 'blue', 'orange', 'green', 'pink', 'indigo', 'red', 'teal'];
  modal(
    c ? 'Edit course' : 'Add course',
    `<form id="course-form" data-id="${id}" data-resume="${resume}">
    <label>Course name<input required autofocus maxlength="60" placeholder="e.g. Computer Science" name="name" value="${esc(c?.name)}"></label>
    <fieldset><legend>Course color</legend><div class="swatches">${colors.map((color, i) => `<label class="${color}" title="${color}"><input type="radio" name="color" value="${color}" aria-label="${color}" ${color === (c?.color || colors[db.courses.length % colors.length]) ? 'checked' : ''}>${icon('check', 16)}</label>`).join('')}</div></fieldset>
    ${footer(c ? 'Save changes' : 'Add course', c ? btn('delete-course', 'Remove Course', 'trash-2', 'remove', id) : '')}</form>`,
  );
}
const priorities = { high: 'High', medium: 'Medium', low: 'Low' };
function fields(t = {}, scheduling = true) {
  return `<label>Task title<input ${t.excerpt ? '' : 'autofocus'} name="title" placeholder="What do you need to do?" required maxlength="140" value="${esc(t.title)}"></label>
    ${t.excerpt ? '' : `<label>Course<select name="course" required>${courseOptions(t.course || ui.course)}</select></label>`}
    <div class="field-pair"><label>Due date (optional)<input type="date" max="9999-12-31" name="due" value="${t.due || ''}"></label>
    <label>Due time (optional)<input type="time" name="time" value="${t.time || ''}"></label></div>
    <div class="field-pair"><label>Priority<select name="priority">${options(priorities, t.priority || 'medium')}</select></label>
    <label>Remind me<select name="reminder">${options(reminders, t.reminder ?? db.profile.defaultReminder)}</select></label></div>
    ${
      scheduling
        ? `<div class="field-pair"><label>Estimate (minutes)<input type="number" min="1" max="1440" required name="minutes" value="${t.minutes || 30}"></label>
    <label>Study date (optional)<input type="date" name="planned" max="9999-12-31" value="${t.planned || ''}"></label></div>`
        : ''
    }`;
}
export function taskForm(id = '', planned = '', selected = '') {
  if (!db.courses.length) return courseForm('', 'add-task');
  const t = db.tasks.find((x) => x._id === id);
  const source = t?.source;
  modal(
    t ? 'Edit task' : 'Add task',
    `<form id="task-form" data-id="${id}">
    ${fields(t || { planned, course: selected }, Boolean(t && ui.page === 'planner'))}
    ${source ? `<div class="excerpt"><strong>${esc(source.name)} · p. ${source.page}</strong><p>${esc(source.excerpt)}</p></div>` : ''}
    <label class="tick"><input name="done" type="checkbox" ${t?.done ? 'checked' : ''}>Completed</label>
    ${footer(t ? 'Save changes' : 'Add task', t ? btn('delete-task', 'Delete', 'trash-2', 'remove', id) : '')}</form>`,
  );
}
export function sessionForm(id = '', selected = '') {
  const entry = db.sessions.find((s) => s._id === id);
  const day = entry?.planned || ui.day;
  modal(
    entry ? 'Edit session' : 'Add Session',
    `<form id="session-form" data-id="${id}">
      <label>Topic or activity<input name="title" autofocus required maxlength="140" value="${esc(entry?.title)}" placeholder="e.g. Review virtual machines"></label>
      <label>Subject or course (optional)<select name="course">${courseOptions(entry?.course || selected, 'No course')}</select></label>
      <div class="field-pair"><label>Day<input type="date" name="planned" required max="9999-12-31" value="${day}"></label>
      <label>Start time<input type="time" name="start" required value="${entry?.start || db.profile.start}"></label></div>
      <label>Duration (minutes)<input type="number" name="minutes" min="1" max="1440" required value="${entry?.minutes || 30}"></label>
      ${footer(entry ? 'Save changes' : 'Add Session', entry ? btn('delete-session', 'Delete', 'trash-2', 'remove', id) : '')}</form>`,
  );
}
export function tooLarge(form) {
  const message = form.querySelector('.form-error');
  const pdf = /\.pdf$/i.test(form.elements.file.files[0]?.name);
  message.innerHTML =
    `This ${pdf ? 'PDF' : 'file'} exceeds the <strong>${db.uploadLimit / (1024 * 1024)} MB</strong> limit. ` +
    (pdf
      ? '<a href="https://www.adobe.com/acrobat/online/compress-pdf.html" target="_blank" rel="noopener noreferrer">Compress the PDF with Adobe Acrobat</a>, then upload the smaller file again. StudyFlow never sends your file to Adobe.'
      : 'Choose a smaller file and try again.');
  message.scrollIntoView({ block: 'nearest' });
}
function fileNames(doc, kind) {
  return `<label>Display name<input required name="title" maxlength="100" placeholder="e.g. ${kind === 'syllabus' ? 'Course outline' : 'Unit 1 Notes'}" value="${esc((doc?.title || doc?.name || '').slice(0, 100))}"></label>
    ${kind === 'syllabus' ? '' : `<label>Unit<input required name="unit" list="unit-list" maxlength="60" placeholder="e.g. Unit 1" value="${esc(doc ? doc.unit || 'General' : '')}"></label><datalist id="unit-list"></datalist>`}`;
}
function unitNames(course) {
  if (!$('#unit-list')) return;
  const names = new Set(db.documents.filter((d) => d.course === course && d.unit).map((d) => d.unit));
  $('#unit-list').innerHTML = [...names]
    .map((name) => `<option value="${esc(name)}"></option>`)
    .join('');
}
export function renameForm(id) {
  const d = db.documents.find((doc) => doc._id === id);
  modal(
    'Rename file',
    `<form id="rename-form" data-id="${id}">${courseTag(d.course)}
    ${fileNames(d, d.kind)}<p>Original file · ${esc(d.name)}</p>${footer('Save changes')}</form>`,
  );
  unitNames(d.course);
}
export function uploadForm(selected = '', kind = 'material', id = '') {
  if (!db.courses.length) return courseForm('', kind === 'syllabus' ? 'upload-syllabus' : 'upload');
  const previous = db.documents.find((d) => d._id === id);
  const cid = previous?.course || selected || (ui.page === 'documents' ? ui.docCourse : ui.course);
  kind = previous?.kind || kind;
  const syllabus = kind === 'syllabus';
  modal(
    id ? 'Replace file' : syllabus ? 'Upload Syllabus' : 'Upload Study Material',
    `<form id="upload-form" data-id="${id}">
    <input type="hidden" name="kind" value="${kind}">
    ${
      previous
        ? `<input type="hidden" name="course" value="${cid}">${courseTag(cid)}
      <div class="warning">Replacing “${esc(previous.name)}” removes its practice sets, explanations and exam results. Tasks keep their saved excerpts.</div>`
        : `<label>Course<select name="course" required>${courseOptions(cid, 'Choose a course')}</select></label>`
    }
    ${fileNames(previous, kind)}
    <label class="drop" id="drop">${icon('cloud-upload', 32)}<strong id="file-label">Choose a file or drop it here</strong>
     <span>PDF, DOC, DOCX, JPG, JPEG, PNG · up to ${db.uploadLimit / (1024 * 1024)} MB</span><input required type="file" name="file" accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"></label>
    <p>Use a PDF with selectable text (up to 120 pages) or a clear image for local text recognition. Review any suggested deadlines before saving them.</p>
    ${footer(id ? 'Replace file' : 'Upload file')}</form>`,
  );
  const file = $('#drop input');
  const fields = file.form.elements;
  unitNames(cid);
  fields.course.addEventListener('change', () => unitNames(fields.course.value));
  file.addEventListener('change', () => {
    const chosen = file.files[0];
    $('#file-label').textContent = chosen?.name || 'Choose a file or drop it here';
    const error = file.form.querySelector('.form-error');
    error.textContent = '';
    if (!chosen) return;
    if (chosen.size > db.uploadLimit) return tooLarge(file.form);
    if (!/\.(pdf|docx?|jpe?g|png)$/i.test(chosen.name)) {
      error.textContent = 'Choose a PDF, Word document, JPG or PNG. Audio and video are unsupported.';
      return;
    }
    if (!fields.title.value || fields.title.value === fields.title.dataset.auto) {
      fields.title.value = chosen.name.replace(/\.[^.]+$/, '').slice(0, 100);
      fields.title.dataset.auto = fields.title.value;
    }
  });
  $('#drop').addEventListener('dragover', (e) => e.preventDefault());
  $('#drop').addEventListener('drop', (e) => {
    e.preventDefault();
    if (e.dataTransfer.files.length !== 1) {
      file.form.querySelector('.form-error').textContent = 'Drop one file at a time.';
      return;
    }
    file.files = e.dataTransfer.files;
    file.dispatchEvent(new Event('change'));
  });
}
export function review(id) {
  const d = db.documents.find((x) => x._id === id);
  const items = d.suggestions
    .map((s, i) => ({ ...s, index: i }))
    .filter((s) => !db.tasks.some((t) => t.source?.document === id && t.source.index === s.index));
  modal(
    'Review deadlines',
    `<form id="review-form" data-id="${id}">
    <div>${courseTag(d.course)}<h3 class="filename">${esc(d.title || d.name)}</h3></div>
    ${
      items.length
        ? `<p>Check each proposed deadline against the source. You can save a task without a date. Only checked suggestions will be added.</p>
    ${items.length === 100 ? '<p>Showing the first 100 suggestions.</p>' : ''}
    ${selectionBar()}
    ${items
      .map(
        (s) => `<section class="suggestion">
      <label class="tick"><input type="checkbox" data-include="${s.index}" ${s.warning ? '' : 'checked'}>${esc(s.title)}</label>
      <div class="excerpt"><strong>Page ${s.page}</strong> · ${esc(s.excerpt)}</div>
      ${s.warning ? `<div class="warning">${esc(s.warning)}</div>` : ''}
      <fieldset data-index="${s.index}" ${s.warning ? 'disabled' : ''}>${fields(s)}</fieldset>
    </section>`,
      )
      .join('')}${footer('Save selected')}`
        : empty(
            'file-check-2',
            d.suggestions.length ? 'All suggestions saved' : 'No deadlines detected',
            'Your document is available for reading and practice.',
            btn('practice-doc', 'Start practice', 'sparkles', 'primary', id),
          )
    }
  </form>`,
    true,
  );
  setupSelection($('#review-form'), '[data-include]', (selected, rows) => {
    for (const row of rows) row.closest('section').querySelector('fieldset').disabled = !row.checked;
    $('#review-form button[type="submit"]').disabled = !selected.length;
  });
}
export function readDocument(doc, page = 1) {
  modal(
    doc.title || doc.name,
    `<div class="stack">${courseTag(doc.course)}<small>${esc(doc.name)}</small>
    ${doc.hasOriginal ? `<a class="link" href="/api/documents/${doc._id}/file" download>Download original file</a>` : '<small>Saved text only · Replace the file to store the original.</small>'}
    <div class="actions">${doc.suggestions.length ? btn('review', 'Review deadlines', 'calendar-days', 'secondary', doc._id) : ''}${btn('practice-doc', 'Practice', 'sparkles', 'primary', doc._id)}${btn('prof-doc', 'Ask Professor', 'graduation-cap', 'soft', doc._id)}</div>
    ${doc.pages.map((text, i) => `<div id="source-${i + 1}" class="excerpt"><strong>Page ${i + 1}</strong><p class="source-text">${esc(text) || 'No text on this page.'}</p></div>`).join('')}</div>`,
    true,
  );
  if (page > 1) $('#source-' + page)?.scrollIntoView();
}
export function remindersDialog() {
  const items = alerts(db);
  modal(
    'Reminders',
    `<div class="stack">${
      items.length
        ? items
            .map(
              (
                t,
              ) => `<button class="list-link" data-action="edit-task" data-id="${t._id}"><i class="dot ${course(t.course).color}"></i><span>${esc(t.title)}
    <small class="${late(t) ? 'danger' : ''}">${late(t) ? 'Overdue' : 'Due'} · ${relative(t.due)} ${t.time ? ampm(t.time) : ''} · ${duration(t.minutes)}</small></span>${icon('chevron-right', 17)}</button>`,
            )
            .join('')
        : empty(
            'bell',
            db.profile.reminders ? 'You’re all caught up' : 'Reminders are off',
            'You can set a reminder when editing a task.',
          )
    }
    ${btn('settings', 'Reminder settings', 'settings', 'secondary')}</div>`,
  );
}

function results(text) {
  const q = text.toLowerCase().trim();
  const rows = [
    ...db.tasks.map((t) => [
      'edit-task',
      t.title,
      course(t.course).name + ' · ' + (t.done ? 'Completed' : relative(t.due)),
      t._id,
      'square-check-big',
    ]),
    ...db.courses.map((c) => ['course-tasks', c.name, 'Course', c._id, 'book-open']),
    ...db.documents.map((d) => ['read', d.title || d.name, d.unit || 'Document', d._id, 'file-text']),
  ];
  return (
    rows
      .filter(([, label, sub]) => (label + ' ' + sub).toLowerCase().includes(q))
      .slice(0, 20)
      .map(
        ([action, label, sub, id, ico]) =>
          `<button class="list-link" data-action="${action}" data-id="${id}">${icon(ico, 18)}<span>${esc(label)}<small>${esc(sub)}</small></span></button>`,
      )
      .join('') || '<p>No matching results.</p>'
  );
}
export function searchDialog() {
  modal(
    'Search StudyFlow',
    `<input type="search" placeholder="Search tasks, courses and documents" aria-label="Search" autofocus id="quick-search"><div id="results">${results('')}</div>`,
  );
  $('#quick-search').oninput = (e) => ($('#results').innerHTML = results(e.target.value));
  $('#quick-search').onkeydown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      $('#results button')?.click();
    }
  };
}

export let current;
export function study(session, index = 0, step = 0) {
  if (!session.items.length)
    return modal(
      'Practice',
      empty('layers', 'Empty set', 'Generate a new practice set from your documents.'),
    );
  const selected =
    current?.session === session ? current.selected : new Set(session.items.map((_, i) => i));
  current = { session, index, step, selected };
  const { items, mode } = session;
  const item = items[index];
  const show = mode === 'explain' || step >= 3;
  const hintMode = mode === 'hints';
  const end = index === items.length - 1;
  const prompt = mode === 'cards' || mode === 'explain' ? item.front : item.prompt;
  modal(
    modes[mode][1],
    `<div class="study-set stack">
    ${session.formats?.length > 1 ? `<label class="format-switch">Study format<select id="study-mode">${options(Object.fromEntries(session.formats.map((id) => [id, modes[id][1]])), mode)}</select></label>` : ''}
    <div class="row-head"><strong>${esc(sessionName(session))}</strong><small>${index + 1} of ${items.length}</small></div>
    ${session.notice ? '<div class="warning" role="status">' + esc(session.notice) + '</div>' : session.method === 'local-ai' ? '<small>Local AI · Check the explanation against the linked page.</small>' : ''}
    <progress value="${index + 1}" max="${items.length}"></progress>
    <div class="prompt"><h2>${esc(prompt)}</h2>
      ${show && mode !== 'explain' ? '<p>' + esc(item.answer) + '</p>' : ''}</div>
    ${
      step > 0 && step < 3
        ? item.hints
            .slice(0, step)
            .map((hint, i) => `<div class="excerpt"><strong>Hint ${i + 1}</strong> · ${esc(hint)}</div>`)
            .join('')
        : ''
    }
    ${
      show
        ? `<div class="excerpt"><strong>Source explanation</strong><p>${esc(item.explanation)}</p>${item.context ? '<p>' + esc(item.context) + '</p>' : ''}<button class="link" data-action="read" data-id="${item.document}" data-page="${item.page}">${icon('file-text', 15)}${esc([item.courseName, item.unit, item.filename].filter(Boolean).join(' · '))} · p. ${item.page}</button></div>`
        : `<div class="actions">${mode !== 'cards' && step < 2 ? btn('hint', step ? 'Next hint' : 'Show hint', 'lightbulb', 'soft') : ''}
      ${!hintMode || step >= 2 ? btn('answer', mode === 'cards' ? 'Flip card' : 'Show answer', 'eye') : ''}</div>`
    }
    ${btn('prof-question', 'Ask Professor', 'graduation-cap', 'secondary small')}
    ${practiceChoices(session, selected)}
    <div class="actions form-foot">${index ? btn('prev', 'Previous', 'arrow-left', 'secondary') : ''}<div class="spacer"></div>
      ${end ? btn('close', 'Finish', 'check', 'secondary') : btn('next', 'Next', 'arrow-right', 'secondary')}</div>
  </div>`,
    true,
  );
  setupSelection($('.practice-export'), '[data-pdf-item]', (checked) => {
    current.selected = new Set(checked.map((input) => Number(input.value)));
    $('.practice-export [data-action="download-set"]').disabled = !checked.length;
    $('.download-status').textContent = '';
  });
}
