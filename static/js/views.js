import { variety, wireVariety } from './account.js';
import { library, label, unit } from './library.js';
import { learnTabs, learningView, setupLearning, quantity } from './learning.js';
import {
  today,
  shift,
  fmt,
  week,
  relative,
  duration,
  ampm,
  alerts,
  plan,
  status,
  sorters,
  late,
  reminders,
} from './model.js';
import { setupArt } from './art.js';
import { renderProfessor } from './professor.js';
import { selectionBar, setupSelection } from './multiselect.js';

export const $ = (selector) => document.querySelector(selector);
export const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
export const icon = (name, size = 20) =>
  `<svg aria-hidden="true" class="icon" width="${size}" height="${size}"><use href="/static/icons.svg#${name}"/></svg>`;
export const button = (action, ico, label, id = '', css = 'icon-btn') =>
  `<button type="button" class="${css}" title="${esc(label)}" aria-label="${esc(label)}" data-action="${action}" data-id="${id}">${icon(ico, 18)}</button>`;
export const btn = (action, label, ico = '', css = 'primary', id = '') =>
  `<button type="button" class="btn ${css}" data-action="${action}" data-id="${id}">${ico ? icon(ico, 18) : ''}${label}</button>`;
export const options = (items, selected) =>
  Object.entries(items)
    .map(
      ([id, label]) =>
        `<option value="${id}" ${String(selected) === id ? 'selected' : ''}>${esc(label)}</option>`,
    )
    .join('');
export const empty = (ico, title, body, action = '') =>
  `<div class="empty">${icon(ico, 32)}<h3>${title}</h3><p>${body}</p>${action}</div>`;
export const logo =
  '<a class="brand" href="#dashboard"><img src="/static/logo.svg" width="36" height="36" alt="">StudyFlow</a>';
export const ui = {
  page: 'dashboard',
  day: today(),
  filter: 'all',
  course: '',
  search: '',
  sort: 'due',
  docCourse: '',
  studyTab: 'sets',
  mode: 'questions',
  formats: ['questions'],
  practiceCourse: '',
  document: '',
  topic: '',
};
export const db = {};
export const course = (id) =>
  db.courses.find((c) => c._id === id) || {
    name: id ? 'Unknown course' : 'Independent study',
    color: 'indigo',
  };
export const courseOptions = (selected, all = '') =>
  options(
    Object.fromEntries([...(all ? [['', all]] : []), ...db.courses.map((c) => [c._id, c.name])]),
    selected,
  );
export const courseTag = (id) => `<span class="tag ${course(id).color}">${esc(course(id).name)}</span>`;
export const modes = {
  questions: ['circle-question-mark', 'Practice questions', 'Test your recall'],
  cards: ['layers', 'Flashcards', 'Flip to check your answer'],
  hints: ['lightbulb', 'Guided hints', 'Solve it step by step'],
  explain: ['book-open', 'Explanations', 'Read the source in context'],
};
export const pages = {
  dashboard: ['layout-dashboard', 'Dashboard'],
  tasks: ['square-check-big', 'My tasks'],
  planner: ['calendar-days', 'Study planner'],
  documents: ['files', 'Documents'],
  practice: ['sparkles', 'Practice'],
  professor: ['graduation-cap', 'Professor'],
  courses: ['graduation-cap', 'My courses'],
};
const addTask = () => btn('add-task', 'Add task', 'plus');
const upload = () => btn('upload', 'Upload material', 'upload', 'secondary');
const arrow = (label, page) => `<a class="link" href="#${page}">${label}${icon('arrow-right', 16)}</a>`;

