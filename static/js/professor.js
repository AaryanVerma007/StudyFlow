import { markdown, extras, evidence, controlsForCoach } from './coaching.js';
import { plan } from './model.js';

// The server saves complete exchanges. A pending reply belongs to its original chat.
let chat, tools, services;
export function beginChat(context = {}) {
  chat = {
    conversation: '',
    course: '',
    document: '',
    practice: '',
    index: 0,
    prompt: '',
    messages: [],
    draft: '',
    pending: false,
    error: '',
    ...context,
  };
}
beginChat();

const prompts = [
  ['calendar-clock', 'What’s due first?', 'What upcoming deadline should I work on first?'],
  ['timer', 'Plan two hours', 'I have two hours today. Help me plan them.'],
  ['layers', 'Make flashcards', 'Create flashcards from this document.'],
  ['book-open', 'Explain a topic', 'Explain this topic simply: '],
  [
    'calendar-check',
    'Prepare for an Exam',
    'Prepare me for my exam in three days. I can study four hours every day.',
  ],
  ['graduation-cap', 'Tutor me', 'Tutor me on this material.'],
  ['chart-column', 'My progress', 'Show my performance and weak topics.'],
  ['rotate-ccw', 'Review mistakes', 'Review my previous mistakes with me.'],
];
const get = (selector) => document.querySelector(selector);
const avatar = () => '<img class="prof-avatar" src="/static/professor.svg" alt="">';
function providerInfo({ provider, name, reason }) {
  if (provider === 'local')
    return [
      'Local AI · ' + name,
      '<p class="prof-info">Free and offline. Your questions and course material stay on this PC.</p>',
    ];
  if (provider === 'openai')
    return [
      'OpenAI · Cloud',
      '<p class="prof-info">You can review the exact context before sharing it with OpenAI. API charges may apply.</p>',
    ];
  const step =
    reason === 'openai'
      ? 'OpenAI needs a key. For free chat, set STUDYFLOW_AI=local in .env and run Setup Free AI.bat.'
      : reason === 'local'
        ? 'Run Setup Free AI.bat in the StudyFlow folder to install the free model, then reload this page.'
        : 'Set STUDYFLOW_AI=local in .env to enable free chat. Run Setup Free AI.bat if the model is missing.';
  return [
    'Local tools · AI off',
    '<details class="prof-info"><summary>AI is off. How to enable free chat</summary><p>' +
      step +
      ' Planning, flashcards and practice tools still work.</p></details>',
  ];
}
function controls(list, source = false) {
  const { esc, icon } = tools;
  if (!list?.length) return '';
  return `<div class="prof-links ${source ? 'citations' : ''}">${list
    .map(
      (item) => `
    <button type="button" data-action="${esc(item.action)}" data-id="${esc(item.id)}"
     data-mode="${esc(item.mode)}" data-page="${esc(item.page)}">${icon(source ? 'file-text' : 'arrow-up-right', 15)}${esc(item.label)}</button>`,
    )
    .join('')}</div>`;
}
function thread() {
  const { esc, icon, db } = tools;
  let html = chat.messages
    .map(
      (exchange, index) => `<article class="exchange">
     <div class="student-message">${esc(exchange.question)}</div>
     ${
       exchange.answer
         ? `<div class="tutor-message">${avatar()}<div>
       <strong>Professor</strong>${exchange.kind === 'local' ? '<small class="tool-label">Built-in tools · No AI</small>' : ''}
       ${exchange.notice ? '<p class="form-error" role="alert">' + esc(exchange.notice) + '</p>' : ''}
       <div class="prof-copy">${exchange.kind ? markdown(exchange.answer) : esc(exchange.answer)}</div>
       ${evidence(exchange.sources)}${controls(exchange.actions)}${extras(exchange, index)}
       ${exchange.saveError ? '<p class="form-error" role="alert">' + esc(exchange.saveError) + '</p>' : ''}
     </div></div>`
         : ''
     }</article>`,
    )
    .join('');
  if (chat.pending && !chat.messages.at(-1)?.answer)
    html +=
      '<div class="tutor-message typing" role="status" aria-label="Professor is typing">' +
      avatar() +
      '<span class="typing-dots"><i></i><i></i><i></i></span></div>';
  if (chat.error) html += '<div role="alert" class="form-error">' + esc(chat.error) + '</div>';
  if (!html)
    html = `<div class="prof-welcome">
    ${avatar()}<h2>What should we work on?</h2>
    <p>${db.professorReady ? 'Choose a course or document for advice grounded in your material.' : 'Use your saved tasks and notes to plan a session or make study cards.'}</p>
    <div class="prof-prompts">${[4, 5, 6, 7, 0, 1, 2, 3].map((index) => `<button type="button" data-action="prof-prompt" data-id="${index}">${icon(prompts[index][0], 19)}${prompts[index][1]}</button>`).join('')}</div>
  </div>`;
  return html;
}
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
// Some mobile keyboards shrink the visible viewport without changing CSS vh.
function fitKeyboard() {
  const panel = get('#professor');
  const viewport = window.visualViewport;
  if (!panel || !viewport) return;
  const editing =
    document.activeElement === get('#prof-input') &&
    viewport.scale === 1 &&
    viewport.height < window.innerHeight - 90;
  panel.classList.toggle('keyboard-open', editing);
  if (editing) {
    panel.style.setProperty('--chat-height', Math.floor(viewport.height) + 'px');
    requestAnimationFrame(() => get('#prof-input')?.scrollIntoView({ block: 'nearest' }));
  }
}
window.visualViewport?.addEventListener('resize', fitKeyboard);
function atEnd(node) {
  return node.scrollHeight - node.scrollTop - node.clientHeight < 65;
}
function update(scroll = 'end') {
  const node = get('#prof-thread');
  if (!node) return;
  const follow = atEnd(node);
  const top = node.scrollTop;
  node.innerHTML = thread();
  if (scroll === 'end') node.scrollTop = node.scrollHeight;
  else if (scroll === 'send' || follow)
    node.scrollTo({ top: node.scrollHeight, behavior: reduced.matches ? 'instant' : 'smooth' });
  else node.scrollTop = top;
  get('#prof-send').disabled = chat.pending;
  get('#prof-send').innerHTML = tools.icon(chat.pending ? 'loader-circle' : 'arrow-up-right', 21);
  if (get('#prof-input').value !== chat.draft) get('#prof-input').value = chat.draft;
  for (const select of document.querySelectorAll('.prof-scope select')) select.disabled = chat.pending;
}

