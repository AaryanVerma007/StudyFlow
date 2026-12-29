import { variety } from './account.js';
import { $, ui, db, esc, btn, button, empty, icon, course, courseOptions } from './views.js';
import { label, unit, group } from './library.js';
import { selectionBar, setupSelection } from './multiselect.js';

const modes = {
  sets: ['layers', 'Study sets'],
  quiz: ['circle-question-mark', 'Question practice', 'Start practice', 'Practice history'],
  exam: ['timer', 'Exam Prep', 'Prepare exam', 'Mock exams'],
  guide: ['book-open-text', 'Explanations', 'Generate explanation', 'Saved explanations'],
};

export function learnTabs() {
  return `<nav class="learn-tabs" aria-label="Practice modes">${Object.entries(modes)
    .map(
      ([id, [ico, text]]) =>
        `<button type="button" data-action="learn-tab" data-id="${id}" aria-current="${ui.studyTab === id}">${icon(ico, 18)}${text}</button>`,
    )
    .join('')}</nav>`;
}

export function quantity(name = 'count') {
  const duration = name === 'minutes';
  const max = duration ? 240 : 50;
  const values = duration ? [10, 30, 90] : [10, 20, 30];
  const title = duration
    ? 'Exam duration'
    : ui.studyTab === 'sets'
      ? 'Questions or flashcards'
      : 'Questions';
  return `<div class="quantity"><label>${title}
      <select name="${name}" data-quantity>${values.map((v) => `<option value="${v}">${v}${duration ? ' minutes' : ''}</option>`).join('')}
      <option value="custom">${duration ? 'Custom duration' : 'Custom number'}</option></select></label>
    <label hidden>${duration ? 'Minutes' : 'Number'} (1–${max})
      <input type="number" name="${name}Custom" inputmode="numeric" required disabled min="1" max="${max}" step="1" placeholder="1–${max}"></label></div>`;
}
export function numberChoice(data, key) {
  const value = Number(data[key] === 'custom' ? data[key + 'Custom'] : data[key]);
  const max = key === 'minutes' ? 240 : 50;
  if (!Number.isInteger(value) || value < 1 || value > max)
    throw new Error('Enter a whole number from 1 to ' + max + '.');
  return value;
}
function sources(cid) {
  const exam = ui.studyTab === 'exam';
  const docs = db.documents.filter((d) => exam || d.course === cid);
  if (!docs.length)
    return empty(
      'files',
      'No material yet',
      'Add notes in Documents to get started.',
      btn('upload', 'Upload study material', 'upload', 'secondary small'),
    );
  const groups = group(docs, (d) => d.course);
  return `<legend>${exam ? 'Choose documents across courses' : 'Choose units or individual documents'}</legend>
    ${selectionBar()}<div class="source-picker">${groups
      .map(
        ([id, items]) =>
          (exam ? `<h3>${esc(course(id).name)}</h3>` : '') +
          group(items, unit)
            .map(
              ([name, files]) => `<div class="source-group">
      <label class="tick"><input type="checkbox" data-unit>${esc(name)} <small>· ${files.length}</small></label>
      ${files
        .map(
          (
            d,
          ) => `<label class="tick source-choice"><input type="checkbox" name="documents" value="${d._id}" ${!exam && ui.document === d._id ? 'checked' : ''}>
        <span>${esc(label(d))}${label(d) !== d.name ? `<small>${esc(d.name)}</small>` : ''}</span></label>`,
        )
        .join('')}
      </div>`,
            )
            .join(''),
      )
      .join('')}</div>`;
}

export function historyRows(kind) {
  const guide = kind === 'guide';
  const rows = guide ? db.guides : db.attempts.filter((r) => r.kind === kind);
  return (
    rows
      .map((r) => {
        const date = new Date(r.created).toLocaleString(undefined, {
          month: 'short',
          day: 'numeric',
          hour: 'numeric',
          minute: '2-digit',
        });
        let detail = guide
          ? r.courseName
          : r.status === 'finished'
            ? 'Score ' + r.score + '/' + r.count
            : (r.status === 'ready'
                ? 'Ready'
                : r.ends && Date.now() >= r.ends * 1000
                  ? 'View result'
                  : 'Resume') +
              ' · ' +
              r.count +
              ' questions';
        if (r.minutes) detail += ' · ' + r.minutes + ' min';
        return `<div class="history"><button type="button" class="list-link" data-action="${guide ? 'open-guide' : 'open-attempt'}" data-id="${r._id}">
      ${icon(modes[kind][0])}<span>${esc(r.title)}<small>${esc(detail)}</small><small>${esc(date)}</small></span></button>
      ${button(guide ? 'delete-guide' : 'delete-attempt', 'trash-2', 'Delete ' + r.title, r._id)}</div>`;
      })
      .join('') ||
    empty(
      modes[kind][0],
      'Nothing saved yet',
      'Your ' + (guide ? 'revision guides' : 'sessions and results') + ' will appear here.',
    )
  );
}
export function learningView(kind) {
  const [ico, title, action, history] = modes[kind];
  const exam = kind === 'exam',
    guide = kind === 'guide';
  const cid = ui.practiceCourse || db.documents[0]?.course || db.courses[0]?._id || '';
  const body = exam
    ? 'Select files from any course. The timer begins when you start the prepared exam.'
    : guide
      ? 'Explore key concepts with source excerpts, self-checks and a printable PDF.'
      : 'Answer one question at a time, get feedback and revisit your mistakes.';
  return `<div class="planner-grid learning-grid">
    <form id="learning-form" class="card pad stack" data-kind="${kind}">
      <div><h2>${title}</h2><p>${body}</p></div>
      ${exam ? '' : `<label>Course<select required name="course">${courseOptions(cid)}</select></label>`}
      <fieldset id="sources">${sources(cid)}</fieldset>
      <label>Topic (optional)<input name="topic" maxlength="80" placeholder="Focus on a concept in your notes"></label>
      ${guide ? '' : exam ? `<div class="field-pair">${quantity()}${quantity('minutes')}</div>` : quantity()}
      ${guide ? '' : variety()}
      ${db.professor.provider !== 'local' ? '<div class="warning">Local AI is unavailable. Run Setup Free AI.bat and enable local mode. Saved work remains available.</div>' : ''}
      <div class="form-error" role="alert"></div>
      <button class="btn primary" type="submit" aria-live="polite">${icon(ico, 18)}${action}</button>
    </form>
    <section class="card pad"><h2>${history}</h2>
      ${
        !guide && db.insights?.length
          ? `<div class="insights"><h3>Learning progress</h3>${db.insights
              .slice(0, 4)
              .map(
                (r, i) =>
                  `<div><button type="button" class="link" data-action="focus-quiz" data-id="${i}" title="Practise this topic">${esc(r.topic)} ${icon('arrow-up-right', 14)}</button><small>${r.right}/${r.total} · ${esc(r.status)}</small></div>`,
              )
              .join(
                '',
              )}${btn('revise-mistakes', 'Revisit mistakes with Professor', 'rotate-ccw', 'soft small')}</div>`
          : ''
      }<div id="learn-history">${historyRows(kind)}</div></section></div>`;
}

