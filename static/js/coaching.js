import { $, db, esc, icon, btn, options, course } from './views.js';
import { selectionBar, setupSelection } from './multiselect.js';

function inline(text) {
  return esc(text)
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`\n]+)`/g, '<code>$1</code>');
}
export function markdown(text) {
  const lines = text.split('\n');
  const body = [];
  const cells = (line) =>
    line
      .trim()
      .replace(/^\||\|$/g, '')
      .split('|')
      .map((x) => x.trim())
      .slice(0, 12);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith('```')) {
      const code = [];
      while (++i < lines.length && !lines[i].startsWith('```')) code.push(lines[i]);
      body.push('<pre><code>' + esc(code.join('\n')) + '</code></pre>');
    } else if (line.includes('|') && /^\s*\|?[\s:|-]*---/.test(lines[i + 1] || '')) {
      const head = cells(line);
      i++;
      let rows = '';
      while (lines[i + 1]?.includes('|'))
        rows +=
          '<tr>' +
          cells(lines[++i])
            .map((x) => '<td>' + inline(x) + '</td>')
            .join('') +
          '</tr>';
      body.push(
        '<div class="table-wrap"><table><thead><tr>' +
          head.map((x) => '<th>' + inline(x) + '</th>').join('') +
          '</tr></thead><tbody>' +
          rows +
          '</tbody></table></div>',
      );
    } else if (/^#{1,5}\s/.test(line)) body.push('<h3>' + inline(line.replace(/^#+\s/, '')) + '</h3>');
    else if (/^[-*] /.test(line))
      body.push('<div class="markdown-bullet">• ' + inline(line.slice(2)) + '</div>');
    else body.push(inline(line));
  }
  return body.join('\n');
}
const resources = {
  cards: 'Flashcards',
  quiz: 'Practice questions',
  guide: 'Explanation guide',
  exam: '30-minute mock test',
};
const target = { cards: 'session', quiz: 'open-attempt', exam: 'open-attempt', guide: 'open-guide' };
export function evidence(list) {
  return (list || [])
    .map(
      (
        item,
      ) => `<details class="source-proof"><summary>${icon('file-text', 16)} <span>${esc([item.course, item.unit, item.label].filter(Boolean).join(' · '))}</span></summary>
    ${item.excerpt ? '<p>' + esc(item.excerpt) + '</p>' : ''}
    <button type="button" class="link" data-action="read" data-id="${esc(item.id)}" data-page="${esc(item.page)}">Open source ${icon('arrow-up-right', 15)}</button></details>`,
    )
    .join('');
}
function proposal(p, index) {
  const pending = p.status === 'pending';
  return `<section class="proposal"><div class="row-head"><strong>${esc(p.course ? course(p.course).name : 'Study plan')}</strong><small>${esc({ pending: 'Awaiting approval', approved: 'Saved', partial: 'Saved · some materials failed', rejected: 'Rejected', generating: 'Preparing…' }[p.status])}</small></div>
    ${p.topics.length ? '<p><b>Focus topics</b> · ' + p.topics.map(esc).join(' · ') + '</p>' : ''}
    <div class="proposal-rows">${p.rows.map((r) => `<div><strong>${esc(r.title)}</strong><small>${esc(r.planned ? [r.planned, r.start, r.minutes + ' min'].join(' · ') : [r.kind === 'priority' ? 'Change priority' : 'New task', r.priority, r.due, r.time].filter(Boolean).join(' · '))}</small></div>`).join('')}</div>
    ${pending && p.material.length ? '<p>' + p.material.map((v) => resources[v]).join(' · ') + '</p>' : ''}
    <div class="actions">${pending ? btn('review-plan', 'Review & approve', 'check', 'primary small', index) + btn('review-plan', 'Edit', 'pencil', 'secondary small', index) + btn('reject-plan', 'Reject', '', 'secondary small', index) + btn('redo-plan', 'Regenerate', 'refresh-cw', 'secondary small', index) : ''}
    ${p.results.map((r) => (r.id ? btn(target[r.kind], resources[r.kind], 'arrow-up-right', 'secondary small', r.id) : '<p class="form-error">' + resources[r.kind] + ' · ' + esc(r.error) + '</p>')).join('')}
    ${p.results
      .filter((r) => r.id && r.notice)
      .map((r) => '<small>' + resources[r.kind] + ' · ' + esc(r.notice) + '</small>')
      .join('')}
    ${p.status === 'partial' ? btn('retry-plan', 'Retry failed items', 'refresh-cw', 'secondary small', index) : ''}
    ${['approved', 'partial'].includes(p.status) && p.rows.length ? btn('prof-plan', 'Open planner', 'calendar-days', 'soft small') : ''}</div></section>`;
}
function tutor(t, index) {
  return `<section class="proposal tutor-box" data-tutor="${index}"><small>Guided practice · ${t.number} of ${t.count}</small>
    <h3>${esc(t.prompt)}</h3>
    ${t.feedback ? '<p>' + esc(t.feedback) + '</p>' : ''}
    ${
      t.solved
        ? evidence([t.source]) +
          (t.number < t.count
            ? btn('tutor-next', 'Next question', 'arrow-right', 'soft small', index)
            : '<small>Session complete</small>')
        : (t.options?.length
            ? `<select aria-label="Answer"><option value="">Choose an answer</option>${t.options.map((v) => '<option>' + esc(v) + '</option>').join('')}</select>`
            : '<input aria-label="Your answer" placeholder="Try the key term or phrase" maxlength="600">') +
          '<div class="actions">' +
          btn('tutor-answer', 'Check answer', 'check', 'primary small', index) +
          btn('tutor-explain', 'Explain now', 'book-open', 'secondary small', index) +
          '</div>'
    }</section>`;
}
export function extras(m, index) {
  return (
    (m.why
      ? '<details class="reason"><summary>Why this?</summary><p>' + esc(m.why) + '</p></details>'
      : '') +
    (m.proposal ? proposal(m.proposal, index) : '') +
    (m.tutor ? tutor(m.tutor, index) : '') +
    (m.kind
      ? `<div class="response-rating">${['helpful', 'unhelpful'].map((r) => `<button type="button" data-action="rate" data-id="${index}" data-value="${r}" aria-pressed="${m.rating === r}">${r === 'helpful' ? 'Helpful' : 'Not helpful'}</button>`).join('')}</div>`
      : '')
  );
}
function editor(p) {
  return `<div class="stack plan-editor"><p>${esc(p.why)}</p>
    ${p.rows
      .map(
        (
          r,
          i,
        ) => `<fieldset data-row="${i}"><legend>${esc({ session: 'Study session', reschedule: 'Move session', task: 'New assignment', priority: 'Change priority' }[r.kind])} ${i + 1}</legend>
      <label>Activity<input maxlength="140" name="title" value="${esc(r.title)}" ${r.kind === 'priority' ? 'readonly' : ''}></label>
      ${
        r.planned
          ? `<div class="edit-grid"><label>Day<input type="date" name="planned" value="${r.planned}"></label>
        <label>Start<input type="time" name="start" value="${r.start}"></label>
        <label>Minutes<input type="number" min="1" max="240" name="minutes" value="${r.minutes}"></label></div>`
          : (r.kind === 'task'
              ? `<div class="field-pair"><label>Due date<input type="date" name="due" value="${r.due}"></label><label>Due time<input type="time" name="time" value="${r.time}"></label></div>`
              : '') +
            `<label>Priority<select name="priority">${options({ low: 'Low', medium: 'Medium', high: 'High' }, r.priority)}</select></label>`
      }
    </fieldset>`,
      )
      .join('')}
    ${p.material.length ? `<fieldset id="materials"><legend>Generate after approval</legend>${selectionBar()}${p.material.map((k) => `<label class="tick"><input checked type="checkbox" name="materials" value="${k}">${resources[k]}</label>`).join('')}<small>Uses local AI. Preparing several study sets may take a few minutes.</small></fieldset>` : ''}
    <div class="form-error" role="alert"></div><div class="actions form-foot">${btn('close', 'Cancel', '', 'secondary')}<button class="btn primary" type="button" id="approve-action">Approve</button></div></div>`;
}
export function controlsForCoach({ api, modal, dialog, refresh, toast, getChat, update, ask }) {
  const msg = (i) => getChat().messages[i];
  async function decide(i, action, params = {}) {
    const m = msg(i);
    m.proposal = await api('proposals/' + m.proposal._id, 'POST', { action, ...params });
    await refresh();
    update('follow');
    toast(
      action === 'reject'
        ? 'Proposal rejected'
        : m.proposal.status === 'partial'
          ? 'See the resources that need another try.'
          : 'Approved changes saved',
    );
  }
  async function teach(i, op, el) {
    const m = msg(i);
    const input = el.closest('.tutor-box').querySelector('input,select');
    el.disabled = true;
    try {
      m.tutor = await api('tutor/' + m.tutor.id, 'POST', { action: op, answer: input?.value || '' });
      update('follow');
    } finally {
      el.disabled = false;
    }
  }
  return {
    'prof-mistakes': () => ask('Review my previous mistakes with me.'),
    'review-plan': (i) => {
      modal('Review proposal', editor(msg(i).proposal), true);
      if ($('#materials')) setupSelection($('#materials'), '[name=materials]', () => {});
      $('#approve-action').onclick = async (e) => {
        const trigger = e.target;
        const block = trigger.closest('.plan-editor');
        const rows = [...block.querySelectorAll('[data-row]')].map((row) =>
          Object.fromEntries(
            [...row.querySelectorAll('[name]')].map((el) => [
              el.name,
              el.type === 'number' ? +el.value : el.value,
            ]),
          ),
        );
        const material = [...block.querySelectorAll('[name=materials]:checked')].map((el) => el.value);
        trigger.disabled = true;
        trigger.textContent = material.length ? 'Saving & preparing materials…' : 'Saving…';
        try {
          await decide(i, 'approve', { rows, material });
          if (block.isConnected) dialog.close();
        } catch (error) {
          block.querySelector('.form-error').textContent = error.message;
        } finally {
          trigger.disabled = false;
          trigger.textContent = 'Approve';
        }
      };
    },
    'reject-plan': (i) => decide(i, 'reject'),
    'retry-plan': async (i, el) => {
      el.disabled = true;
      el.textContent = 'Preparing…';
      try {
        await decide(i, 'retry');
      } finally {
        el.disabled = false;
      }
    },
    'redo-plan': async (i) => {
      const q = msg(i).question;
      await decide(i, 'reject');
      return ask(q, true);
    },
    'tutor-answer': (i, el) => teach(i, 'answer', el),
    'tutor-explain': (i, el) => teach(i, 'explain', el),
    'tutor-next': (i, el) => teach(i, 'next', el),
    rate: async (i, el) => {
      const m = msg(i);
      const rating = el.dataset.value;
      await api('feedback/' + getChat().conversation, 'POST', { index: +i, rating });
      m.rating = rating;
      update('follow');
    },
  };
}
