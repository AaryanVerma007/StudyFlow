// Apply the last choice before the first paint, then reconcile with the saved profile.
try {
  document.documentElement.dataset.theme =
    localStorage.getItem('studyflow.theme') === 'dark' ? 'dark' : 'light';
} catch {
  document.documentElement.dataset.theme = 'light';
}
