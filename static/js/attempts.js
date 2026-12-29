import { questionTypes } from './account.js';
import { $, db, ui, btn, icon, esc } from './views.js';
import { historyRows, sourceLink } from './learning.js';

function feedback(row, index, review = false) {
  const item = row.items[index],
    answer = row.answers[index];
  const response = answer === null ? 'Unanswered' : item.options.length ? item.options[answer] : answer;
  return `<section class="feedback ${item.correct ? 'correct' : 'incorrect'}" role="status">
    <strong>${icon(item.correct ? 'circle-check' : 'circle-alert', 18)}${item.correct ? 'Correct' : answer === null ? 'Unanswered' : 'Incorrect'}</strong>
    ${review ? `<h3>${index + 1}. ${esc(item.prompt)}</h3>` : ''}
    ${item.correct ? '' : `<p>Your answer · ${esc(response)}</p>`}
    <p><b>Correct answer</b> · ${esc(item.answer)}</p>
    <p>${esc(item.explanation)}</p>
    <details><summary>Check the source</summary><p>${esc(item.context)}</p>${sourceLink(item)}</details>
    </section>`;
}

function result(row, filter) {
  const missed = row.count - row.score;
  const exam = row.kind === 'exam';
  const intro = row.expired
    ? 'Time is up. Your saved answers were submitted automatically.'
    : missed
      ? 'You completed ' + (exam ? 'the exam.' : 'the practice session.')
      : 'All correct! No mistakes to review.';
  return `<div class="result-box"><small>${exam ? 'Exam result' : 'Practice complete'}</small>
    <h2>${row.score} / ${row.count}</h2><p>${intro}</p></div>
    ${
      !exam && missed && !filter
        ? `<h3>Review ${missed === 1 ? 'your mistake' : 'your ' + missed + ' mistakes'} now?</h3>
      <div class="actions">${btn('review-errors', 'Review Mistakes', 'rotate-ccw')}${btn('close', 'Not now', '', 'secondary')}</div>`
        : ''
    }
    ${missed ? btn('revise-mistakes', 'Review with Professor', 'graduation-cap', 'soft small') : ''}
    ${!exam && filter !== 'all' ? btn('review-all', 'Review all answers', 'list-checks', 'secondary') : ''}
    ${filter === 'mistakes' ? '<h3>Review Mistakes</h3>' : ''}
    ${exam || filter ? row.items.map((item, i) => (filter === 'mistakes' && item.correct ? '' : feedback(row, i, true))).join('') : ''}
    ${exam || filter || !missed ? btn('close', 'Done', 'check', 'secondary') : ''}`;
}

function question(row, i, answered) {
  const item = row.items[i];
  const exam = row.kind === 'exam';
  const total = row.answers.filter((v) => v !== null).length;
  const answer = row.answers[i];
  const next = i < row.count - 1;
  const nav = exam
    ? `<div class="question-nav" aria-label="Question numbers">${row.items
        .map(
          (_, j) =>
            `<button type="button" data-action="jump" data-id="${j}" aria-label="Question ${j + 1}${row.answers[j] !== null ? ', answered' : ''}" aria-current="${j === i}" class="${row.answers[j] !== null ? 'saved' : ''}">${j + 1}</button>`,
        )
        .join('')}</div>`
    : '';
  const choices = item.options.length
    ? item.options
        .map(
          (text, j) => `<label class="choice">
    <input type="radio" name="choice" value="${j}" ${answer === j ? 'checked' : ''}>
    <span>${esc(text)}</span></label>`,
        )
        .join('')
    : `<label>Your answer<input autocomplete="off" maxlength="600" type="text" name="choice" value="${esc(answer)}" placeholder="Type your answer"></label>`;
  return `<div class="row-head"><strong>Question ${i + 1} of ${row.count}</strong><small id="saved-count" role="status">${total} saved</small></div>
    <progress value="${total}" max="${row.count}"></progress>
    ${row.notice && i === 0 && !answered ? `<div class="warning">${esc(row.notice)}</div>` : ''}
    <small>${esc([item.difficulty, questionTypes[item.type]].filter(Boolean).join(' · '))}</small>
    <h2 class="question-text" id="question-label">${esc(item.prompt)}</h2>
    ${!answered ? '<label class="confidence">Confidence (optional)<select id="confidence"><option value="">Skip rating</option><option value="low">Unsure</option><option value="medium">Fairly sure</option><option value="high">Confident</option></select></label>' : ''}
    ${answered ? feedback(row, i) : `<fieldset id="choices" aria-labelledby="question-label">${choices}</fieldset>`}
    <div class="form-error" role="alert"></div>
    ${
      exam
        ? `<div class="actions">
        ${i ? btn('jump', 'Previous', 'arrow-left', 'secondary', i - 1) : ''}
        ${next ? btn('jump', 'Next', 'arrow-right', 'secondary', i + 1) : ''}
        <div class="spacer"></div>${btn('exam-check', 'Submit exam', 'check')}
      </div>${nav}
      <small>Answers save as you go. The timer keeps running if you close this window.</small>`
        : answered
          ? btn('advance', next ? 'Next question' : 'See results', 'arrow-right')
          : btn('check-answer', 'Submit answer', 'check')
    }`;
}

