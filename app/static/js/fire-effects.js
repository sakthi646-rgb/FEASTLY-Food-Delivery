/* ==========================================================================
   FEASTLY — Ambient Fire & Ember Particle Effects
   Powers hero embers and subtle order-tracking / dashboard atmosphere.
   Respects prefers-reduced-motion, caps DPR, scales by viewport, pauses on hide.
   ========================================================================== */
(function () {
  const prefersReduced =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (prefersReduced) return;

  function initEmberCanvas(canvasId, options = {}) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !canvas.getContext) return null;

    const ctx = canvas.getContext('2d');
    const isMobile = window.innerWidth <= 768;
    const count = isMobile ? (options.mobileCount || 14) : (options.desktopCount || 34);
    const dpr = isMobile ? 1 : Math.min(window.devicePixelRatio || 1, 1.5);
    const speedScale = options.speedScale || 1.0;
    const maxAlpha = options.maxAlpha || 0.72;

    let width = 0;
    let height = 0;
    let rafId = null;
    let paused = document.hidden;
    let lastTime = performance.now();

    function resize() {
      const rect = canvas.parentElement ? canvas.parentElement.getBoundingClientRect() : null;
      width = rect && rect.width > 0 ? rect.width : window.innerWidth;
      height = rect && rect.height > 0 ? rect.height : 540;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function createParticle(randomY = false) {
      return {
        x: Math.random() * (width || window.innerWidth),
        y: randomY ? Math.random() * (height || 540) : (height || 540) + 12,
        vx: (Math.random() - 0.5) * 0.45 * speedScale,
        vy: -(0.45 + Math.random() * 1.15) * speedScale,
        r: 1.0 + Math.random() * 2.1,
        alpha: (0.25 + Math.random() * 0.65) * maxAlpha,
        phase: Math.random() * Math.PI * 2,
        warmth: Math.random(),
      };
    }

    resize();
    const particles = Array.from({ length: count }, () => createParticle(true));
    window.addEventListener('resize', resize, { passive: true });

    function step(now) {
      rafId = requestAnimationFrame(step);
      if (paused) return;

      const dt = Math.min((now - lastTime) / 16.667, 2.5);
      lastTime = now;

      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.phase += 0.035 * dt;
        p.x += (p.vx + Math.sin(p.phase) * 0.25) * dt;
        p.y += p.vy * dt;

        if (p.y < -14 || p.x < -20 || p.x > width + 20) {
          particles[i] = createParticle(false);
          continue;
        }

        const heightRatio = Math.max(0, Math.min(1, p.y / Math.max(height, 1)));
        const fade = p.alpha * Math.min(1, heightRatio * 1.6) * (1 - Math.max(0, 0.18 - heightRatio) * 4);
        if (fade <= 0.01) continue;

        const r = p.r * 3.0;
        const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
        if (p.warmth > 0.55) {
          grad.addColorStop(0, `rgba(255, 244, 223, ${fade})`);
          grad.addColorStop(0.45, `rgba(255, 176, 0, ${fade * 0.85})`);
        } else {
          grad.addColorStop(0, `rgba(255, 176, 0, ${fade})`);
          grad.addColorStop(0.45, `rgba(255, 69, 0, ${fade * 0.85})`);
        }
        grad.addColorStop(1, 'rgba(217, 24, 0, 0)');

        ctx.beginPath();
        ctx.fillStyle = grad;
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    document.addEventListener('visibilitychange', () => {
      paused = document.hidden;
      if (!paused) lastTime = performance.now();
    });

    rafId = requestAnimationFrame(step);
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }

  document.addEventListener('DOMContentLoaded', () => {
    initEmberCanvas('hero-ember-canvas', {
      mobileCount: 14,
      desktopCount: 36,
      speedScale: 1.0,
      maxAlpha: 0.82,
    });

    // Subtle micro-embers on dashboards without obscuring business tables/charts
    initEmberCanvas('dashboard-ember-canvas', {
      mobileCount: 6,
      desktopCount: 14,
      speedScale: 0.65,
      maxAlpha: 0.35,
    });
  });
})();
