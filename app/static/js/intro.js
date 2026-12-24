/* ============================================================
   FEASTLY Cinematic 3-Second Logo Intro Controller
   Plays once per browser session, respects prefers-reduced-motion,
   and guarantees non-blocking fallback.
   ============================================================ */
(function () {
  const overlay = document.getElementById('feastly-intro-overlay');
  if (!overlay) return;

  const SESSION_KEY = 'feastly_intro_seen_v1';
  const prefersReduced =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function dismissIntro() {
    if (overlay.dataset.dismissed) return;
    overlay.dataset.dismissed = '1';
    try {
      sessionStorage.setItem(SESSION_KEY, '1');
    } catch (e) {}
    overlay.classList.add('intro-zoom-exit');
    setTimeout(() => {
      overlay.remove();
    }, 750);
  }

  let alreadySeen = false;
  try {
    alreadySeen = sessionStorage.getItem(SESSION_KEY) === '1';
  } catch (e) {}

  if (prefersReduced || alreadySeen) {
    overlay.remove();
    return;
  }

  const skipBtn = document.getElementById('intro-skip-btn');
  if (skipBtn) {
    skipBtn.addEventListener('click', dismissIntro);
  }

  // Subtle glowing orange particles on canvas
  const canvas = document.getElementById('feastly-intro-canvas');
  if (canvas && canvas.getContext) {
    const ctx = canvas.getContext('2d');
    const resize = () => {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    };
    resize();
    window.addEventListener('resize', resize, { passive: true });

    const particles = Array.from({ length: 28 }, () => ({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      r: 1.4 + Math.random() * 2.8,
      vy: -(0.4 + Math.random() * 0.9),
      vx: (Math.random() - 0.5) * 0.4,
      alpha: 0.25 + Math.random() * 0.55,
    }));

    let rafId = null;
    function tick() {
      if (overlay.dataset.dismissed) {
        if (rafId) cancelAnimationFrame(rafId);
        return;
      }
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.y < -10) p.y = canvas.height + 10;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(255, ${100 + Math.floor(p.r * 25)}, 0, ${p.alpha})`;
        ctx.fill();
      }
      rafId = requestAnimationFrame(tick);
    }
    tick();
  }

  // Auto-transition out after ~3.0 seconds
  setTimeout(dismissIntro, 3000);
})();