export function renderProfessor(context) {
  tools = context;
  const { db, icon, esc, btn, options, courseOptions } = context;
  const [status, info] = providerInfo(db.professor);
  if (
    (chat.course && !db.courses.some((c) => c._id === chat.course)) ||
    (chat.document && !db.documents.some((d) => d._id === chat.document))
  )
    beginChat();
  const docs = () =>
    options(
      Object.fromEntries([
        ['', 'Relevant notes'],
        ...db.documents
          .filter(
            (d) =>
              (!chat.course || d.course === chat.course) &&
              (!db.profile.privacy?.documents || db.profile.privacy.documents.includes(d._id)),
          )
          .map((d) => [d._id, (d.unit ? d.unit + ' · ' : '') + (d.title || d.name)]),
      ]),
      chat.document,
    );
  get('#professor').innerHTML = `
    <div class="prof-top"><div>${avatar()}<div><h2>Professor</h2>
      <span class="prof-state ${db.professorReady ? 'online' : ''}">${esc(status)}</span></div></div>
      <div class="chat-actions"><button class="icon-btn" type="button" data-action="privacy" title="AI privacy" aria-label="AI privacy">${icon('lock-keyhole', 17)}</button>${btn('prof-history', 'History', 'clock-3', 'secondary small')}
      ${btn('prof-new', 'New chat', 'plus', 'secondary small')}</div>
    </div>
    <div class="prof-scope">
      <label>Course<select id="prof-course">${courseOptions(chat.course, 'All courses')}</select></label>
      <label>Document<select id="prof-doc">${docs()}</select></label>
    </div>
    ${chat.prompt ? '<div class="prof-context"><b>Practice question</b> · ' + esc(chat.prompt) + '</div>' : ''}
    ${info}
    <div id="prof-thread" role="log" aria-label="Conversation" aria-live="polite"></div>
    <div class="prof-compose">
      <textarea id="prof-input" aria-label="Message Professor" rows="2" maxlength="2000" placeholder="Ask about your studies…"></textarea>
      <button class="btn primary" aria-label="Send message" title="Send message" type="button" data-action="prof-send" id="prof-send"></button>
    </div>`;
  const input = get('#prof-input');
  input.onfocus = input.onblur = () => requestAnimationFrame(fitKeyboard);
  get('#prof-course').onchange = (e) => {
    beginChat({ course: e.target.value, draft: chat.draft });
    renderProfessor(context);
  };
  get('#prof-doc').onchange = (e) => {
    const doc = db.documents.find((d) => d._id === e.target.value);
    beginChat({ course: doc?.course || chat.course, document: e.target.value, draft: chat.draft });
    renderProfessor(context);
  };
  input.oninput = () => {
    chat.draft = input.value;
  };
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      get('#prof-send').click();
    }
  };
  update();
}