export function assessmentControls({ api, modal, dialog }) {
  let current;
  function stop() {
    if (current) clearTimeout(current.timer);
    current = null;
  }
  dialog.addEventListener('close', () => {
    if (!dialog.open) stop();
  });
  function valid(state) {
    return state === current && dialog.open && !!dialog.querySelector('[data-attempt]');
  }
  function remember(row) {
    const { items, answers, ...summary } = row;
    const slot = db.attempts.find((r) => r._id === row._id);
    if (slot) Object.assign(slot, summary);
    if (ui.studyTab === row.kind && $('#learn-history'))
      $('#learn-history').innerHTML = historyRows(row.kind);
  }
  function show(state, content) {
    const row = state.row;
    modal(
      row.kind === 'exam' ? 'Exam Prep' : 'Question practice',
      `<div class="learning-panel stack" data-attempt="${row._id}">${content}</div>`,
      true,
    );
    if (row.ends && row.status === 'active') {
      $('.dialog-head h2').insertAdjacentHTML(
        'afterend',
        `<strong id="exam-clock" role="timer">${icon('timer', 17)}<span></span></strong>`,
      );
      clock(state);
    }
  }
  function display(state, stage = '') {
    const { row, index } = state;
    clearTimeout(state.timer);
    state.stage = stage;
    if (row.status === 'ready') {
      show(
        state,
        `<div class="result-box"><small>Mock exam ready</small><h2>${esc(row.title)}</h2>
        <p>${row.count} questions · ${row.minutes} min</p></div>
        ${row.notice ? `<div class="warning">${esc(row.notice)}</div>` : ''}
        <p>Start when you’re ready. The timer continues if you leave. Your saved answers will be submitted when time runs out.</p>
        <div class="form-error" role="alert"></div>${btn('exam-start', 'Start exam', 'play')}`,
      );
    } else if (stage === 'confirm') {
      const left = row.answers.filter((a) => a === null).length;
      show(
        state,
        `<h2>Submit this exam?</h2><p>${left ? left + ' unanswered. ' : ''}You won’t be able to change your answers after submitting.</p>
        <div class="form-error" role="alert"></div><div class="actions">${btn('exam-return', 'Keep working', '', 'secondary')}${btn('exam-submit', 'Submit now', 'check')}</div>`,
      );
    } else if (row.status === 'finished' && stage !== 'feedback') {
      show(state, result(row, stage));
    } else {
      show(state, question(row, index, stage === 'feedback'));
      const choices = $('#choices');
      if ($('#confidence')) $('#confidence').value = row.confidence?.[index] || '';
      if (choices && row.kind === 'exam') {
        $('#confidence').onchange = () => {
          if (state.row.answers[index] !== null) saveAnswer(state);
        };
        if (row.items[index].options.length) choices.onchange = () => saveAnswer(state);
        else
          choices.oninput = () => {
            $('#saved-count').textContent = 'Saving…';
            clearTimeout(state.debounce);
            state.debounce = setTimeout(() => saveAnswer(state), 350);
          };
      }
      if (stage === 'feedback') $('.feedback').scrollIntoView({ block: 'nearest' });
    }
  }
  async function change(state, data) {
    if (state.pending || !valid(state)) return false;
    const panel = $('[data-attempt]');
    const error = panel.querySelector('.form-error');
    if (error) error.textContent = '';
    state.pending = true;
    panel.setAttribute('aria-busy', 'true');
    const fields = panel.querySelectorAll('button,input[type=radio]');
    fields.forEach((el) => (el.disabled = true));
    try {
      const row = await api('attempts/' + state.row._id, data ? 'PATCH' : 'GET', data);
      remember(row);
      if (!valid(state)) return false;
      state.row = row;
      state.ends = performance.now() + (row.ends - row.serverTime) * 1000;
      if (row.status === 'finished' && row.kind === 'exam') {
        display(state);
        return false;
      }
      return true;
    } catch (e) {
      if (error) {
        error.textContent = e.message + ' Reopen this session or try again.';
        error.scrollIntoView({ block: 'nearest' });
      }
      return false;
    } finally {
      state.pending = false;
      panel.removeAttribute('aria-busy');
      fields.forEach((el) => (el.disabled = false));
    }
  }
  async function clock(state) {
    clearTimeout(state.timer);
    if (!valid(state) || !$('#exam-clock')) return;
    const remaining = Math.max(0, Math.ceil((state.ends - performance.now()) / 1000));
    $('#exam-clock').classList.toggle('last-minute', remaining <= 60);
    $('#exam-clock span').textContent =
      Math.floor(remaining / 60) + ':' + String(remaining % 60).padStart(2, '0');
    if (!remaining && !state.pending) {
      await change(state);
      if (!valid(state) || state.row.status === 'finished') return;
    }
    state.timer = setTimeout(() => clock(state), remaining ? 250 : 1000);
  }
  document.addEventListener('visibilitychange', async () => {
    const state = current;
    if (!document.hidden && state && valid(state) && $('#exam-clock') && !state.pending) {
      await change(state);
      clock(state);
    }
  });
  async function saveAnswer(state) {
    if (!valid(state) || state.pending) return false;
    clearTimeout(state.debounce);
    const { row, index } = state;
    const options = row.items[index].options.length;
    const input = options ? $('#choices :checked') : $('#choices input');
    if (!input || !input.value.trim()) {
      $('.learning-panel .form-error').textContent = options
        ? 'Choose an answer first.'
        : 'Type the missing phrase first.';
      return false;
    }
    const value = options ? Number(input.value) : input.value.trim();
    if (
      row.answers[index] === value &&
      ($('#confidence')?.value || '') === (row.confidence?.[index] || '')
    )
      return true;
    const saved = await change(state, {
      action: 'answer',
      index,
      value,
      confidence: $('#confidence')?.value,
    });
    if (valid(state) && $('#saved-count')) {
      $('#saved-count').textContent = saved
        ? state.row.answers.filter((a) => a !== null).length + ' saved'
        : 'Not saved';
      if (saved) $('.question-nav [aria-current=true]')?.classList.add('saved');
      if (!options && row.kind === 'exam' && input.value.trim() !== value) return saveAnswer(state);
    }
    return saved;
  }
  async function flush(state) {
    if (state.pending) return false;
    const choice = $('#choices :checked') || $('#choices input[type=text]');
    if (!choice || (!choice.value.trim() && state.row.answers[state.index] === null)) return true;
    return saveAnswer(state);
  }
  function open(row) {
    stop();
    const index = Math.max(0, row.answers.indexOf(null));
    current = { row, index, ends: performance.now() + (row.ends - row.serverTime) * 1000 };
    remember(row);
    display(current);
  }
  return {
    open,
    actions: {
      'open-attempt': async (id) => open(await api('attempts/' + id)),
      'exam-start': async () => {
        const state = current;
        if (await change(state, { action: 'start' })) display(state);
      },
      'check-answer': async () => {
        const state = current;
        if (await saveAnswer(state)) display(state, 'feedback');
      },
      advance: () => {
        current.index++;
        display(current);
      },
      jump: async (id) => {
        const state = current;
        if (await flush(state)) {
          state.index = Number(id);
          display(state);
        }
      },
      'exam-check': async () => {
        const state = current;
        if (await flush(state)) display(state, 'confirm');
      },
      'exam-return': () => display(current),
      'exam-submit': () => change(current, { action: 'submit' }),
      'review-errors': () => display(current, 'mistakes'),
      'review-all': () => display(current, 'all'),
    },
  };
}
