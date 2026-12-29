// Keep the original landscape as the background under the cross-fading illustrations.
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const scenes = ['code', 'intelligence', 'learning'];
let timer;

export function setupArt(existing) {
  const container = document.querySelector('.hero .art');
  if (existing) {
    container.replaceWith(existing);
    return;
  }
  clearInterval(timer);
  container.setAttribute('aria-hidden', 'true');
  if (motion.matches) return;
  const loaded = [];
  for (const scene of scenes) {
    const image = new Image();
    image.alt = '';
    image.onload = () => {
      loaded.push(image);
      container.append(image);
    };
    // Failed loads leave the original illustration and readable base color intact.
    image.onerror = () => image.remove();
    image.src = '/static/' + scene + '.svg';
  }
  let index = -1;
  timer = setInterval(() => {
    if (!container.isConnected) {
      clearInterval(timer);
      return;
    }
    if (document.hidden || motion.matches || !loaded.length) return;
    index = index === loaded.length - 1 ? -1 : index + 1;
    loaded.forEach((image, i) => image.classList.toggle('show', i === index));
  }, 9000);
}
