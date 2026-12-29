export function selectionBar() {
  return `<div class="selection-bar">
    <label class="tick"><input type="checkbox" data-select-all><span>Select All</span></label>
    <span class="selected-count" aria-live="polite"></span>
  </div>`;
}

// The master checkbox mirrors the enabled rows. Keep the mixed state native so
// that keyboard and screen-reader users get the same feedback.
export function setupSelection(host, selector, onChange) {
  const master = host.querySelector('[data-select-all]');
  if (!master) return;
  const rows = [...host.querySelectorAll(selector)].filter((row) => !row.disabled);
  function sync() {
    const selected = rows.filter((row) => row.checked);
    const all = selected.length === rows.length && rows.length > 0;
    master.disabled = !rows.length;
    master.checked = all;
    master.indeterminate = !all && selected.length > 0;
    master.nextElementSibling.textContent = all ? 'Clear All' : 'Select All';
    host.querySelector('.selected-count').textContent =
      selected.length + ' of ' + rows.length + ' selected';
    onChange(selected, rows);
  }
  master.addEventListener('change', () => {
    rows.forEach((row) => {
      row.checked = master.checked;
    });
    sync();
  });
  for (const row of rows) row.addEventListener('change', sync);
  sync();
}