export function layout() {
  const { profile, courses } = db;
  const name = profile.name;
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => Array.from(s)[0])
    .join('')
    .toUpperCase();
  const title = pages[ui.page][1];
  document.title = title + ' · StudyFlow';
  $('#side').innerHTML = `
    <div class="brand-row">${logo}${button('close-nav', 'x', 'Close navigation', '', 'icon-btn mobile')}</div>
    <nav aria-label="Main">${Object.entries(pages)
      .filter(([id]) => id !== 'courses')
      .map(
        ([id, [ico, label]]) =>
          `<a href="#${id}" ${ui.page === id ? 'aria-current="page"' : ''}>${icon(ico, 21)}${label}</a>`,
      )
      .join('')}</nav>
    <div class="course-head"><a href="#courses">My courses</a>${button('add-course', 'plus', 'Add course')}</div>
    <div class="course-list">${courses.map((c) => `<button data-action="course-tasks" data-id="${c._id}" class="${c.color} ${ui.page === 'tasks' && ui.course === c._id ? 'selected' : ''}"><i class="dot"></i><span>${esc(c.name)}</span></button>`).join('') || btn('add-course', 'Add a course', 'plus', 'secondary')}</div>
    <div class="side-base"><button class="nav-btn" data-action="settings">${icon('settings', 21)}Settings</button>
    <button class="user" data-action="account" aria-label="Profile and settings"><span class="avatar">${esc(initials)}</span><span><strong>${esc(name)}</strong><small>Student</small></span>${icon('chevrons-up-down', 16)}</button></div>`;
  $('#top').innerHTML =
    `<div>${button('open-nav', 'menu', 'Open navigation', '', 'icon-btn mobile')}<h1>${title}</h1><div class="spacer"></div>
    <button class="search-btn" data-action="search" aria-label="Search StudyFlow">${icon('search', 19)}<span>Search anything...</span><kbd>Ctrl K</kbd></button>
    <button id="theme-toggle" class="icon-btn" data-action="theme"></button>
    <button id="bell" class="icon-btn" data-action="alerts"></button></div>`;
  themeButton();
  updateBell();
  render();
}

export function themeButton() {
  const trigger = $('#theme-toggle');
  if (!trigger) return;
  const dark = document.documentElement.dataset.theme === 'dark';
  trigger.innerHTML = icon(dark ? 'sun' : 'moon', 21);
  trigger.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
  trigger.setAttribute('aria-label', trigger.title);
}
export function updateBell() {
  const n = alerts(db).length;
  if (!$('#bell')) return;
  $('#bell').innerHTML = icon(db.profile.reminders ? 'bell' : 'bell-off', 22) + (n ? '<b></b>' : '');
  $('#bell').setAttribute('aria-label', `Reminders (${n})`);
  $('#bell').title = n + ' active reminders';
}

export function taskRow(t, details = false) {
  const over = late(t),
    when = relative(t.due);
  const label = when + (t.time ? ' at ' + ampm(t.time) : '');
  return `<article class="task-row ${t.done ? 'done' : ''}">
    <input type="checkbox" class="task-check" data-toggle="${t._id}" ${t.done ? 'checked' : ''} aria-label="${t.done ? 'Reopen' : 'Complete'} ${esc(t.title)}">
    <button class="task-open" data-action="edit-task" data-id="${t._id}">
      <span class="task-main"><strong>${esc(t.title)}</strong>
      <span class="meta">${courseTag(t.course)}<span>${icon('clock', 14)}${duration(t.minutes)}</span>${t.source ? icon('file-text', 14) : ''}</span></span>
      <span class="when ${over ? 'danger' : t.due === today() && !t.done ? 'urgent' : ''}" title="${label}">${icon('calendar-days', 15)}${when}${details && t.time ? ' · ' + ampm(t.time) : ''}</span>
      <span title="${t.priority} priority" aria-label="${t.priority} priority" class="flag ${t.priority}">${icon('flag', 17)}</span>
    </button>${button('edit-task', 'ellipsis', 'Options for ' + t.title, t._id)}
  </article>`;
}
function metric(name, value, ico, color, filter) {
  return `<button class="card metric ${color}" data-action="metric" data-id="${filter}"><span class="tile">${icon(ico, 24)}</span><span><strong>${value}</strong><small>${name}</small></span></button>`;
}
function dashboard() {
  const { tasks, profile } = db;
  const count = (k) => tasks.filter(status[k]).length;
  const due = count('today'),
    overdue = count('overdue');
  const list = tasks.filter(status.upcoming).sort(sorters.due);
  const hour = new Date().getHours();
  const blocks = plan(tasks, profile, db.sessions);
  const minutes = (blocks[today()] || []).reduce((sum, b) => sum + b.task.minutes, 0);
  return `
  <section class="hero"><div class="art"></div>
    <div class="hero-copy">
    <div class="hero-date">${icon('calendar-days', 16)}${fmt(today(), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</div>
    <h2>Good ${hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening'}, ${esc(profile.name.split(/\s/)[0])}!</h2>
    <p>${due || overdue ? `You have <b>${due} task${due === 1 ? '' : 's'} due today</b>${overdue ? ' and <b class="danger">' + overdue + ' overdue</b>' : ''}.` : 'You’re all caught up for today.'}</p>
    <div class="actions">${addTask()}${upload()}</div></div>
  </section>
  <div class="metrics">
    ${metric('Upcoming', list.length, 'calendar-days', 'violet', 'upcoming')}
    ${metric('Overdue', overdue, 'circle-alert', 'red', 'overdue')}
    ${metric('Completed', count('completed'), 'circle-check-big', 'green', 'completed')}
    ${metric('Planned today', duration(minutes), 'clock', 'orange', 'planner')}
  </div>
  <div class="dash-grid"><section class="card task-card">
    <div class="card-head"><h2>Upcoming tasks</h2>${arrow('View all', 'tasks')}</div>
    ${
      list
        .slice(0, 5)
        .map((t) => taskRow(t))
        .join('') ||
      empty(
        'calendar-check',
        'No upcoming deadlines',
        'Add a task or check your unscheduled work.',
        addTask(),
      )
    }
  </section>${agenda(blocks, true)}</div>`;
}

