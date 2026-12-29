import { authScreen, profileActions } from './account.js';
import { today, shift, alerts, plan, late } from './model.js';
import { startReminders, tasksChanged, dismissUrgent, requestPermission } from './reminders.js';
import { numberChoice, showGuide } from './learning.js';
import { assessmentControls } from './attempts.js';
import { downloadSet, downloadPdf } from './selection.js';
import {
  coachActions,
  beginChat,
  sendChat,
  choosePrompt,
  showHistory,
  reopen,
  removeChat,
  confirmChat,
} from './professor.js';
import {
  $,
  db,
  ui,
  esc,
  icon,
  btn,
  logo,
  empty,
  pages,
  layout,
  themeButton,
  render,
  updateBell,
  filteredTasks,
  documentOptions,
} from './views.js';
import {
  dialog,
  modal,
  settings,
  taskForm,
  sessionForm,
  courseForm,
  confirmCourse,
  tooLarge,
  uploadForm,
  renameForm,
  review,
  confirmDelete,
  remindersDialog,
  searchDialog,
  readDocument,
  study,
  current,
} from './dialogs.js';

let toastTimer;
function toast(text, fail = false) {
  clearTimeout(toastTimer);
  const el = $('#toast');
  el.hidden = false;
  el.classList.toggle('failed', fail);
  el.innerHTML = icon(fail ? 'circle-alert' : 'circle-check', 18) + esc(text);
  toastTimer = setTimeout(() => (el.hidden = true), 3800);
}

async function api(path, method = 'GET', payload) {
  const headers = { 'X-StudyFlow': '1' };
  if (db.profile) headers['X-Workspace'] = db.profile._id;
  let body = payload;
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(payload);
  }
  let response;
  try {
    response = await fetch('/api/' + path, { method, headers, body });
  } catch {
    throw new Error('Cannot reach StudyFlow. Check that the server is running.');
  }
  const data = await response.json().catch(() => ({ error: 'Unexpected response from the server.' }));
  if (response.status === 401 && db.profile) location.reload();
  if (!response.ok || data.error)
    throw Object.assign(new Error(data.error || 'Request failed.'), { status: response.status });
  return data;
}
async function refresh() {
  Object.assign(db, await api('state'));
  if (!db.courses.some((c) => c._id === ui.course)) ui.course = '';
  if (!db.courses.some((c) => c._id === ui.docCourse)) ui.docCourse = '';
  if (!db.courses.some((c) => c._id === ui.practiceCourse)) ui.practiceCourse = '';
  if (!db.documents.some((d) => d._id === ui.document)) ui.document = '';
  previous = alerts(db).map((t) => t._id);
  tasksChanged(db);
}
function nav(open = false) {
  $('#side').classList.toggle('open', open);
  $('#shade').hidden = !open;
  $('#main').inert = open;
  if (open) $('#side .brand').focus();
}
const resetTasks = () => Object.assign(ui, { course: '', search: '', sort: 'due', filter: 'all' });
function go(page, changes = {}) {
  dialog.close();
  nav();
  if (page === 'tasks') resetTasks();
  if (page === 'documents') ui.docCourse = '';
  if (page === 'planner' || page === 'dashboard') ui.day = today();
  Object.assign(ui, { page }, changes);
  if (location.hash !== '#' + page) history.pushState({}, '', '#' + page);
  layout();
  window.scrollTo(0, 0);
  $('#content').focus({ preventScroll: true });
}
function route() {
  const name = location.hash.slice(1);
  return Object.hasOwn(pages, name) ? name : 'dashboard';
}
async function init() {
  try {
    await refresh();
    document.documentElement.dataset.theme = db.profile.theme === 'dark' ? 'dark' : 'light';
    try {
      localStorage.setItem('studyflow.theme', document.documentElement.dataset.theme);
    } catch {}
    ui.page = route();
    layout();
    startReminders(api, db);
  } catch (error) {
    if (error.status === 401) return authScreen(api);
    $('#side').innerHTML = '<div class="brand-row">' + logo + '</div>';
    $('#content').innerHTML =
      '<section class="card">' +
      empty(
        'circle-alert',
        'StudyFlow couldn’t load',
        esc(error.message),
        btn('retry', 'Try again', 'refresh-cw'),
      ) +
      '</section>';
  }
}
async function toggle(id, done) {
  await api('tasks/' + id, 'PATCH', { done });
  db.tasks.find((t) => t._id === id).done = done;
  tasksChanged(db);
  updateBell();
  render();
  toast(done ? 'Task completed' : 'Task reopened');
}
function report(error, form) {
  if (form?.id === 'upload-form' && error.status === 413) return tooLarge(form);
  const message = form?.querySelector('.form-error');
  if (message) {
    message.textContent = error.message;
    message.scrollIntoView({ block: 'nearest' });
  } else if (dialog.open) {
    const note = document.createElement('div');
    note.className = 'form-error';
    note.setAttribute('role', 'alert');
    note.textContent = error.message;
    dialog.append(note);
  } else toast(error.message, true);
}