function wireSources(form) {
  const host = form.querySelector('#sources');
  const submit = form.querySelector('[type=submit]');
  const groups = [...host.querySelectorAll('.source-group')].map((group) => {
    const checkbox = group.querySelector('[data-unit]');
    const rows = [...group.querySelectorAll('[name=documents]')];
    checkbox.onchange = () => {
      rows.forEach((row) => (row.checked = checkbox.checked));
      rows[0].dispatchEvent(new Event('change'));
    };
    return { checkbox, rows };
  });
  submit.disabled = true;
  setupSelection(host, '[name=documents]', (checked) => {
    submit.disabled = !checked.length;
    for (const { checkbox, rows } of groups) {
      checkbox.checked = rows.every((row) => row.checked);
      checkbox.indeterminate = !checkbox.checked && rows.some((row) => row.checked);
    }
  });
}

export function setupLearning() {
  for (const select of document.querySelectorAll('[data-quantity]')) {
    const custom = select.closest('.quantity').querySelector('input');
    select.onchange = () => {
      custom.disabled = custom.parentElement.hidden = select.value !== 'custom';
      if (!custom.disabled) custom.focus();
    };
    custom.oninput = () => {
      custom.setCustomValidity('');
      if (!custom.validity.valid)
        custom.setCustomValidity('Enter a whole number from 1 to ' + custom.max + '.');
    };
  }
  const form = $('#learning-form');
  if (!form) return;
  form.oninput = () => (form.querySelector('.form-error').textContent = '');
  wireSources(form);
  if (form.elements.course)
    form.elements.course.onchange = (e) => {
      ui.practiceCourse = e.target.value;
      ui.document = '';
      $('#sources').innerHTML = sources(ui.practiceCourse);
      wireSources(form);
    };
}

export function sourceLink(item) {
  return `<button type="button" class="link" data-action="read" data-id="${item.document}" data-page="${item.page}">
    ${icon('file-text', 16)}${esc([item.courseName, item.unit, item.filename].filter(Boolean).join(' · '))} · p. ${item.page}</button>`;
}
function highlight(body, term) {
  const safe = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return body
    .split(new RegExp('(' + safe + ')', 'gi'))
    .map((part, i) => (i % 2 ? '<mark>' + esc(part) + '</mark>' : esc(part)))
    .join('');
}
export function showGuide(guide, modal) {
  modal(
    'Explanation',
    `<div class="learning-panel guide stack">
    <div class="guide-head"><small>${esc(guide.courseName)}</small><h2>${esc(guide.title)}</h2>
    <p>${esc(guide.sources.join(' · '))}</p></div>
    ${btn('guide-download', 'Download Explanation PDF', 'download', 'primary', guide._id)}
    <div role="status" class="download-status"></div>
    <small>Generated by local AI. Check the source excerpts as you revise.</small>
    ${guide.notice ? `<div class="warning">${esc(guide.notice)}</div>` : ''}
    ${guide.sections
      .map(
        (item, index) => `<article>
      <h3>${index + 1}. <mark>${esc(item.term)}</mark></h3>
      <p>${highlight(item.explanation, item.term)}</p>
      ${item.example ? `<p><strong>Example</strong> · ${esc(item.example)}</p>` : ''}
      ${item.recall ? `<div class="self-check"><strong>Check your understanding</strong><p>${esc(item.recall)}</p></div>` : ''}
      <details><summary>Source excerpt ${item.unit ? '· ' + esc(item.unit) : ''}</summary>
        <p>${esc(item.excerpt)}</p>${sourceLink(item)}</details></article>`,
      )
      .join('')}
    <div class="form-error" role="alert"></div></div>`,
    true,
  );
}