function agenda(blocks, compact = false) {
  const days = week(ui.day);
  const sessions = blocks[ui.day] || [];
  const total = sessions.reduce((n, { task }) => n + task.minutes, 0);
  return `<section class="card agenda ${compact ? 'compact' : ''}">
  <div class="card-head"><h2>${compact ? 'Study plan' : fmt(ui.day, { month: 'long', year: 'numeric' })}</h2>
    <div class="actions">${!compact ? btn('today', 'Today', '', 'secondary small') : ''}
    ${button('prev-week', 'chevron-left', 'Previous week')}${button('next-week', 'chevron-right', 'Next week')}</div>
  </div>
  <div class="days">${days.map((d) => `<button data-action="day" data-id="${d}" aria-label="${fmt(d, { dateStyle: 'full' })}" aria-pressed="${ui.day === d}" class="${d === today() ? 'now' : ''}"><span>${fmt(d, { weekday: 'short' })}</span><b>${Number(d.slice(-2))}</b><i class="${blocks[d] ? 'busy' : ''}"></i></button>`).join('')}</div>
  <div class="day-title"><strong>${ui.day === today() ? 'Today' : fmt(ui.day, { weekday: 'short', month: 'short', day: 'numeric' })}</strong><small>${duration(total)} planned</small></div>
  ${total > db.profile.dailyMinutes ? '<div class="warning">Over your daily study goal. Move a task to another day.</div>' : ''}
  <div class="sessions">${
    sessions
      .map(
        ({ task: t, start, lateStart, conflict }) => `<div class="session ${course(t.course).color}">
    <div class="time">${ampm(start).replace(' ', '<small>')}${lateStart ? ' +1' : ''}</small></div><div class="block">
    <button data-action="${t.session ? 'edit-session' : 'edit-task'}" data-id="${t._id}"><strong>${esc(t.title)}</strong><small>${compact ? '' : esc(course(t.course).name) + ' · '}${duration(t.minutes)}${conflict ? ' · <span class="danger">Past deadline</span>' : !compact ? ' · ' + (t.session ? 'Study session' : t.due ? 'Due ' + relative(t.due) : 'No deadline') : ''}</small></button>
    ${compact ? '' : button(t.session ? 'complete-session' : 'complete', 'check', 'Complete ' + t.title, t._id)}</div></div>`,
      )
      .join('') ||
    empty(
      'coffee',
      ui.day < today() ? 'Past study day' : 'No tasks planned',
      ui.day < today() ? 'Choose today or a future date.' : 'Select a task and set its study date.',
      ui.day < today()
        ? btn('today', 'Today', '', 'secondary')
        : btn('plan-task', 'Add Session', 'plus', 'secondary'),
    )
  }</div>
  ${compact ? '<div class="agenda-foot">' + arrow('Open planner', 'planner') + '</div>' : ''}</section>`;
}