document.addEventListener('change', async (e) => {
  const el = e.target;
  if (el.dataset.toggle) {
    el.disabled = true;
    try {
      await toggle(el.dataset.toggle, el.checked);
    } catch (error) {
      el.checked = !el.checked;
      el.disabled = false;
      report(error);
    }
  } else if (el.dataset.filter) {
    ui[el.dataset.filter] = el.value;
    if (el.dataset.filter === 'course') layout();
    else render();
    document.querySelector('[data-filter="' + el.dataset.filter + '"]')?.focus();
  } else if (el.id === 'practice-course') {
    ui.practiceCourse = el.value;
    ui.document = '';
    $('#practice-doc').innerHTML = documentOptions();
  } else if (el.id === 'practice-doc') ui.document = el.value;
  else if (el.name === 'mode' && el.checked) ui.mode = el.value;
  else if (el.id === 'study-mode') {
    current.session.mode = el.value;
    study(current.session, current.index);
  }
});
document.addEventListener('input', (e) => {
  if (e.target.form?.id === 'practice-form') e.target.form.querySelector('.form-error').textContent = '';
  if (e.target.id === 'task-search') {
    ui.search = e.target.value;
    $('#task-list').innerHTML = filteredTasks();
  }
});
window.addEventListener('popstate', () => {
  if (db.profile) go(route());
});
window.matchMedia('(max-width:1090px)').addEventListener('change', () => nav());
window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !dialog.open) nav();
  if (!dialog.open && db.profile && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    searchDialog();
  }
});
dialog.addEventListener('click', (e) => {
  if (e.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom)
    dialog.close();
});

async function toggleTheme(_id, trigger) {
  const root = document.documentElement;
  const previous = root.dataset.theme;
  const theme = previous === 'dark' ? 'light' : 'dark';
  root.dataset.theme = theme;
  themeButton();
  trigger.disabled = true;
  try {
    await api('theme', 'PUT', { theme });
    db.profile.theme = theme;
    try {
      localStorage.setItem('studyflow.theme', theme);
    } catch {}
  } catch (error) {
    root.dataset.theme = previous;
    themeButton();
    throw error;
  } finally {
    trigger.disabled = false;
  }
}
window.addEventListener('storage', (e) => {
  if (e.key === 'studyflow.theme' && ['dark', 'light'].includes(e.newValue)) {
    document.documentElement.dataset.theme = e.newValue;
    themeButton();
  }
});

