import { ampm, fmt, dueAt } from './model.js';
import { btn, button, icon, esc, db as appState } from './views.js';

// The deadline is the beginning of an explicitly entered minute. A date-only
// assignment stays valid through the end of that local calendar day.
export function dueSoon(tasks, now = Date.now()) {
  return tasks
    .flatMap((task) => {
      if (task.done || task.reminder === -1 || !task.due) return [];
      const due = dueAt(task).getTime();
      if (!(due > now && due - now < 600000)) return [];
      const when = fmt(task.due) + ' at ' + ampm(task.time || '23:59');
      return [{ id: task._id, key: task._id + '/' + due, title: task.title, due, when }];
    })
    .sort((a, b) => a.due - b.due);
}

const permission = () => {
  try {
    return window.Notification?.permission ?? 'unavailable';
  } catch {
    return 'unavailable';
  }
};
export function permissionControl() {
  const state = permission();
  if (state === 'default')
    return btn('enable-notifications', 'Enable browser notifications', 'bell', 'secondary small');
  const message =
    state === 'granted'
      ? 'Browser notifications allowed.'
      : state === 'denied'
        ? 'Browser notifications are blocked. Alerts will appear in StudyFlow.'
        : 'Browser notifications are unavailable. Alerts will appear in StudyFlow.';
  return '<p>' + message + '</p>';
}
export async function requestPermission() {
  let failed = false;
  try {
    if (permission() === 'default') await Notification.requestPermission();
  } catch {
    failed = true;
  }
  const control = document.querySelector('#permission');
  if (control)
    control.innerHTML = failed ? '<p>Alerts will appear in StudyFlow.</p>' : permissionControl();
}

let storeKey = 'studyflow.urgent.v1';
const fallback = {};
const visible = new Map();
let context,
  alarm,
  active = [],
  lastView = '',
  revision = 0,
  scheduledCheck;
let fetchTasks;
let desktopActive = false;
// Do not require storage access. Keep a per-tab record if the browser blocks storage.
function history() {
  try {
    return JSON.parse(localStorage.getItem(storeKey) || '{}');
  } catch {
    return fallback;
  }
}
function writeHistory(records) {
  Object.assign(fallback, records);
  try {
    localStorage.setItem(storeKey, JSON.stringify(records));
  } catch {}
}
function unlock() {
  if (!active.length && !navigator.userActivation?.hasBeenActive) return;
  try {
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) return;
    context ??= new Audio();
    if (context.state === 'suspended')
      context
        .resume()
        .then(deliver)
        .catch(() => {});
    else if (active.length) deliver();
  } catch {
    /* The visible alert works even when audio is unavailable. */
  }
}
function beep() {
  if (context?.state !== 'running') return false;
  try {
    const osc = context.createOscillator(),
      gain = context.createGain(),
      start = context.currentTime;
    osc.frequency.value = 790;
    gain.gain.setValueAtTime(0, start);
    gain.gain.linearRampToValueAtTime(0.12, start + 0.016);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.31);
    osc.connect(gain).connect(context.destination);
    osc.start(start);
    osc.stop(start + 0.32);
    return true;
  } catch {
    return false;
  }
}
function notify(item) {
  if (permission() !== 'granted') return;
  try {
    const notification = new Notification('Due in less than 10 minutes', {
      body: item.title + ' · Due ' + item.when,
      tag: 'studyflow-' + item.key,
      icon: '/static/logo.svg',
      silent: true,
    });
    notification.onclick = () => {
      window.focus();
      notification.close();
    };
    visible.set(item.key, notification);
  } catch {
    /* Some mobile browsers only support service worker notifications. */
  }
}
function display(entries) {
  const now = Date.now();
  const open = entries.filter((item) => item.due > now);
  for (const [key, notification] of visible) {
    if (!open.some((item) => item.key === key)) {
      notification.close();
      visible.delete(key);
    }
  }
  const signature = JSON.stringify(open);
  if (signature === lastView) return;
  lastView = signature;
  alarm.hidden = !open.length;
  alarm.innerHTML = open
    .map(
      (item) => `<div class="due-warning">
    ${icon('bell-ring', 21)}<div><b>Due in less than 10 minutes</b>
    <p>${esc(item.title)} · Due ${esc(item.when)}</p></div>
    ${button('dismiss-urgent', 'x', 'Dismiss reminder for ' + item.title, item.id)}</div>`,
    )
    .join('');
  attachAlarm();
}
function attachAlarm() {
  const host = document.querySelector('dialog[open]') || document.body;
  if (alarm.parentElement !== host) host.prepend(alarm);
}
function sendOnce() {
  const now = Date.now(),
    records = history();
  let changed = false;
  for (const [key, value] of Object.entries(records)) {
    if (value.due <= now) {
      delete records[key];
      changed = true;
    }
  }
  const pending = active.filter(
    (item) => item.due > now && item.due - now < 600000 && !records[item.key]?.dismissed,
  );
  display(pending);
  const needsSound = [];
  for (const item of pending) {
    if (!records[item.key]) {
      if (!desktopActive) notify(item);
      records[item.key] = { due: item.due };
      changed = true;
    }
    if (!records[item.key].played) needsSound.push(item);
  }
  // Simultaneous deadlines get one beep and a separate message for every task.
  if (needsSound.length && (desktopActive || beep())) {
    needsSound.forEach((item) => {
      records[item.key].played = true;
    });
    changed = true;
  }
  if (changed) writeHistory(records);
}
function deliver() {
  if (!alarm) return;
  if (navigator.locks?.request) navigator.locks.request(storeKey, sendOnce).catch(sendOnce);
  else sendOnce();
}
export function dismissUrgent(id) {
  const task = active.find((item) => item.id === id);
  if (!task) return;
  const records = history();
  records[task.key] = { due: task.due, dismissed: true };
  writeHistory(records);
  deliver();
}