export function filteredTasks() {
  const list = db.tasks
    .filter(
      (t) =>
        (!ui.course || t.course === ui.course) &&
        status[ui.filter](t) &&
        (t.title + ' ' + course(t.course).name + ' ' + (t.source?.name || ''))
          .toLowerCase()
          .includes(ui.search.toLowerCase().trim()),
    )
    .sort(sorters[ui.sort]);
  return (
    list.map((t) => taskRow(t, true)).join('') ||
    empty(
      'list-checks',
      'No matching tasks',
      'Try a different filter or add a task.',
      btn('reset', 'Clear filters', '', 'secondary'),
    )
  );
}
function tasksView() {
  return `<div class="row-head"><h2>${ui.course ? esc(course(ui.course).name) : 'All coursework'}</h2><div class="actions">${ui.course ? btn('edit-course', 'Edit course', 'pencil', 'secondary', ui.course) : ''}${addTask()}</div></div>
    <section class="card task-card"><div class="toolbar">
    <label class="search-field">${icon('search', 17)}<input aria-label="Search tasks" id="task-search" placeholder="Search tasks" value="${esc(ui.search)}"></label>
    <select aria-label="Course" data-filter="course">${courseOptions(ui.course, 'All courses')}</select>
    <select aria-label="Task status" data-filter="filter">${options({ all: 'All tasks', open: 'Incomplete', today: 'Due today', upcoming: 'Upcoming', overdue: 'Overdue', completed: 'Completed', undated: 'No deadline' }, ui.filter)}</select>
    <select aria-label="Sort tasks by" data-filter="sort">${options({ due: 'Due date', priority: 'Priority', recent: 'Newest', duration: 'Study time', title: 'Title A–Z' }, ui.sort)}</select></div>
    <div id="task-list">${filteredTasks()}</div></section>`;
}
function planner() {
  const blocks = plan(db.tasks, db.profile, db.sessions);
  const { start, dailyMinutes } = db.profile;
  return `<div class="row-head"><h2>Weekly study schedule</h2>${btn('plan-task', 'Add Session', 'plus')}</div>
    <div class="planner-grid">${agenda(blocks)}
    <div class="stack"><section class="card pad"><h2>Daily schedule</h2>
    <p class="muted">Start at ${ampm(start)} · ${duration(dailyMinutes)} per day</p>
    <p>StudyFlow schedules incomplete tasks by deadline and priority. Choose a study date when editing a task to reserve time on a specific day.</p>
    ${btn('settings', 'Adjust schedule', 'sliders-horizontal', 'secondary')}</section>
    <section class="card pad"><h2>Study queue</h2><p>Tasks that need your attention first</p>
    ${
      db.tasks
        .filter(status.open)
        .sort(sorters.due)
        .slice(0, 6)
        .map(
          (t) =>
            `<button class="list-link" data-action="edit-task" data-id="${t._id}"><i class="dot ${course(t.course).color}"></i><span>${esc(t.title)}<small>${t.due ? 'Due ' + relative(t.due) : 'No deadline'} · ${duration(t.minutes)}</small></span>${icon('chevron-right', 16)}</button>`,
        )
        .join('') || '<p>No incomplete tasks.</p>'
    }
    ${arrow('All tasks', 'tasks')}</section></div></div>`;
}

function documents() {
  return library();
}

export const documentOptions = () =>
  options(
    Object.fromEntries([
      ['', 'All documents'],
      ...db.documents
        .filter((d) => !ui.practiceCourse || d.course === ui.practiceCourse)
        .map((d) => [d._id, unit(d) + ' · ' + label(d)]),
    ]),
    ui.document,
  );