const attempts = assessmentControls({ api, modal, dialog });
const actions = {
  ...attempts.actions,
  ...coachActions({ modal, api, refresh, dialog, toast }),
  ...profileActions({ modal, api, refresh, render, dialog, toast, settings, go }),
  'learn-tab': (id) => go('practice', { studyTab: id }),
  'open-guide': async (id) => showGuide(await api('guides/' + id), modal),
  'guide-download': (id, trigger) =>
    downloadPdf('guides/' + id + '/pdf', trigger, $('.guide .download-status')),
  'delete-guide': (id) =>
    confirmDelete(
      'Delete this explanation?',
      'Your source material will stay in the library.',
      'guides',
      id,
    ),
  'delete-attempt': (id) =>
    confirmDelete(
      'Delete this session?',
      'All saved answers and results for this session will be removed.',
      'attempts',
      id,
    ),
  'upload-syllabus': () => uploadForm('', 'syllabus'),
  'rename-doc': renameForm,
  'replace-doc': (id) => uploadForm('', 'material', id),
  'guide-doc': (id) =>
    go('practice', {
      studyTab: 'guide',
      document: id,
      practiceCourse: db.documents.find((d) => d._id === id).course,
    }),

  theme: toggleTheme,
  'desktop-test': async (_id, trigger) => {
    trigger.disabled = true;
    const label = $('#test-result');
    label.textContent = 'Requesting a test…';
    try {
      await api('desktop/test', 'POST', {});
      label.textContent = 'Test queued. Look for a desktop alert in a few seconds.';
    } catch (error) {
      label.textContent = error.message;
    } finally {
      setTimeout(() => (trigger.disabled = false), 5500);
    }
  },
  'prof-new': () => {
    beginChat();
    render();
  },
  'prof-history': () => showHistory(api, modal),
  'prof-open': (id) => reopen(id, api, dialog),
  'prof-remove': (id) => confirmChat(id, modal),
  'prof-delete': (id) => removeChat(id, api, modal),
  'prof-send': sendChat,
  'focus-quiz': (id) => {
    const topic = db.insights[+id];
    const doc = db.documents.find((d) => topic?.documents.includes(d._id));
    if (!doc) return toast('That document is no longer available.');
    go('practice', { studyTab: 'quiz', document: doc._id, practiceCourse: doc.course });
    const form = $('#learning-form');
    form.elements.topic.value = topic.topic.slice(0, 80);
    form.elements.revision.checked = true;
    form.elements.topic.focus();
  },
  'revise-mistakes': () => {
    beginChat({ draft: 'Review my previous mistakes with me.' });
    go('professor');
    return sendChat();
  },
  'prof-prompt': (id) => choosePrompt(id),
  'prof-doc': (id) => {
    beginChat({ document: id, course: db.documents.find((d) => d._id === id)?.course });
    go('professor');
  },
  'prof-question': () => {
    const doc = current.session.items[current.index].document;
    beginChat({
      document: doc,
      course: db.documents.find((d) => d._id === doc)?.course,
      practice: current.session._id,
      index: current.index,
      prompt: current.session.items[current.index].prompt,
      draft: 'Give me one hint for this question without revealing the answer.',
    });
    go('professor');
  },
  'prof-plan': () => go('planner'),
  'prof-generate': async (id, trigger) => {
    const doc = db.documents.find((d) => d._id === id);
    if (!doc) throw new Error('This document is no longer available.');
    const mode = trigger.dataset.mode;
    const original = trigger.innerHTML;
    trigger.disabled = true;
    trigger.textContent = 'Preparing practice…';
    try {
      const session = await api('practice', 'POST', {
        course: doc.course,
        document: id,
        mode,
        topic: '',
      });
      await refresh();
      if (trigger.isConnected) study(session);
      else toast('Your set is ready in Recent practice.');
    } finally {
      trigger.innerHTML = original;
      trigger.disabled = false;
    }
  },
  retry: init,
  close: () => dialog.close(),
  'open-nav': () => nav(true),
  'close-nav': () => nav(),
  settings,
  search: searchDialog,
  alerts: remindersDialog,
  'add-task': () => (ui.page === 'planner' ? sessionForm() : taskForm()),
  'plan-task': () => sessionForm(),
  'edit-session': (id) => sessionForm(id),
  'delete-session': (id) =>
    confirmDelete(
      'Delete study session?',
      'This removes only this session from the planner.',
      'sessions',
      id,
    ),
  'complete-session': async (id) => {
    await api('sessions/' + id, 'PATCH', { done: true });
    await refresh();
    render();
    toast('Study session complete');
  },
  'edit-task': (id) => taskForm(id),
  'delete-task': (id) =>
    confirmDelete('Delete task?', 'This will remove the task from your planner.', 'tasks', id),
  'add-course': () => courseForm(),
  'edit-course': (id) => courseForm(id),
  'delete-course': confirmCourse,
  'dismiss-urgent': dismissUrgent,
  'enable-notifications': requestPermission,
  'show-items': (id, trigger) => {
    const list = $('#pdf-items');
    list.hidden = !list.hidden;
    trigger.setAttribute('aria-expanded', String(!list.hidden));
  },
  'download-set': async (id, trigger) => {
    if ((await downloadSet(id, trigger)) && !dialog.open) toast('PDF ready. Check your downloads.');
  },
  'clear-demo': () =>
    confirmDelete(
      'Remove sample data?',
      'This permanently deletes the original example tasks (including any edits), sample notes, practice sets, guides and exams using those notes, and empty sample courses. Your own tasks and uploads stay in place.',
      'demo',
      'examples',
    ),
  'course-tasks': (id) => go('tasks', { course: id }),
  'course-docs': (id) => go('documents', { docCourse: id }),
  metric: (id) => (id === 'planner' ? go('planner') : go('tasks', { filter: id })),
  reset: () => go('tasks'),
  day: (id) => {
    ui.day = id;
    render();
  },
  'prev-week': () => {
    ui.day = shift(ui.day, -7);
    render();
  },
  'next-week': () => {
    ui.day = shift(ui.day, 7);
    render();
  },
  today: () => {
    ui.day = today();
    render();
  },
  complete: (id) => toggle(id, true),
  upload: () => uploadForm(ui.page === 'practice' ? ui.practiceCourse || db.documents[0]?.course : ''),
  review,
  read: async (id, el) => readDocument(await api('documents/' + id), Number(el.dataset.page) || 1),
  'delete-doc': (id) =>
    confirmDelete(
      'Remove file?',
      'Removing “' +
        esc(
          db.documents.find((d) => d._id === id).title || db.documents.find((d) => d._id === id).name,
        ) +
        '” will delete its saved file, text, practice sets, guides and exam results. Saved tasks keep their source excerpts.',
      'documents',
      id,
    ),
  'practice-doc': (id) =>
    go('practice', {
      studyTab: 'sets',
      document: id,
      practiceCourse: db.documents.find((d) => d._id === id).course,
      topic: '',
    }),
  'delete-set': (id) =>
    confirmDelete(
      'Delete practice set?',
      'The source documents will stay in your library.',
      'practice',
      id,
    ),
  session: async (id) => study(await api('practice/' + id)),
  hint: () => study(current.session, current.index, current.step + 1),
  answer: () => study(current.session, current.index, 3),
  next: () => study(current.session, current.index + 1),
  prev: () => study(current.session, current.index - 1),
};
document.addEventListener('click', async (e) => {
  if (!db.profile) return;
  const link = e.target.closest('a[href^="#"]');
  if (link && Object.hasOwn(pages, link.hash.slice(1))) {
    e.preventDefault();
    go(link.hash.slice(1));
    return;
  }
  const target = e.target.closest('[data-action]');
  if (!target) return;
  const { action, id } = target.dataset;
  if ($('#side').contains(target)) nav();
  try {
    target.setAttribute('aria-busy', 'true');
    await actions[action](id, target);
  } catch (error) {
    report(error);
  } finally {
    target.removeAttribute('aria-busy');
  }
});

