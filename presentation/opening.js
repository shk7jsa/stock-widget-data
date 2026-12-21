// Ordinary deferred script so downloaded decks also work from file://.
function createOpening(cover, motion) {
  const dialog = document.querySelector('#opening');
  const reel = document.querySelector('#reel');
  const heading = cover.querySelector('h1');
  const poster = cover.querySelector('[data-cover-poster]');
  const film = cover.querySelector('[data-cover-video]');
  const toggle = cover.querySelector('#cover-toggle');
  if (!dialog || !reel || !heading || cover.hasAttribute('data-static')) {
    return { update() {} };
  }
  const connection = navigator.connection;
  let active = false;
  let paused = false;
  const effects = [];
  let revealTimer;
  let revealing = false;
  let revision = 0;
  let failed = false;

  function sync() {
    if (!poster || !toggle) return;
    const current = ++revision;
    const enabled = active && (!dialog.open || revealing) && !document.hidden && !motion.matches &&
      !connection?.saveData && !poster.hidden && !failed;
    toggle.hidden = !enabled;
    toggle.textContent = paused ? '다시 재생' : '일시정지';
    poster.classList.toggle('drift', enabled && !film);
    poster.style.animationPlayState = paused ? 'paused' : 'running';
    if (!film) return;
    if (!enabled || paused) {
      film.pause();
      if (!enabled) film.classList.remove('playing');
      return;
    }
    if (!film.hasAttribute('src')) film.src = film.dataset.src;
    film.play().then(() => {
      if (current === revision) film.classList.add('playing');
    }).catch(() => {
      if (current === revision) {
        failed = true;
        sync();
      }
    });
  }

  function finish() {
    if (!dialog.open) return;
    clearTimeout(revealTimer);
    for (const effect of effects.splice(0)) {
      effect.onfinish = null;
      effect.cancel();
    }
    revealing = false;
    dialog.close();
    if (active) heading.focus({ preventScroll: true });
    sync();
  }

  function start() {
    const words = (cover.dataset.topics || '').split('|').map(s => s.trim()).filter(Boolean);
    if (!words.length || motion.matches || document.hidden || !dialog.showModal || !reel.animate) return;
    const title = heading.innerText.replace(/\s+/g, ' ').trim();
    if (words.at(-1) !== title) words.push(title);
    reel.replaceChildren(...words.map(word => {
      const row = document.createElement('span');
      row.textContent = word;
      return row;
    }));
    dialog.showModal();
    reel.lastElementChild.style.letterSpacing = '-.015em';
    for (const row of reel.children) {
      if (row.scrollWidth > row.clientWidth) {
        row.style.fontSize = (row.clientWidth / row.scrollWidth * 0.97) + 'em';
      }
    }
    reel.lastElementChild.style.removeProperty('letter-spacing');
    // The shutters start opening while the title is still visible.
    const enter = 'cubic-bezier(.16,1,.3,1)';
    const settle = 'cubic-bezier(.65,0,.35,1)';
    const fade = 'cubic-bezier(.4,0,.2,1)';
    function play(node, frames, delay, duration, easing = enter) {
      if (!node) return;
      const effect = node.animate(frames, { delay, duration, easing, fill: 'both' });
      effects.push(effect);
      return effect;
    }
    const copy = dialog.querySelector('.opening-copy');
    const tagline = dialog.querySelector('.opening-tagline');
    if (tagline) tagline.textContent = cover.dataset.tagline || '';
    play(dialog.querySelector('.reel-window'), [
      { opacity: 0, filter: 'blur(8px)', transform: 'translateY(12px)', clipPath: 'inset(0 0 100%)' },
      { opacity: 1, filter: 'none', transform: 'none', clipPath: 'inset(0)' }
    ], 50, 550);
    const end = -100 * (words.length - 1) / words.length;
    play(reel, [{ transform: 'translateY(0)' }, { transform: `translateY(${end}%)` }],
      1400, 2824, 'cubic-bezier(.25,.55,.3,1)');
    play(reel.lastElementChild, [{ letterSpacing: '-.015em' }, { letterSpacing: '-.055em' }], 4424, 1900, settle);
    play(dialog.querySelector('.opening-line'), [
      { opacity: 0, transform: 'scaleX(.04)' }, { opacity: .7, offset: .25 },
      { opacity: .45, transform: 'scaleX(1)', offset: .7 }, { opacity: 0, transform: 'scaleX(1)' }
    ], 700, 4500);
    play(tagline, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], 5924, 1200);
    dialog.querySelectorAll('.shutter').forEach((panel, i) => {
      play(panel, [{ transform: 'none' }, { transform: `translateY(${i ? 102 : -102}%)` }], 6424, 2600, settle);
    });
    // Both layers spell the same title. Fade out the centered one before the
    // left-aligned title gains contrast, keeping the overall handoff duration.
    play(copy, [{ opacity: 1 }, { opacity: 0, filter: 'blur(2px)', offset: .52 },
      { opacity: 0 }], 6724, 2200, 'linear');
    const appear = [{ opacity: 0 }, { opacity: 1 }];
    cover.querySelectorAll(':scope > :is(h1,.lede,.eyebrow)').forEach(node => play(node,
      [{ opacity: 0 }, { opacity: 0, offset: .4, easing: fade }, { opacity: 1 }], 6824, 2200, 'linear'));
    for (const node of [cover.querySelector('.slide-foot'), ...document.querySelectorAll('.controls,.masthead')]) {
      play(node, appear, 7224, 1800, 'ease');
    }
    revealTimer = setTimeout(() => {
      revealing = true;
      sync();
    }, 6424);
    play(dialog, [{ opacity: 1 }, { opacity: 0 }], 8663, 361, 'linear').onfinish = finish;
  }

  dialog.addEventListener('click', finish);
  dialog.addEventListener('cancel', event => { event.preventDefault(); finish(); });
  dialog.addEventListener('keydown', event => {
    if (['ArrowRight', 'ArrowLeft', 'PageDown', 'PageUp', ' ', 'Enter', 'Escape'].includes(event.key)) {
      event.preventDefault();
      event.stopPropagation();
      finish();
    }
  });
  toggle?.addEventListener('click', () => {
    paused = !paused;
    sync();
  });
  film?.addEventListener('error', () => { failed = true; sync(); });
  function hideMissingPoster() {
    poster.hidden = true;
    sync();
  }
  poster?.addEventListener('error', hideMissingPoster);
  if (poster?.complete && !poster.naturalWidth) hideMissingPoster();
  connection?.addEventListener('change', sync);
  return {
    update(visible, initial = false) {
      active = visible;
      if (!active || motion.matches || document.hidden) finish();
      if (visible && initial) start();
      sync();
    }
  };
}