export function sessionName(session) {
  if (session.topic) return session.topic;
  if (session.documents.length === 1) {
    const doc = db.documents.find((d) => d._id === session.documents[0]);
    return doc ? label(doc) : 'Study set';
  }
  return session.course ? course(session.course).name : 'Mixed study set';
}
function practice() {
  if (ui.studyTab !== 'sets') return learnTabs() + learningView(ui.studyTab);
  return (
    learnTabs() +
    `<div class="row-head"><h2>Create a practice set</h2></div><div class="planner-grid">
    <form class="card pad stack" id="practice-form">
      <div class="field-pair"><label>Course<select name="course" id="practice-course">${courseOptions(ui.practiceCourse, 'All courses')}</select></label>
      <label>Document<select name="document" id="practice-doc">${documentOptions()}</select></label></div>
      <label>Topic (optional)<input name="topic" maxlength="80" value="${esc(ui.topic)}" placeholder="e.g. working memory"></label>
      ${quantity()}${variety()}
      <fieldset id="formats"><legend>Practice formats</legend>${selectionBar()}
      <div class="modes">${Object.entries(modes)
        .map(
          ([id, [ico, title, text]]) =>
            `<label><input type="checkbox" name="mode" value="${id}" ${ui.formats.includes(id) ? 'checked' : ''}>${icon(ico, 24)}<strong>${title}</strong><small>${text}</small></label>`,
        )
        .join('')}</div></fieldset>
      <p>Switch between your chosen formats while studying. Every PDF includes questions, flashcards, hints and explanations from your notes.</p>
      <div class="form-error" role="alert"></div><button class="btn primary" aria-live="polite">${icon('sparkles', 18)}Generate practice</button>
    </form>
    <section class="card pad"><h2>Recent practice</h2>
    ${db.practice.map((s) => `<div class="history"><button class="list-link" data-action="session" data-id="${s._id}">${icon(modes[s.mode][0])}<span>${esc(sessionName(s))}<small>${modes[s.mode][1]} · ${s.count} items</small></span></button>${button('download-set', 'download', 'Download PDF for ' + sessionName(s), s._id)}${button('delete-set', 'trash-2', 'Delete practice set', s._id)}</div>`).join('') || empty('layers', 'No sets yet', 'Your saved practice will appear here.')}</section></div>`
  );
}
function courses() {
  return `<div class="row-head"><h2>Course library</h2>${btn('add-course', 'Add course', 'plus')}</div>
    <div class="doc-grid">${
      db.courses
        .map(
          (c) => `<section class="card pad ${c.color}">
      <div class="row-head"><span class="tile">${icon('book-open', 22)}</span>${button('edit-course', 'pencil', 'Edit ' + c.name, c._id)}</div>
      <h3>${esc(c.name)}</h3><p>${db.tasks.filter((t) => !t.done && t.course === c._id).length} open tasks · ${db.documents.filter((d) => d.course === c._id).length} documents</p>
      <div class="actions">${btn('course-tasks', 'View tasks', '', 'secondary small', c._id)}${btn('course-docs', 'Documents', '', 'soft small', c._id)}</div>
      ${btn('delete-course', 'Remove Course', 'trash-2', 'remove small course-remove', c._id)}</section>`,
        )
        .join('') ||
      empty('book-open', 'Add your first course', 'Group your tasks and documents by subject.')
    }</div>`;
}
export function render() {
  const existingArt = $('.hero .art');
  $('#content').innerHTML = {
    dashboard,
    tasks: tasksView,
    planner,
    documents,
    practice,
    courses,
    professor: () => '<section class="card professor" id="professor"></section>',
  }[ui.page]();
  if (ui.page === 'dashboard') setupArt(existingArt);
  if (ui.page === 'professor') renderProfessor({ db, icon, esc, options, courseOptions, btn });
  if (ui.page === 'practice') {
    setupLearning();
    wireVariety();
    if (!$('#formats')) return;
    setupSelection($('#formats'), 'input[name="mode"]', (checked) => {
      ui.formats = checked.map((el) => el.value);
      if (!ui.formats.includes(ui.mode)) ui.mode = ui.formats[0] || 'questions';
      $('#practice-form .primary').disabled =
        !checked.length || $('#practice-form').hasAttribute('aria-busy');
    });
  }
}