const values = (el) =>
  Object.fromEntries([...el.querySelectorAll('input[name],select[name]')].map((f) => [f.name, f.value]));
function taskValues(data) {
  return {
    ...data,
    ...(data.minutes !== undefined ? { minutes: Number(data.minutes) } : {}),
    reminder: Number(data.reminder),
    done: data.done === 'on',
  };
}
async function save(form) {
  const payload = new FormData(form);
  const data = Object.fromEntries(payload);
  const { id, resume, url } = form.dataset;
  const editing = !!id;
  let message = 'Changes saved';
  switch (form.id) {
    case 'session-form':
      await api(editing ? 'sessions/' + id : 'sessions', editing ? 'PUT' : 'POST', {
        ...data,
        minutes: Number(data.minutes),
      });
      ui.day = data.planned;
      message = editing ? 'Study session updated' : 'Study session scheduled';
      break;
    case 'task-form':
      const task = await api(
        editing ? 'tasks/' + id : 'tasks',
        editing ? 'PUT' : 'POST',
        taskValues(data),
      );
      message = editing ? 'Task updated' : 'Task added';
      if (!editing && ui.page === 'tasks') {
        resetTasks();
        ui.sort = 'recent';
      }
      if (ui.page === 'planner' && data.done !== 'on') {
        await refresh();
        const schedule = plan(db.tasks, db.profile, db.sessions);
        const day = Object.keys(schedule).find((d) =>
          schedule[d].some((b) => b.task._id === (id || task.id)),
        );
        go('planner', { day: day || today() });
        toast(message);
        return;
      }
      break;
    case 'settings-form':
      await api('profile', 'PUT', {
        ...data,
        dailyMinutes: +data.dailyMinutes,
        defaultReminder: +data.defaultReminder,
        reminders: data.reminders === 'on',
        desktop: data.desktop === 'on',
      });
      break;
    case 'course-form': {
      const result = await api(editing ? 'courses/' + id : 'courses', editing ? 'PUT' : 'POST', data);
      await refresh();
      layout();
      dialog.close();
      if (resume === 'add-task') taskForm('', '', result.id);
      if (resume === 'plan-task') sessionForm('', result.id);
      if (resume === 'upload') uploadForm(result.id);
      if (resume === 'upload-syllabus') uploadForm(result.id, 'syllabus');
      toast(editing ? 'Course updated' : 'Course added');
      return;
    }
    case 'confirm-form': {
      const removal = db.courses.find((c) => c._id === form.dataset.course);
      await api(url.slice(5), 'DELETE', removal ? { confirm: removal.name } : undefined);
      message = removal ? 'Removed “' + removal.name + '” and its related data.' : 'Deleted';
      break;
    }
    case 'rename-form':
      await api('documents/' + id, 'PATCH', data);
      message = 'File renamed';
      break;
    case 'upload-form': {
      if (data.file.size > db.uploadLimit) return tooLarge(form);
      const result = await api(
        editing ? 'documents/' + id : 'documents',
        editing ? 'PUT' : 'POST',
        payload,
      );
      await refresh();
      if (form.isConnected && dialog.open) {
        go('documents', { docCourse: data.course });
        if (db.documents.find((d) => d._id === result.id)?.suggestions.length) review(result.id);
      } else if (ui.page === 'documents') render();
      toast(editing ? 'File replaced' : 'Upload ready');
      return;
    }
    case 'review-form': {
      const tasks = [...form.querySelectorAll('fieldset:not(:disabled)')].map((group) => ({
        ...taskValues(values(group)),
        index: Number(group.dataset.index),
      }));
      if (!tasks.length) throw new Error('Select the suggestions you want to save.');
      const result = await api('documents/' + id + '/review', 'POST', { tasks });
      await refresh();
      const schedule = plan(db.tasks, db.profile, db.sessions);
      const day = Object.keys(schedule)
        .sort()
        .find((d) =>
          schedule[d].some(
            ({ task }) =>
              task.source?.document === id && tasks.some((row) => row.index === task.source.index),
          ),
        );
      go('planner', { day: day || today() });
      toast(result.saved + ' task' + (result.saved === 1 ? '' : 's') + ' added to your plan');
      return;
    }
    case 'learning-form': {
      const kind = form.dataset.kind;
      const guide = kind === 'guide';
      const settings = {
        kind,
        documents: payload.getAll('documents'),
        course: data.course || '',
        topic: data.topic,
      };
      if (!settings.documents.length) throw new Error('Choose at least one document.');
      if (!guide)
        Object.assign(settings, {
          types: payload.getAll('types'),
          difficulty: data.difficulty,
          revision: !!data.revision,
        });
      if (!guide) settings.count = numberChoice(data, 'count');
      if (kind === 'exam') settings.minutes = numberChoice(data, 'minutes');
      const row = await api(guide ? 'guides' : 'attempts', 'POST', settings);
      await refresh();
      if (form.isConnected && !dialog.open) {
        render();
        if (guide) showGuide(row, modal);
        else attempts.open(row);
      } else {
        if (ui.page === 'practice' && ui.studyTab === kind) render();
        toast('Ready in Practice.');
      }
      return;
    }
    case 'practice-form': {
      data.count = numberChoice(data, 'count');
      data.types = payload.getAll('types');
      data.revision = !!data.revision;
      data.formats = payload.getAll('mode');
      data.mode = data.formats.includes(ui.mode) ? ui.mode : data.formats[0];
      Object.assign(ui, {
        practiceCourse: data.course,
        document: data.document,
        topic: data.topic,
        mode: data.mode,
      });
      const session = await api('practice', 'POST', data);
      await refresh();
      if (form.isConnected && !dialog.open) {
        render();
        study(session);
      } else {
        if (ui.page === 'practice') render();
        toast('Your set is ready in Recent practice.');
      }
      return;
    }
    default:
      return;
  }
  await refresh();
  dialog.close();
  layout();
  toast(message);
}
document.addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.target;
  const submit = form.querySelector('button[type="submit"],button:not([type])');
  if (!submit || submit.disabled) return;
  const label = submit.innerHTML;
  form.querySelector('.form-error').textContent = '';
  submit.disabled = true;
  submit.textContent =
    form.id === 'upload-form'
      ? 'Extracting text…'
      : form.id === 'learning-form'
        ? 'Preparing with local AI…'
        : form.id === 'practice-form'
          ? db.professor.provider === 'local'
            ? 'Preparing practice with local AI…'
            : 'Preparing exercises from text…'
          : form.dataset.course
            ? 'Removing…'
            : 'Working…';
  form.setAttribute('aria-busy', 'true');
  let elapsed;
  if (['learning-form', 'practice-form'].includes(form.id)) {
    const note = document.createElement('small');
    note.className = 'generation-note';
    const start = Date.now();
    const update = () => {
      const seconds = Math.floor((Date.now() - start) / 1000);
      const clock = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
      note.textContent =
        clock + ' elapsed · Checking against your notes. Larger sets can take several minutes.';
    };
    submit.after(note);
    update();
    elapsed = setInterval(update, 1000);
  }
  const fields = ['practice-form', 'learning-form', 'upload-form'].includes(form.id)
    ? [...form.querySelectorAll('input:enabled,select:enabled')]
    : [];
  try {
    const pending = save(form);
    fields.forEach((el) => (el.disabled = true));
    await pending;
  } catch (error) {
    report(error, form.isConnected ? form : null);
  } finally {
    clearInterval(elapsed);
    form.querySelector('.generation-note')?.remove();
    fields.forEach((el) => (el.disabled = false));
    submit.innerHTML = label;
    form.removeAttribute('aria-busy');
    submit.disabled = false;
  }
});

let previous = [],
  lastDay = today();
function tick() {
  if (!db.profile || dialog.open) return;
  const items = alerts(db);
  if (items.some((t) => !previous.includes(t._id) && !late(t)))
    toast('A deadline is approaching. Check your reminders.');
  previous = items.map((t) => t._id);
  updateBell();
  if (lastDay !== today()) {
    lastDay = today();
    ui.day = lastDay;
  }
  if (['dashboard', 'planner'].includes(ui.page) && !$('#content').contains(document.activeElement))
    render();
}
setInterval(tick, 30000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) tick();
});
init();
