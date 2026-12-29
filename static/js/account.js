import { $, btn, db, esc, icon, logo, options } from './views.js';
import { selectionBar, setupSelection } from './multiselect.js';
import { label, unit } from './library.js';

export const authChannel = window.BroadcastChannel ? new BroadcastChannel('sf-account') : null;
if (authChannel) authChannel.onmessage = () => location.reload();
window.addEventListener('pageshow', (e) => {
  if (e.persisted) location.reload();
});
const password = (name, title, isNew = false) =>
  `<label>${title}<span class="reveal"><input required name="${name}" type="password" maxlength="254" ${isNew ? 'minlength="12"' : ''} autocomplete="${isNew ? 'new' : 'current'}-password" placeholder="${isNew ? 'At least 12 characters' : 'Your password'}"><button type="button" data-eye aria-label="Show password">${icon('eye', 17)}</button></span></label>`;
function wireEyes(host) {
  host.querySelectorAll('[data-eye]').forEach(
    (b) =>
      (b.onclick = () => {
        const input = b.previousElementSibling;
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        b.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
        b.innerHTML = show ? 'Hide' : icon('eye', 17);
      }),
  );
}
const backup = (code) => `<div class="stack"><h2>Save your recovery code</h2>
  <p>Use this code with your email if you forget your password. Keep it somewhere private. It will only appear once.</p>
  <code class="backup">${esc(code)}</code><button type="button" class="btn secondary" data-copy>${icon('clipboard-check', 17)} Copy code</button></div>`;
function copy(host, code) {
  host.querySelector('[data-copy]').onclick = async (e) => {
    try {
      await navigator.clipboard.writeText(code);
      e.currentTarget?.blur();
      host.querySelector('[data-copy]').textContent = 'Copied';
    } catch {
      host.querySelector('[data-copy]').textContent = 'Select and copy the code above';
    }
  };
}

