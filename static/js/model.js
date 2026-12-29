// Calendar arithmetic always uses local dates, including across daylight-saving changes.
export const pad = (n) => String(n).padStart(2, '0');
export const key = (date) =>
  [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-');
export const today = () => key(new Date());
export const asDate = (day) => new Date(day + 'T12:00:00');
export function shift(day, offset) {
  const date = asDate(day);
  date.setDate(date.getDate() + offset);
  return key(date);
}
export const fmt = (day, options = { month: 'short', day: 'numeric' }) =>
  asDate(day).toLocaleDateString('en-US', options);
export function week(day) {
  const start = shift(day, -(asDate(day).getDay() + 6) % 7);
  return Array.from({ length: 7 }, (_, i) => shift(start, i));
}
export const duration = (n) =>
  n < 60 ? n + ' min' : Math.floor(n / 60) + 'h' + (n % 60 ? ' ' + (n % 60) + 'm' : '');
export function ampm(time) {
  const [hour, min] = time.split(':').map(Number);
  return (hour % 12 || 12) + ':' + pad(min) + (hour >= 12 ? ' PM' : ' AM');
}
export const dueAt = (task) =>
  task.due ? new Date(task.due + 'T' + (task.time ? task.time + ':00' : '23:59:59.999')) : null;
export const late = (t) => !t.done && t.due && dueAt(t) < new Date();
export const relative = (day) =>
  !day
    ? 'No date'
    : day === today()
      ? 'Today'
      : day === shift(today(), 1)
        ? 'Tomorrow'
        : day === shift(today(), -1)
          ? 'Yesterday'
          : fmt(day, {
              month: 'short',
              day: 'numeric',
              year: day.slice(0, 4) === today().slice(0, 4) ? undefined : 'numeric',
            });
export const status = {
  all: () => true,
  open: (t) => !t.done,
  today: (t) => !t.done && !late(t) && t.due === today(),
  upcoming: (t) => !t.done && t.due && !late(t),
  overdue: late,
  completed: (t) => t.done,
  undated: (t) => !t.done && !t.due,
};
export const rank = { high: 0, medium: 1, low: 2 };
export const byDue = (a, b) =>
  (a.due || 'z').localeCompare(b.due || 'z') ||
  (a.time || '23:59').localeCompare(b.time || '23:59') ||
  rank[a.priority] - rank[b.priority] ||
  a.title.localeCompare(b.title);
export const sorters = {
  due: (a, b) => a.done - b.done || byDue(a, b),
  priority: (a, b) => rank[a.priority] - rank[b.priority] || byDue(a, b),
  recent: (a, b) => b.created.localeCompare(a.created),
  duration: (a, b) => a.minutes - b.minutes,
  title: (a, b) => a.title.localeCompare(b.title),
};
export const reminders = {
  '-1': 'Off',
  0: 'On the due date',
  60: '1 hour before',
  180: '3 hours before',
  1440: '1 day before',
  2880: '2 days before',
  10080: '1 week before',
};
export function alerts(state) {
  if (!state.profile.reminders) return [];
  return state.tasks
    .filter(
      (t) =>
        !t.done &&
        t.due &&
        t.reminder >= 0 &&
        (t.reminder === 0 ? t.due <= today() : Date.now() >= dueAt(t) - t.reminder * 60000),
    )
    .sort(byDue);
}

// Keep a task in a single study block. Preserve explicit choices even on a busy day.
export function plan(tasks, profile, sessions = []) {
  const blocks = {};
  const load = (day) => (blocks[day] || []).reduce((n, t) => n + t.minutes, 0);
  const add = (day, t) => (blocks[day] ??= []).push(t);
  const pending = tasks.filter((t) => !t.done).sort(byDue);
  // Explicit sessions reserve time on their chosen day and never become assignments.
  for (const entry of sessions) {
    if (!entry.done) add(entry.planned, { ...entry, session: true });
  }
  for (const t of pending) if (t.planned) add(t.planned < today() ? today() : t.planned, t);
  let day = today();
  for (const task of pending) {
    if (task.planned) continue;
    while (load(day) && load(day) + task.minutes > profile.dailyMinutes) day = shift(day, 1);
    add(day, task);
  }
  const [h, m] = profile.start.split(':').map(Number);
  for (const [day, list] of Object.entries(blocks)) {
    let cursor = h * 60 + m;
    const fixed = list
      .filter((t) => t.session && t.start)
      .map((t) => {
        const [hour, minute] = t.start.split(':').map(Number);
        return { task: t, start: t.start, clock: hour * 60 + minute };
      })
      .sort((a, b) => a.clock - b.clock);
    const flexible = list
      .filter((t) => !t.session || !t.start)
      .sort((a, b) => (a.session || b.session ? Number(!!b.session) - Number(!!a.session) : byDue(a, b)))
      .map((t) => {
        for (const slot of fixed) {
          if (cursor < slot.clock + slot.task.minutes && cursor + t.minutes > slot.clock)
            cursor = slot.clock + slot.task.minutes;
        }
        const clock = cursor;
        const start = pad(Math.floor(cursor / 60) % 24) + ':' + pad(cursor % 60);
        const lateStart = cursor >= 1440;
        cursor += t.minutes;
        const [dh, dm] = (t.time || '23:59').split(':').map(Number);
        const conflict = t.due && (t.due < day || (t.due === day && cursor > dh * 60 + dm + 1));
        return { task: t, start, lateStart, conflict, clock };
      });
    blocks[day] = [...fixed, ...flexible].sort((a, b) => a.clock - b.clock);
  }
  return blocks;
}
