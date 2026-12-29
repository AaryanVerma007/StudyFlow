import { esc, icon, btn } from './views.js';

import { selectionBar } from './multiselect.js';
export function practiceChoices(session, selected) {
  return `<div class="practice-export">
    <div class="export-head">
      <button class="link" type="button" data-action="show-items" aria-expanded="false" aria-controls="pdf-items">
        ${icon('list-checks', 18)} Choose PDF items ${icon('chevron-down', 15)}
      </button>
      ${btn('download-set', 'Download PDF', 'download', 'soft small', session._id)}
    </div>
    ${selectionBar()}
    <div id="pdf-items" hidden>${session.items
      .map(
        (item, i) => `<label class="tick">
       <input type="checkbox" value="${i}" data-pdf-item ${selected.has(i) ? 'checked' : ''}>
       <span>${i + 1}. ${esc(['cards', 'explain'].includes(session.mode) ? item.front : item.prompt)}</span>
    </label>`,
      )
      .join('')}</div>
    <div class="download-status" role="status"></div>
  </div>`;
}

export async function downloadSet(id, trigger) {
  const panel = trigger.closest('.practice-export');
  const status = panel?.querySelector('.download-status');
  const indices = panel
    ? [...panel.querySelectorAll('[data-pdf-item]:checked')].map((input) => input.value)
    : [];
  if (panel && !indices.length) return;
  const query = panel ? '?items=' + indices.join(',') : '';
  return downloadPdf('practice/' + id + '/pdf' + query, trigger, status, panel);
}

export async function downloadPdf(path, trigger, status, panel) {
  const original = trigger.innerHTML;
  trigger.disabled = true;
  trigger.innerHTML = icon('loader-circle', 16) + (panel || status ? 'Preparing…' : '');
  if (status) status.textContent = '';
  try {
    const response = await fetch('/api/' + path);
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.error || 'Could not prepare the PDF. Please try again.');
    }
    const file = await response.blob();
    if (file.type !== 'application/pdf' || !file.size)
      throw new Error('The PDF was empty or unreadable. Try again.');
    const link = document.createElement('a');
    const disposition = response.headers.get('content-disposition') || '';
    link.download =
      disposition.match(/filename="?([A-Za-z0-9_]+\.pdf)/i)?.[1] || 'StudyFlow_Practice.pdf';
    link.href = URL.createObjectURL(file);
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    if (status) status.textContent = 'PDF ready. Check your downloads.';
    return true;
  } catch (error) {
    if (!status) throw error;
    status.textContent = error.message;
  } finally {
    trigger.innerHTML = original;
    trigger.disabled = !!panel && !panel.querySelector('[data-pdf-item]:checked');
  }
}