function evaluate(tasks) {
  clearTimeout(scheduledCheck);
  active = dueSoon(tasks);
  deliver();
  // Recheck at both edges of the window, even when a form or practice dialog is open.
  const now = Date.now();
  let wait = 15000;
  for (const task of tasks) {
    if (!task.due || task.done || task.reminder === -1) continue;
    const due = dueAt(task).getTime();
    for (const boundary of [due - 600000 + 1, due]) {
      if (boundary > now) wait = Math.min(wait, boundary - now);
    }
  }
  scheduledCheck = setTimeout(check, wait);
}
async function check() {
  const number = ++revision;
  deliver(); // retire expired messages even if the connection drops
  try {
    const response = await fetchTasks();
    if (number === revision) {
      appState.desktopOnline = response.desktopOnline;
      desktopActive = response.desktopActive;
      evaluate(response.tasks);
    }
  } catch {
    if (number === revision) scheduledCheck = setTimeout(check, 10000);
  }
}
export function tasksChanged(db) {
  desktopActive = db.desktopOnline && db.profile.desktop !== false;
  revision++;
  if (alarm) evaluate(db.profile.reminders ? db.tasks : []);
}
export function startReminders(api, db) {
  storeKey += '.' + db.profile._id;
  if (alarm) return;
  fetchTasks = () => api('reminders');
  alarm = document.createElement('div');
  alarm.id = 'urgent-alerts';
  alarm.setAttribute('role', 'alert');
  alarm.hidden = true;
  attachAlarm();
  new MutationObserver(attachAlarm).observe(document.querySelector('#dialog'), {
    childList: true,
    attributes: true,
    attributeFilter: ['open'],
  });
  for (const event of ['click', 'keydown']) document.addEventListener(event, unlock, { capture: true });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) check();
  });
  window.addEventListener('storage', (e) => {
    if (e.key === storeKey) deliver();
  });
  tasksChanged(db);
}