export function choosePrompt(id) {
  chat.draft = prompts[Number(id)][2];
  get('#prof-input').value = chat.draft;
  get('#prof-input').focus();
  if (id === '3' || id === '4') {
    get('#prof-input').select();
    return;
  }
  if (id === '2' && !chat.document) {
    const available = tools.db.documents.filter((d) => !chat.course || d.course === chat.course);
    if (available.length === 1) {
      chat.document = available[0]._id;
      chat.course = available[0].course;
      renderProfessor(tools);
    } else if (available.length > 1) {
      chat.error = 'Choose a document above, then send your request.';
      update();
      get('#prof-doc').focus();
      return;
    }
  }
  return sendChat();
}

export async function showHistory(api, modal) {
  const { esc, btn, icon } = tools;
  modal('Conversation history', '<div id="chat-list" role="status">Loading conversations…</div>');
  const list = get('#chat-list');
  try {
    const rows = await api('conversations');
    list.innerHTML =
      '<p>Your 10 newest conversations are saved in StudyFlow.</p>' +
      (rows
        .map(
          (row) => `<div class="history">
        <button type="button" class="list-link" data-action="prof-open" data-id="${esc(row._id)}">
          ${icon('message-circle-question-mark', 18)}
          <span>${esc(row.title)}<small>${esc(new Date(row.updated).toLocaleString())}${row._id === chat.conversation ? ' · Current' : ''}</small></span>
        </button>
        <button class="icon-btn" aria-label="Delete conversation ${esc(row.title)}" title="Delete conversation" data-action="prof-remove" data-id="${esc(row._id)}">${icon('trash-2', 17)}</button>
      </div>`,
        )
        .join('') || '<p>No saved conversations yet. Ask a question to start one.</p>');
  } catch (error) {
    list.innerHTML =
      '<p class="form-error">Couldn’t load your history. ' +
      esc(error.message) +
      '</p>' +
      btn('prof-history', 'Retry', 'refresh-cw', 'secondary small');
  }
}

export async function reopen(id, api, dialog) {
  const record = await api('conversations/' + id);
  if (!get('#chat-list')) return;
  const scope = record.scope;
  const missing =
    scope.archived ||
    (scope.course && !tools.db.courses.some((c) => c._id === scope.course)) ||
    (scope.document && !tools.db.documents.some((d) => d._id === scope.document)) ||
    (scope.practice && !scope.prompt);
  beginChat({
    ...(missing ? {} : scope),
    conversation: id,
    messages: record.messages,
    error: missing
      ? 'The original material is no longer available. Start a new chat to use another source.'
      : '',
  });
  dialog.close();
  renderProfessor(tools);
}

export function confirmChat(id, modal) {
  const { btn } = tools;
  modal(
    'Delete conversation?',
    `<p>This permanently removes the conversation and all its messages. Study materials stay in your library.</p>
    <div class="actions form-foot">${btn('prof-history', 'Cancel', '', 'secondary')}${btn('prof-delete', 'Delete conversation', 'trash-2', 'remove', id)}</div>`,
  );
}

