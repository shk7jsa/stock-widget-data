(() => {
  'use strict';
  const slides = [...document.querySelectorAll('[data-slide]')];
  const previous = document.querySelector('#previous');
  const next = document.querySelector('#next');
  const progress = document.querySelector('#progress');
  const notes = document.querySelector('#notes');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const opening = window.createOpening?.(slides[0], motion) || { update() {} };
  const interactive = 'a,button,input,textarea,select,label,summary,details,iframe,video,audio,[contenteditable]:not([contenteditable="false"]),[role="button"],[data-no-advance]';
  let active = 0;
  let effects = [];
  let countFrame;
  let counts = [];
  let pointer = null;
  let printing = false;
  let timerStarted = null;
  let elapsed = 0;
  let timerInterval = null;
  const timerButton = document.querySelector('#timer-toggle');

  function cancelEffects() {
    effects.forEach(effect => effect.cancel());
    effects = [];
    cancelAnimationFrame(countFrame);
    counts.forEach(({ node, text }) => { node.textContent = text; });
    counts = [];
  }

  function reveal(slide) {
    // Leave the heading and frame fixed. Build up the supporting evidence.
    function move(node, duration, delay = 0, opacity = .5, y = 0) {
      if (!node?.animate) return;
      effects.push(node.animate([
        { opacity, transform: `translateY(${y}px)` },
        { opacity: 1, transform: 'none' }
      ], { duration, delay, easing: 'cubic-bezier(.16,1,.3,1)', fill: 'backwards' }));
    }
    move(progress, 240, 0, .4);
    move(slide.querySelector('.eyebrow'), 240);
    slide.querySelectorAll('.comparison > *, .lede, .slide-foot').forEach((node, i) => move(node, 360, i * 150, 0));
    slide.querySelectorAll('.story-list > li, [data-step]').forEach((node, i) => move(node, 630, i * 82.5, .55, 9));
    slide.querySelectorAll('.pipeline > div').forEach((node, i) => move(node, 350, 650 + i * 200, .12, 10));
    slide.querySelectorAll('.pipeline > b').forEach((node, i) => move(node, 350, 650 + i * 200, 0));

    counts = [...slide.querySelectorAll('[data-count]')].map(node => ({
      node, text: node.textContent, value: Number(node.textContent)
    })).filter(({ value, text }) => Number.isSafeInteger(value) && value >= 0 && text.trim());
    if (!counts.length) return;
    const started = performance.now();
    function paint(now) {
      const t = Math.max(0, Math.min(1, (now - started) / 1500));
      counts.forEach(({ node, text, value }) => {
        node.textContent = t === 1 ? text : String(Math.floor(value * t * (2 - t)));
      });
      if (t < 1) countFrame = requestAnimationFrame(paint);
    }
    paint(started);
  }
  function indexFromHash() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return 0; }
    const index = slides.findIndex(slide => slide.id === id);
    return index < 0 ? 0 : index;
  }
  function show(index, { updateHash = true, focus = true, initial = false, animate = true } = {}) {
    cancelEffects();
    const previousIndex = active;
    active = Math.max(0, Math.min(slides.length - 1, index));
    slides.forEach((slide, i) => {
      slide.hidden = i !== active;
      slide.inert = i !== active;
    });
    const slide = slides[active];
    slide.scrollTop = 0;
    progress.value = `${active + 1} / ${slides.length}`;
    previous.disabled = active === 0;
    next.disabled = active === slides.length - 1;
    document.querySelector('#notes-content').textContent = slide.querySelector('[data-notes]').textContent.trim();
    if (updateHash && location.hash !== `#${slide.id}`) history.pushState(null, '', `#${slide.id}`);
    if (focus) slide.querySelector('h1,h2').focus({ preventScroll: true });
    opening.update(active === 0 && !printing, initial);
    const canAnimate = animate && !motion.matches && !document.hidden && !printing &&
      !slide.hasAttribute('data-static');
    if (canAnimate && !initial && previousIndex !== active && slide.animate) {
      const direction = active > previousIndex ? 1 : -1;
      effects.push(slide.animate([
        { opacity: .35, transform: `translateX(${direction * 8}px)` },
        { opacity: 1, transform: 'none' }
      ], { duration: 320, easing: 'cubic-bezier(.2,.65,.25,1)' }));
    }
    if (canAnimate && active > 0) reveal(slide);
  }
  previous.addEventListener('click', () => show(active - 1));
  next.addEventListener('click', () => show(active + 1));
  document.querySelector('#notes-toggle').addEventListener('click', () => notes.showModal());
  document.querySelector('#theme-toggle').addEventListener('click', event => {
    const dark = document.documentElement.dataset.theme !== 'dark';
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    event.currentTarget.setAttribute('aria-pressed', String(dark));
    event.currentTarget.textContent = dark ? '밝은 테마' : '어두운 테마';
  });
  function renderTimer() {
    const seconds = Math.floor((elapsed + (timerStarted === null ? 0 : performance.now() - timerStarted)) / 1000);
    timerButton.textContent = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
  }
  function toggleTimer() {
    if (timerStarted === null) {
      timerStarted = performance.now();
      timerInterval = setInterval(renderTimer, 250);
    } else {
      elapsed += performance.now() - timerStarted;
      timerStarted = null;
      clearInterval(timerInterval);
      timerInterval = null;
    }
    timerButton.setAttribute('aria-pressed', String(timerStarted !== null));
    renderTimer();
  }
  function resetTimer() {
    elapsed = 0;
    if (timerStarted !== null) timerStarted = performance.now();
    renderTimer();
  }
  timerButton.addEventListener('click', toggleTimer);
  document.querySelector('#timer-reset').addEventListener('click', resetTimer);
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || notes.open || event.target.closest(interactive)) return;
    const actions = {
      ArrowRight: () => show(active + 1), PageDown: () => show(active + 1), ' ': () => show(active + 1),
      ArrowLeft: () => show(active - 1), PageUp: () => show(active - 1),
      Home: () => show(0), End: () => show(slides.length - 1),
      n: () => notes.showModal(), t: toggleTimer, r: resetTimer,
      f: () => {
        const request = document.fullscreenElement ? document.exitFullscreen?.() : document.documentElement.requestFullscreen?.();
        request?.catch(() => {});
      }
    };
    const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (action) { event.preventDefault(); action(); }
  });
  document.querySelector('#deck').addEventListener('pointerdown', event => {
    pointer = event.button === 0 && !event.target.closest(interactive)
      ? { x: event.clientX, y: event.clientY, id: event.pointerId } : null;
  });
  document.querySelector('#deck').addEventListener('pointerup', event => {
    const start = pointer;
    pointer = null;
    if (!start || start.id !== event.pointerId || notes.open || event.target.closest(interactive)) return;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > 8 || !getSelection().isCollapsed) return;
    show(active + 1);
  });
  document.addEventListener('pointercancel', () => { pointer = null; });
  window.addEventListener('hashchange', () => show(indexFromHash(), { updateHash: false }));
  function syncMotion() {
    cancelEffects();
    opening.update(active === 0 && !printing);
  }
  document.addEventListener('visibilitychange', syncMotion);
  motion.addEventListener('change', syncMotion);
  window.addEventListener('beforeprint', () => {
    printing = true;
    syncMotion();
    slides.forEach(slide => { slide.inert = false; });
  });
  window.addEventListener('afterprint', () => { printing = false; show(active, { updateHash: false, focus: false, animate: false }); });
  window.addEventListener('pagehide', () => { opening.update(false); cancelEffects(); clearInterval(timerInterval); });
  window.addEventListener('pageshow', event => {
    if (event.persisted) syncMotion();
    if (event.persisted && timerStarted !== null) timerInterval = setInterval(renderTimer, 250);
  });
  document.body.classList.add('enhanced');
  show(indexFromHash(), { updateHash: false, focus: false, initial: true });
})();
