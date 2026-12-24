/* ==========================================================================
   FEASTLY — 6-Second Fire Logo Formation Intro Controller
   6 Synchronized Scenes · Three.js Shaders · Canvas Particles · SVG Paths · GSAP
   ========================================================================== */
(function () {
  const SESSION_KEY = 'feastly_fire_intro_seen_v1';
  const TOTAL_DURATION = 6.0;

  const prefersReduced = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function hasSeenIntro() {
    try {
      return sessionStorage.getItem(SESSION_KEY) === '1';
    } catch (e) {
      return false;
    }
  }

  function markIntroSeen() {
    try {
      sessionStorage.setItem(SESSION_KEY, '1');
    } catch (e) {}
  }

  function lockScroll() {
    document.documentElement.classList.add('intro-locked');
  }

  function unlockScroll() {
    document.documentElement.classList.remove('intro-locked');
  }

  function setupSvgStrokePath(el) {
    if (!el || typeof el.getTotalLength !== 'function') return 0;
    const len = el.getTotalLength();
    el.style.strokeDasharray = `${len}`;
    el.style.strokeDashoffset = `${len}`;
    return len;
  }

  function createIntroSession(overlay) {
    lockScroll();

    let disposed = false;
    let rafId = null;
    let tl = null;
    let safetyTimer = null;
    let isPaused = false;
    let pauseStart = 0;
    let pauseOffset = 0;

    const webglCanvas = overlay.querySelector('#feastly-intro-webgl');
    const particleCanvas = overlay.querySelector('#feastly-intro-particles');
    const skipBtn = overlay.querySelector('#intro-skip-btn');
    const logoWrap = overlay.querySelector('#intro-logo-wrap');
    const logoAura = overlay.querySelector('#intro-logo-aura');
    const backing = overlay.querySelector('#intro-logo-backing');
    const ring = overlay.querySelector('#intro-logo-ring');
    const flameOuter = overlay.querySelector('#intro-logo-flame-outer');
    const flameInner = overlay.querySelector('#intro-logo-flame-inner');
    const baseline = overlay.querySelector('#intro-logo-baseline');
    const titleSheen = overlay.querySelector('#intro-title-sheen');
    const letters = Array.from(overlay.querySelectorAll('.intro-letter'));
    const taglineRow = overlay.querySelector('#intro-tagline-row');
    const taglineLines = Array.from(overlay.querySelectorAll('.intro-tagline-line'));

    // Prepare SVG path stroke lengths for progressive fire drawing
    setupSvgStrokePath(ring);
    setupSvgStrokePath(flameOuter);
    setupSvgStrokePath(baseline);

    const state = {
      smoke: 0.0,
      charcoal: 0.0,
      streams: 0.0,
      ringProgress: 0.0,
      ringBurn: 0.0,
      coreFlame: 0.0,
      distort: 0.0,
      dissolve: 0.0,
    };

    // 1. Initialize Three.js WebGL Fire Shader Stage (if supported)
    let shaderStage = null;
    if (typeof window.createFeastlyFireShaderStage === 'function') {
      shaderStage = window.createFeastlyFireShaderStage(webglCanvas);
    }
    if (!shaderStage) {
      overlay.classList.add('use-fallback');
      if (webglCanvas) webglCanvas.style.display = 'none';
    }

    // 2. Initialize HTML5 Canvas Particle System
    let particleEngine = null;
    if (typeof window.createFeastlyFireParticles === 'function') {
      particleEngine = window.createFeastlyFireParticles(particleCanvas, {
        useCanvasBackdrop: !shaderStage,
      });
    }

    function handleResize() {
      if (disposed) return;
      if (shaderStage) shaderStage.resize(logoWrap);
      if (particleEngine) particleEngine.resize(logoWrap);
    }
    handleResize();
    window.addEventListener('resize', handleResize, { passive: true });

    // 3. Complete Resource Disposal
    function dispose() {
      if (disposed) return;
      disposed = true;
      if (safetyTimer) {
        clearTimeout(safetyTimer);
        safetyTimer = null;
      }
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (tl && typeof tl.kill === 'function') {
        tl.kill();
        tl = null;
      }
      window.removeEventListener('resize', handleResize);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      document.removeEventListener('keydown', onKeyDown);

      if (shaderStage) {
        shaderStage.dispose();
        shaderStage = null;
      }
      if (particleEngine) {
        particleEngine.clear();
        particleEngine = null;
      }
      unlockScroll();
    }

    function exitIntro(immediate = false) {
      if (overlay.dataset.dismissed) return;
      overlay.dataset.dismissed = '1';
      markIntroSeen();

      if (immediate) {
        dispose();
        overlay.remove();
        return;
      }

      overlay.classList.add('intro-dissolve-exit');
      setTimeout(() => {
        dispose();
        overlay.remove();
      }, 820);
    }

    function onKeyDown(e) {
      if (e.key === 'Escape') {
        exitIntro(true);
      }
    }
    document.addEventListener('keydown', onKeyDown);

    if (skipBtn) {
      skipBtn.addEventListener('click', () => exitIntro(true));
    }

    // 4. Visibility Pause
    function onVisibilityChange() {
      if (document.hidden) {
        isPaused = true;
        pauseStart = performance.now();
        if (tl && typeof tl.pause === 'function') tl.pause();
      } else if (isPaused) {
        isPaused = false;
        pauseOffset += performance.now() - pauseStart;
        lastPerf = performance.now();
        if (tl && typeof tl.resume === 'function') tl.resume();
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange);

    // 5. Render Loop (60+ FPS, delta-time independent)
    const startPerf = performance.now();
    let lastPerf = startPerf;

    function tick(now) {
      if (disposed) return;
      rafId = requestAnimationFrame(tick);
      if (isPaused) return;

      const dt = Math.min((now - lastPerf) / 1000, 0.05);
      lastPerf = now;
      const elapsed = (now - startPerf - pauseOffset) / 1000;

      // Fallback progression if GSAP is unavailable
      if (!tl) {
        if (elapsed < 0.8) {
          const t = elapsed / 0.8;
          state.smoke = 0.65 * t;
          state.charcoal = 0.7 * t;
        } else if (elapsed < 1.8) {
          const t = (elapsed - 0.8) / 1.0;
          state.smoke = 0.75;
          state.charcoal = 0.9;
          state.streams = t;
          state.distort = 0.85 * t;
        } else if (elapsed < 3.0) {
          const t = (elapsed - 1.8) / 1.2;
          state.streams = 1;
          state.ringProgress = t;
          state.ringBurn = Math.min(1, t * 1.4);
          state.coreFlame = t;
          if (ring) {
            ring.style.opacity = '1';
            ring.style.strokeDashoffset = `${parseFloat(ring.style.strokeDasharray || 0) * (1 - t)}`;
          }
          if (t > 0.45 && flameOuter) {
            flameOuter.style.opacity = '1';
            flameOuter.style.strokeDashoffset = '0';
            flameOuter.setAttribute('fill-opacity', '1');
            if (flameInner) flameInner.style.opacity = '1';
            if (flameInner) flameInner.setAttribute('fill-opacity', '0.78');
          }
          if (t > 0.7 && baseline) {
            baseline.style.opacity = '1';
            baseline.style.strokeDashoffset = '0';
          }
        } else if (elapsed < 4.2) {
          const t = (elapsed - 3.0) / 1.2;
          letters.forEach((ltr, idx) => {
            if (t >= idx / letters.length) {
              ltr.style.opacity = '1';
              ltr.style.clipPath = 'inset(0 0% 0 0)';
              ltr.style.transform = 'translateY(0)';
              ltr.classList.add('is-forged');
            }
          });
        } else if (elapsed < 5.2) {
          if (taglineRow) taglineRow.style.opacity = '1';
          taglineLines.forEach((ln) => (ln.style.transform = 'scaleX(1)'));
        } else {
          const t = Math.min((elapsed - 5.2) / 0.8, 1);
          state.dissolve = t;
          if (elapsed >= TOTAL_DURATION) {
            exitIntro(false);
            return;
          }
        }
      }

      if (shaderStage) shaderStage.render(elapsed, state);
      if (particleEngine) particleEngine.updateAndDraw(dt, state);
    }

    rafId = requestAnimationFrame(tick);

    // 6. Synchronized 6-Scene GSAP Timeline (0.0s -> 6.0s)
    if (typeof gsap !== 'undefined') {
      tl = gsap.timeline({
        onComplete: () => exitIntro(false),
      });

      // SCENE 1 — DARKNESS (0.0 - 0.8s)
      // Black screen, subtle crimson smoke, bottom embers & charcoal awaken
      tl.to(state, { smoke: 0.72, charcoal: 0.85, duration: 0.75, ease: 'power2.out' }, 0.05);

      // SCENE 2 — FIRE IGNITION (0.8 - 1.8s)
      // Two opposing streams of fire travel from left & right sides toward center
      tl.to(
        state,
        {
          streams: 1.0,
          distort: 0.9,
          charcoal: 1.0,
          smoke: 0.82,
          duration: 1.0,
          ease: 'power2.inOut',
        },
        0.8
      );

      // SCENE 3 — CIRCULAR LOGO FORMATION (1.8 - 3.0s)
      // Streams meet at center, form circular golden ring, flame symbol & baseline emerge inside
      tl.to(state, { ringProgress: 1.0, ringBurn: 1.05, duration: 0.95, ease: 'power2.inOut' }, 1.8)
        .to(state, { coreFlame: 1.0, distort: 0.55, duration: 0.75, ease: 'power2.out' }, 2.0)
        .set([ring, backing], { opacity: 1 }, 1.82)
        .to(ring, { strokeDashoffset: 0, duration: 0.92, ease: 'power2.inOut' }, 1.82)
        .to(logoAura, { opacity: 0.95, scale: 1.08, duration: 0.85, ease: 'power2.out' }, 1.9)
        .set(flameOuter, { opacity: 1 }, 2.15)
        .to(flameOuter, { strokeDashoffset: 0, duration: 0.65, ease: 'power2.out' }, 2.15)
        .to(flameOuter, { attr: { 'fill-opacity': 1 }, duration: 0.45, ease: 'power1.out' }, 2.45)
        .set(flameInner, { opacity: 1 }, 2.48)
        .to(flameInner, { attr: { 'fill-opacity': 0.78 }, duration: 0.35 }, 2.48)
        .set(baseline, { opacity: 1 }, 2.58)
        .to(baseline, { strokeDashoffset: 0, duration: 0.4, ease: 'power2.out' }, 2.58);

      // SCENE 4 — FEASTLY TITLE REVEAL (3.0 - 4.2s)
      // Left-to-right burning-edge letter reveal with spark bursts & metallic sheen
      letters.forEach((ltr, idx) => {
        const tAt = 3.0 + idx * 0.14;
        tl.to(
          ltr,
          {
            opacity: 1,
            y: 0,
            clipPath: 'inset(0 0% 0 0)',
            duration: 0.36,
            ease: 'power2.out',
            onStart: () => {
              if (particleEngine) {
                const r = ltr.getBoundingClientRect();
                if (r.width > 0) {
                  particleEngine.burstAt(r.left + r.width * 0.5, r.top + r.height * 0.5, 10, 140);
                }
              }
            },
            onComplete: () => ltr.classList.add('is-forged'),
          },
          tAt
        );
      });

      if (titleSheen) {
        tl.set(titleSheen, { opacity: 0.9 }, 3.82)
          .to(titleSheen, { x: '130%', duration: 0.58, ease: 'power2.inOut' }, 3.82)
          .to(titleSheen, { opacity: 0, duration: 0.15 }, 4.28);
      }

      // SCENE 5 — TAGLINE REVEAL (4.2 - 5.2s)
      // Cravings Delivered. + thin glowing golden side lines
      tl.to(taglineRow, { opacity: 1, duration: 0.65, ease: 'power2.out' }, 4.2)
        .to(taglineLines, { scaleX: 1, duration: 0.75, ease: 'power2.out' }, 4.25)
        .to(state, { ringBurn: 0.85, coreFlame: 0.68, distort: 0.25, duration: 0.8 }, 4.3);

      // SCENE 6 — HOMEPAGE TRANSITION (5.2 - 6.0s)
      // Dissolve logo into glowing sparks, reduce flame intensity, fade cleanly
      tl.call(
        () => {
          if (particleEngine) particleEngine.burstLogoDissolve();
        },
        [],
        5.2
      )
        .to(
          state,
          {
            dissolve: 1.0,
            ringBurn: 0.08,
            coreFlame: 0.05,
            smoke: 0.1,
            charcoal: 0.1,
            duration: 0.75,
            ease: 'power2.inOut',
          },
          5.2
        )
        .to(logoWrap, { opacity: 0.08, duration: 0.65, ease: 'power2.in' }, 5.25)
        .to(letters, { opacity: 0.08, duration: 0.6, ease: 'power2.in' }, 5.3)
        .to(taglineRow, { opacity: 0.08, duration: 0.55, ease: 'power2.in' }, 5.32);
    }

    // Safety Timeout Fallback: guarantees website is never permanently blocked
    safetyTimer = setTimeout(() => {
      exitIntro(false);
    }, (TOTAL_DURATION + 1.4) * 1000);

    return {
      skip: () => exitIntro(true),
      dispose,
    };
  }

  let activeController = null;

  function launchIntro(force = false) {
    if (prefersReduced()) {
      const reducedEl = document.getElementById('feastly-intro-overlay');
      if (reducedEl) reducedEl.remove();
      unlockScroll();
      return;
    }
    if (!force && hasSeenIntro()) {
      const seenEl = document.getElementById('feastly-intro-overlay');
      if (seenEl) seenEl.remove();
      unlockScroll();
      return;
    }

    let overlay = document.getElementById('feastly-intro-overlay');
    if (force && overlay) {
      overlay.remove();
      overlay = null;
    }
    if (activeController) {
      activeController.dispose();
      activeController = null;
    }

    if (!overlay) {
      const tpl = document.getElementById('feastly-intro-template');
      if (!tpl) {
        unlockScroll();
        return;
      }
      document.body.prepend(tpl.content.cloneNode(true));
      overlay = document.getElementById('feastly-intro-overlay');
    }

    if (overlay) {
      activeController = createIntroSession(overlay);
    } else {
      unlockScroll();
    }
  }

  window.FeastlyIntro = {
    playIfNeeded: () => launchIntro(false),
    replay: () => {
      try {
        sessionStorage.removeItem(SESSION_KEY);
      } catch (e) {}
      launchIntro(true);
    },
    skip: () => {
      if (activeController) activeController.skip();
    },
  };

  if (document.body.dataset.enableAutoIntro === '1') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', () => launchIntro(false), { once: true });
    } else {
      launchIntro(false);
    }
  } else {
    unlockScroll();
  }
})();