export async function removeChat(id, api, modal) {
  await api('conversations/' + id, 'DELETE');
  if (chat.conversation === id) {
    beginChat();
    renderProfessor(tools);
  }
  await showHistory(api, modal);
}

async function receive(payload, onText) {
  const res = await fetch('/api/professor', {
    method: 'POST',
    headers: {
      'X-Workspace': tools.db.profile._id,
      'Content-Type': 'application/json',
      'X-StudyFlow': '1',
      Accept: 'application/x-ndjson',
    },
    body: JSON.stringify(payload),
  });
  if (res.status === 401) location.reload();
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    throw new Error(error.error || 'Couldn’t reach Professor. Please try again.');
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '',
    final;
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const lines = buffer.split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      if (!line.trim()) continue;
      const frame = JSON.parse(line);
      if (frame.error) throw new Error(frame.error);
      if (frame.delta) onText(frame.delta);
      if (frame.result) final = frame.result;
    }
    if (done) break;
  }
  if (final?.preview) {
    const ok = await new Promise((resolve) => {
      const { modal, dialog } = services;
      modal(
        'Review cloud context',
        '<div class="stack"><p>Only approve if you want to send this context to OpenAI. Charges may apply.</p><pre class="context-preview">' +
          tools.esc(JSON.stringify(final.preview, null, 2)) +
          '</pre><div class="actions">' +
          tools.btn('close', 'Cancel', '', 'secondary') +
          '<button type="button" id="cloud-send" class="btn primary">Approve & send</button></div></div>',
        true,
      );
      dialog.addEventListener('close', () => resolve(false), { once: true });
      get('#cloud-send').onclick = () => {
        resolve(true);
        dialog.close();
      };
    });
    if (!ok) throw new Error('Canceled. Nothing was sent to the cloud.');
    return receive({ ...payload, approval: final.approval }, onText);
  }
  if (!final?.answer) throw new Error('The reply was interrupted. Check your history and try again.');
  return final;
}

export async function sendChat(variant = false) {
  const question = get('#prof-input').value.trim();
  if (!question || chat.pending) {
    get('#prof-input').focus();
    return;
  }
  const conversation = chat;
  const { db } = tools;
  const exchange = { question };
  chat.messages.push(exchange);
  chat.pending = true;
  chat.error = '';
  chat.draft = '';
  update('send');
  try {
    // Use the existing planner's computed blocks, without changing its scheduling logic.
    const schedule = {};
    for (const [day, blocks] of Object.entries(plan(db.tasks, db.profile, db.sessions))) {
      for (const block of blocks) schedule[block.task._id] = day + ' ' + block.start;
    }
    const { course, document, practice, index } = conversation;
    const result = await receive(
      {
        conversation: conversation.conversation,
        variant: variant === true,
        message: question,
        course,
        document,
        practice,
        index,
        schedule,
      },
      (delta) => {
        const first = !exchange.answer;
        exchange.answer = (exchange.answer || '') + delta;
        if (chat !== conversation || !get('#prof-thread')) return;
        if (first) return update('follow');
        const thread = get('#prof-thread');
        const follow = atEnd(thread);
        const text = thread.querySelector('.exchange:last-child .prof-copy');
        if (text) text.append(delta);
        if (follow) thread.scrollTop = thread.scrollHeight;
      },
    );
    if (result.conversation) conversation.conversation = result.conversation;
    Object.assign(exchange, result);
  } catch (error) {
    conversation.messages.pop();
    conversation.error =
      error instanceof TypeError
        ? 'The connection to Professor was lost. Check StudyFlow and retry.'
        : error.message;
    if (!conversation.draft) conversation.draft = question;
  } finally {
    conversation.pending = false;
    if (chat === conversation && get('#professor')) {
      update('follow');
    }
  }
}
export function coachActions(app) {
  services = app;
  return controlsForCoach({
    ...app,
    getChat: () => chat,
    update,
    ask: (question, variant = false) => {
      get('#prof-input').value = question;
      return sendChat(variant);
    },
  });
}
