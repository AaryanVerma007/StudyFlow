import { db, ui, esc, btn, button, icon, course, courseTag, empty, courseOptions } from './views.js';

export const label = (doc) => doc.title || doc.name;
export const unit = (doc) => (doc.kind === 'syllabus' ? 'Syllabus' : doc.unit || 'General');
export function group(items, key) {
  const result = new Map();
  items.forEach((item) => {
    const name = key(item);
    if (!result.has(name)) result.set(name, []);
    result.get(name).push(item);
  });
  return [...result.entries()].sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }));
}
function fileCard(d) {
  const type = (d.fileType || d.name.split('.').pop()).toUpperCase();
  const image = ['PNG', 'JPG', 'JPEG'].includes(type);
  const size =
    type === 'PDF'
      ? d.count + (d.count === 1 ? ' page' : ' pages')
      : image
        ? 'OCR text'
        : 'Text extracted';
  return `<article class="file-card card pad">
    <div class="row-head">${courseTag(d.course)}
    <span class="ready-state">${icon('circle-check', 14)} Ready</span></div>
    <button class="file-open" data-action="read" data-id="${d._id}">
      <span class="tile ${course(d.course).color}">${icon('file-text', 21)}</span>
      <span><strong>${esc(label(d))}</strong><small>${esc(type)} · ${size}</small></span>
    </button>
    <p class="file-meta">${esc(d.name)}</p>
    <div class="actions">
      ${btn('read', 'View', '', 'secondary small', d._id)}
      ${btn('practice-doc', 'Practice', 'sparkles', 'soft small', d._id)}
      ${btn('guide-doc', 'Explain', 'book-open', 'secondary small', d._id)}
      ${d.suggestions.length ? btn('review', 'Review deadlines', '', 'secondary small', d._id) : ''}
    </div>
    <div class="actions file-tools">
      ${btn('rename-doc', 'Rename', 'pencil', 'small', d._id)}
      ${btn('replace-doc', 'Replace', 'refresh-cw', 'small', d._id)}
      ${button('delete-doc', 'trash-2', 'Remove ' + label(d), d._id)}
    </div>
  </article>`;
}
export function library() {
  const list = db.documents.filter((d) => !ui.docCourse || d.course === ui.docCourse);
  const syllabus = list.filter((d) => d.kind === 'syllabus');
  const material = list.filter((d) => d.kind !== 'syllabus');
  const current = ui.docCourse && syllabus[0];
  const area = (kind, title, subtitle, action, ico) => `<div class="card upload-area ${kind}">
    <span class="tile ${kind === 'syllabus' ? 'blue' : 'violet'}">${icon(ico, 22)}</span>
    <div><h3>${title}</h3><p>${subtitle}</p></div>
    ${
      kind === 'syllabus' && current
        ? btn('replace-doc', 'Replace syllabus', 'refresh-cw', 'secondary small', current._id)
        : btn(
            action,
            kind === 'syllabus' ? 'Upload Syllabus' : 'Upload Study Material',
            'cloud-upload',
            kind === 'syllabus' ? 'secondary small' : 'primary small',
          )
    }
  </div>`;
  return `<div class="row-head"><h2>Course library</h2>
      <select aria-label="Filter documents by course" data-filter="docCourse">${courseOptions(ui.docCourse, 'All courses')}</select></div>
    <div class="upload-grid">
    ${area('syllabus', 'Syllabus', 'Keep the course outline and key dates together.', 'upload-syllabus', 'book-marked')}
    ${area('material', 'Study material', 'Organize notes and readings by unit.', 'upload', 'layers')}
    </div>
    <div class="file-help">PDF, DOC, DOCX, JPG or PNG · Up to 10 MB each
      <a class="link" download href="/api/sample.pdf">Download a sample PDF</a></div>
    ${!list.length ? '<section class="card">' + empty('files', 'No documents yet', 'Start with a syllabus or upload notes for the first unit.') + '</section>' : ''}
    ${syllabus.length ? '<section class="file-section"><h3>Syllabus</h3><div class="doc-grid">' + syllabus.map(fileCard).join('') + '</div></section>' : ''}
    ${group(material, (d) => d.course)
      .map(
        ([cid, docs]) => `<section class="file-section">
       <h2>${esc(course(cid).name)}</h2>
       ${group(docs, unit)
         .map(
           ([name, items]) => `<h3>${esc(name)} <small>· ${items.length}</small></h3>
       <div class="doc-grid">${items.map(fileCard).join('')}</div>`,
         )
         .join('')}
      </section>`,
      )
      .join('')}`;
}