export function authScreen(api) {
  document.body.classList.add('guest');
  document.title = 'Sign in · StudyFlow';
  const host = document.createElement('main');
  host.className = 'auth-screen';
  document.body.prepend(host);
  host.innerHTML = `<section class="auth-shell">
    <div class="auth-art"><div>${logo}</div>
    <div class="auth-message"><h1>Make time for<br>what matters.</h1><p>Turn your notes into practice, plan your week and prepare for exams with Professor.</p></div>
    <svg class="auth-drawing" viewBox="0 0 480 280" aria-hidden="true">
      <ellipse cx="228" cy="231" rx="172" ry="22" fill="#17114d" opacity=".26"/>
      <g stroke="#b2afff" stroke-width="1.3" fill="none" opacity=".8"><ellipse cx="242" cy="130" rx="217" ry="68" transform="rotate(-21 242 130)"/><circle cx="410" cy="52" r="5" fill="#ffdb8c"/><circle cx="106" cy="90" r="4" fill="#d5ceff"/></g>
      <path d="M104 128L250 88 397 137 248 206Z" fill="#aea6ff"/>
      <path d="M104 128V163L248 236V206Z" fill="#8975f0"/><path d="M248 206L397 137V170L248 236Z" fill="#e5e0ff"/>
      <path d="M126 93L260 54 380 99 247 158Z" fill="#d1ccff"/><path d="M126 93V127L247 188V158Z" fill="#b6adef"/><path d="M247 158L380 99V130L247 188Z" fill="#faf9ff"/>
      <path d="M159 92L253 60 337 86 237 124Z" fill="#7562dd"/><path d="M238 124V152L256 134 265 141V114Z" fill="#ffb968"/>
      <path d="M115 41Q135 74 187 76L237 119Q166 102 115 41Z" fill="#fcfbff"/>
      <path d="M237 119Q245 44 337 18Q312 77 301 91Z" fill="#efedff"/>
      <path d="M237 119Q200 79 211 18Q234 43 254 60Z" fill="#cabdff"/>
      <path fill="#ffde94" d="M372 16Q372 41 348 42Q372 43 372 68Q373 43 397 42Q373 41 372 16M89 141L93 154 107 158 93 162 89 176 85 162 72 158 85 154Z"/>
    </svg></div><div id="account-box"></div></section>`;
  const box = $('#account-box');
  function paint(mode) {
    const sign = mode === 'login',
      create = mode === 'register',
      reset = mode === 'recover';
    document.title = (sign ? 'Sign in' : create ? 'Create account' : 'Reset password') + ' · StudyFlow';
    box.innerHTML = `<div class="auth-brand">${logo}</div><h2>${sign ? 'Welcome back' : create ? 'Create your account' : 'Reset your password'}</h2>
      <p>${sign ? 'Sign in to your private study space.' : create ? 'Keep your work together on this computer.' : 'Use the recovery code you saved when you registered.'}</p>
      <form id="auth-form">
      ${create ? '<label>Name<input name="name" required maxlength="50" autocomplete="name" placeholder="Your full name"></label>' : ''}
      <label>Email address<input required type="email" name="email" maxlength="254" autocomplete="username" placeholder="you@example.com"></label>
      ${reset ? '<label>Recovery code<input required name="recovery" autocomplete="off"></label>' : ''}
      ${password('password', reset ? 'New password' : 'Password', !sign)}
      ${!sign ? password('confirm', 'Confirm password', true) : ''}
      ${create ? `<details class="link-existing"><summary>Bring in my existing StudyFlow data</summary><p>Run <strong>Link Existing Workspace.bat</strong> in your StudyFlow folder. Enter its one-time code here before registering. Leave blank for a new workspace.</p><label>Workspace code<input name="link" autocomplete="off"></label></details>` : ''}
      <div class="row-head">${!reset ? '<label class="tick"><input type="checkbox" name="remember">Remember me</label>' : ''}${sign ? '<button type="button" class="link" data-screen="recover">Forgot password?</button>' : ''}</div>
      <div class="form-error" role="alert"></div>
      <button class="btn primary" type="submit">${sign ? 'Sign in' : create ? 'Create account' : 'Reset password'} ${icon('arrow-right', 18)}</button></form>
      <div class="auth-change">${sign ? 'New to StudyFlow?' : 'Already have an account?'} <button class="link" type="button" data-screen="${sign ? 'register' : 'login'}">${sign ? 'Create account' : 'Sign in'}</button></div>`;
    wireEyes(box);
    box.querySelectorAll('[data-screen]').forEach((el) => (el.onclick = () => paint(el.dataset.screen)));
    $('#auth-form').onsubmit = async (e) => {
      e.preventDefault();
      e.stopPropagation();
      const form = e.target,
        submit = form.querySelector('[type=submit]');
      const values = Object.fromEntries(new FormData(form));
      values.remember = values.remember === 'on';
      submit.disabled = true;
      try {
        const result = await api('auth/' + mode, 'POST', values);
        authChannel?.postMessage('changed');
        if (!result.recovery) return location.reload();
        box.innerHTML =
          backup(result.recovery) +
          `<button type="button" class="btn primary continue">${reset ? 'Return to sign in' : 'Open StudyFlow'} ${icon('arrow-right')}</button>`;
        copy(box, result.recovery);
        box.querySelector('.continue').onclick = () => location.reload();
      } catch (err) {
        form.querySelector('.form-error').textContent = err.message;
      } finally {
        submit.disabled = false;
      }
    };
  }
  paint('login');
}
export const questionTypes = {
  mcq: 'Multiple choice',
  boolean: 'True or false',
  short: 'Short answer',
  concept: 'Conceptual',
  application: 'Application',
  scenario: 'Scenario',
  numeric: 'Numerical',
};
export const levels = { Mixed: 'Mixed · adaptive', Easy: 'Easy', Medium: 'Medium', Hard: 'Hard' };
export function variety(
  prefs = (db.profile.privacy?.personalize === false ? {} : db.profile.learning) || {},
  revision = true,
) {
  const types = prefs.types || [
    'mcq',
    'boolean',
    'concept',
    'application',
    'scenario',
    'short',
    'numeric',
  ];
  return `<div class="variety"><label>Difficulty<select name="difficulty">${options(levels, prefs.difficulty || 'Mixed')}</select></label>
  <details class="type-options"><summary>Question types</summary>${selectionBar()}<div class="type-list">${Object.entries(
    questionTypes,
  )
    .map(
      ([k, v]) =>
        `<label class="tick"><input type="checkbox" name="types" value="${k}" ${types.includes(k) ? 'checked' : ''}>${v}</label>`,
    )
    .join('')}</div></details>
  ${revision ? '<label class="tick"><input type="checkbox" name="revision">Allow recent questions for revision</label>' : ''}</div>`;
}
export function wireVariety() {
  document
    .querySelectorAll('.type-options')
    .forEach((el) =>
      setupSelection(
        el,
        '[name=types]',
        (checked) =>
          (el.querySelector('summary').textContent = 'Question types · ' + checked.length + ' selected'),
      ),
    );
}
export function profileActions({ modal, api, refresh, render, dialog, toast, settings, go }) {
  function saveForm(id, path, transform) {
    const f = $(id);
    f.onsubmit = async (e) => {
      e.preventDefault();
      e.stopPropagation();
      const payload = new FormData(f);
      const button = f.querySelector('[type=submit]');
      button.disabled = true;
      try {
        const res = await api(
          path,
          path.startsWith('auth') ? 'POST' : 'PUT',
          transform(Object.fromEntries(payload), payload),
        );
        if (res.recovery) {
          modal('New recovery code', backup(res.recovery));
          copy(dialog, res.recovery);
          return;
        }
        await refresh();
        dialog.close();
        render();
        toast('Saved');
      } catch (error) {
        f.querySelector('.form-error').textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
  }
  const end = `<div class="form-error" role="alert"></div><div class="actions form-foot">${btn('close', 'Cancel', '', 'secondary')}<button type="submit" class="btn primary">Save changes</button></div>`;
  return {
    account: () =>
      modal(
        'Your profile',
        `<div class="stack account-menu"><div><h3>${esc(db.profile.name)}</h3><p>${esc(db.profile.email)}</p></div>
    ${btn('settings', 'Profile & reminders', 'settings', 'secondary')}
    ${btn('learning-profile', 'Learning preferences', 'book-open', 'secondary')}
    ${btn('privacy', 'AI privacy & documents', 'lock-keyhole', 'secondary')}
    ${btn('recovery-code', 'Replace recovery code', 'refresh-cw', 'secondary')}
    ${btn('logout', 'Sign out', 'log-out', 'remove')}</div>`,
      ),
    logout: async () => {
      await api('auth/logout', 'POST', {});
      authChannel?.postMessage('logout');
      location.reload();
    },
    'recovery-code': () => {
      modal(
        'Replace recovery code',
        `<form id="rotate"><p>Replacing your code invalidates the old one immediately.</p>${password('password', 'Current password')}${end}</form>`,
      );
      wireEyes(dialog);
      saveForm('#rotate', 'auth/rotate', (data) => data);
    },
    'learning-profile': () => {
      const p = db.profile.learning || {};
      modal(
        'Learning preferences',
        `<form id="preferences"><p>Optional. Save to personalize future lessons and plans.</p>
        <div class="field-pair"><label>Language<select name="language">${options({ English: 'English', Hindi: 'Hindi', Hinglish: 'Hinglish' }, p.language)}</select></label>
        <label>Explanations<select name="length">${options({ Detailed: 'Detailed', Short: 'Short' }, p.length)}</select></label></div>
        <label>Session length (min)<input type="number" name="duration" required min="10" max="120" value="${p.duration || 40}"></label>
        <div class="field-pair"><label>Study from<input name="start" type="time" required value="${p.start || db.profile.start}"></label>
        <label>Until<input name="end" type="time" required value="${p.end || '22:00'}"></label></div>
        ${variety(p, false)}
        <label>Learning goals<textarea rows="3" maxlength="500" name="goals">${esc(p.goals)}</textarea></label>
        <div class="actions">${btn('reset-preferences', 'Reset form', '', 'secondary small')}${btn('clear-preferences', 'Delete saved preferences', '', 'remove small')}</div>${end}</form>`,
        true,
      );
      wireVariety();
      saveForm('#preferences', 'learning', (d, f) => ({
        ...d,
        types: f.getAll('types'),
        duration: Number(d.duration),
      }));
    },
    'reset-preferences': () => {
      const fields = $('#preferences').elements;
      for (const [k, v] of Object.entries({
        language: 'English',
        length: 'Detailed',
        duration: 40,
        start: '16:00',
        end: '22:00',
        goals: '',
        difficulty: 'Mixed',
      }))
        fields[k].value = v;
      document.querySelectorAll('#preferences [name=types]').forEach((el) => (el.checked = true));
      $('#preferences [name=types]').dispatchEvent(new Event('change'));
    },
    'clear-preferences': async () => {
      await api('learning', 'DELETE');
      await refresh();
      dialog.close();
      render();
      toast('Preferences deleted');
    },
    privacy: () => {
      const p = db.profile.privacy || {};
      modal(
        'AI privacy',
        `<form id="privacy-form">
      <label class="tick"><input type="checkbox" name="localOnly" ${p.localOnly !== false ? 'checked' : ''}>Local AI only</label>
      <p>Cloud responses require a server configuration and approval of the exact context each time. If local AI is unavailable, interactive quizzes, exams and AI guides cannot run.</p>
      <label class="tick"><input type="checkbox" name="personalize" ${p.personalize !== false ? 'checked' : ''}>Use my preferences, tasks, study history and results</label>
      <label class="tick"><input type="checkbox" name="all" ${p.documents == null ? 'checked' : ''}>Allow Professor to use all current and future documents</label>
      <fieldset id="access">${selectionBar()}${db.documents.map((d) => `<label class="tick"><input name="documents" type="checkbox" value="${d._id}" ${!p.documents || p.documents.includes(d._id) ? 'checked' : ''}>${esc(unit(d) + ' · ' + label(d))}</label>`).join('') || '<p>No documents yet.</p>'}</fieldset>
      <p>Applies to future requests. Earlier messages can contain old excerpts. Delete those chats from History.</p>${end}</form>`,
      );
      const all = $('#privacy-form [name=all]');
      all.onchange = () => ($('#access').hidden = all.checked);
      all.onchange();
      setupSelection($('#access'), '[name=documents]', () => {});
      saveForm('#privacy-form', 'privacy', (d, f) => ({
        localOnly: !!d.localOnly,
        personalize: !!d.personalize,
        documents: d.all ? null : f.getAll('documents'),
      }));
    },
  };
}
