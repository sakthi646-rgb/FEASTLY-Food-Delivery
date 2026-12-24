/* ==========================================================================
   FEASTLY — HTML5 Canvas Fire Particles & Spark Trails Engine
   Bottom Embers · Converging Streams · Ring Orbit Sparks · Letter Sparks
   ========================================================================== */
(function () {
  window.createFeastlyFireParticles = function (canvas, options = {}) {
    if (!canvas || !canvas.getContext) return null;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const isMobile = window.innerWidth <= 768;
    const isLowCpu = navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4;
    const dpr = isMobile ? 1 : Math.min(window.devicePixelRatio || 1, 1.5);
    const maxEmbers = isMobile || isLowCpu ? 36 : 85;

    let width = window.innerWidth;
    let height = window.innerHeight;
    let logoBox = { x: width * 0.5, y: height * 0.39, r: Math.min(width, height) * 0.12 };

    const particles = [];

    function resize(logoEl) {
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (logoEl) {
        const rect = logoEl.getBoundingClientRect();
        if (rect.width > 10) {
          logoBox = {
            x: rect.left + rect.width * 0.5,
            y: rect.top + rect.height * 0.5,
            r: rect.width * 0.45,
          };
          return;
        }
      }
      logoBox = { x: width * 0.5, y: height * 0.39, r: isMobile ? 56 : 74 };
    }

    function spawnBottomEmber(randomY = false) {
      return {
        kind: 'ember',
        x: Math.random() * width,
        y: randomY ? height * (0.45 + Math.random() * 0.55) : height + 10,
        vx: (Math.random() - 0.5) * 32,
        vy: -(38 + Math.random() * 92),
        r: 1.0 + Math.random() * 2.4,
        life: randomY ? Math.random() * 1.5 : 0,
        maxLife: 1.6 + Math.random() * 2.2,
        alpha: 0.35 + Math.random() * 0.65,
        wobble: Math.random() * Math.PI * 2,
      };
    }

    function spawnStreamSpark(side, progress) {
      const targetX = logoBox.x;
      const targetY = logoBox.y;
      const startX = side < 0 ? width * 0.08 : width * 0.92;
      const startY = height * 0.85;
      const px = startX + (targetX - startX) * progress + (Math.random() - 0.5) * 28;
      const py = startY + (targetY - startY) * Math.pow(progress, 0.85) + (Math.random() - 0.5) * 24;
      return {
        kind: 'spark',
        x: px,
        y: py,
        px,
        py,
        vx: (targetX - startX) * 0.38 + (Math.random() - 0.5) * 80,
        vy: (targetY - startY) * 0.38 - Math.random() * 70,
        r: 1.2 + Math.random() * 2.2,
        life: 0,
        maxLife: 0.55 + Math.random() * 0.65,
        alpha: 0.85,
        wobble: Math.random() * 6.28,
      };
    }

    function spawnRingSpark(angleRad) {
      const sx = logoBox.x + Math.sin(angleRad) * logoBox.r;
      const sy = logoBox.y - Math.cos(angleRad) * logoBox.r;
      const tangX = Math.cos(angleRad) * 55;
      const tangY = Math.sin(angleRad) * 55;
      return {
        kind: 'spark',
        x: sx,
        y: sy,
        px: sx,
        py: sy,
        vx: tangX + (Math.random() - 0.5) * 35,
        vy: tangY - 30 - Math.random() * 45,
        r: 1.1 + Math.random() * 2.0,
        life: 0,
        maxLife: 0.5 + Math.random() * 0.6,
        alpha: 0.8,
        wobble: 0,
      };
    }

    function burstAt(x, y, count = 12, speed = 150) {
      const n = isMobile ? Math.max(4, Math.floor(count * 0.5)) : count;
      for (let i = 0; i < n; i++) {
        const ang = Math.random() * Math.PI * 2;
        const spd = speed * (0.35 + Math.random() * 0.85);
        particles.push({
          kind: 'spark',
          x,
          y,
          px: x,
          py: y,
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd - 35,
          r: 1.2 + Math.random() * 2.4,
          life: 0,
          maxLife: 0.65 + Math.random() * 0.85,
          alpha: 0.92,
          wobble: Math.random() * 6.28,
        });
      }
    }

    function burstLogoDissolve() {
      const total = isMobile ? 35 : 85;
      for (let i = 0; i < total; i++) {
        const ang = Math.random() * Math.PI * 2;
        const rad = logoBox.r * (0.4 + Math.random() * 0.75);
        const x = logoBox.x + Math.cos(ang) * rad;
        const y = logoBox.y + Math.sin(ang) * rad;
        particles.push({
          kind: 'spark',
          x,
          y,
          px: x,
          py: y,
          vx: Math.cos(ang) * (40 + Math.random() * 90),
          vy: -(60 + Math.random() * 140),
          r: 1.3 + Math.random() * 2.5,
          life: 0,
          maxLife: 0.9 + Math.random() * 0.9,
          alpha: 0.95,
          wobble: Math.random() * 6.28,
        });
      }
    }

    for (let i = 0; i < maxEmbers; i++) {
      particles.push(spawnBottomEmber(true));
    }

    function updateAndDraw(dt, state) {
      ctx.clearRect(0, 0, width, height);

      // Optional 2D fire glow fallback if Three.js/WebGL is inactive
      if (options.useCanvasBackdrop && state.charcoal + state.streams + state.ringBurn > 0.05) {
        const g = ctx.createRadialGradient(logoBox.x, logoBox.y, 6, logoBox.x, logoBox.y, Math.max(logoBox.r * 2.8, 120));
        const glowAmt = Math.min(0.55, (state.ringBurn * 0.45 + state.streams * 0.35) * (1 - state.dissolve));
        g.addColorStop(0, `rgba(255, 179, 0, ${glowAmt})`);
        g.addColorStop(0.45, `rgba(255, 89, 0, ${glowAmt * 0.7})`);
        g.addColorStop(0.8, `rgba(160, 0, 18, ${glowAmt * 0.35})`);
        g.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, width, height);
      }

      // Emit stream sparks during Scene 2
      if (state.streams > 0.04 && state.streams < 0.98 && state.ringProgress < 0.25) {
        const emitCount = isMobile ? 1 : 2;
        for (let k = 0; k < emitCount; k++) {
          particles.push(spawnStreamSpark(-1, state.streams));
          particles.push(spawnStreamSpark(1, state.streams));
        }
      }

      // Emit circular ring sparks during Scene 3-5
      if (state.ringBurn > 0.15 && state.dissolve < 0.6) {
        if (state.ringProgress > 0.05 && state.ringProgress < 0.99) {
          particles.push(spawnRingSpark(state.ringProgress * Math.PI * 2));
        } else if (Math.random() < (isMobile ? 0.35 : 0.65)) {
          particles.push(spawnRingSpark(Math.random() * Math.PI * 2));
        }
      }

      const activeEmbers = particles.filter((p) => p.kind === 'ember').length;
      if (activeEmbers < maxEmbers && state.dissolve < 0.85) {
        particles.push(spawnBottomEmber(false));
      }

      for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        p.life += dt;
        if (p.life >= p.maxLife || p.y < -30) {
          particles.splice(i, 1);
          continue;
        }

        p.px = p.x;
        p.py = p.y;
        p.wobble += dt * 4.5;
        p.x += (p.vx + Math.sin(p.wobble) * 14) * dt;
        p.y += p.vy * dt;

        const lifeRatio = p.life / p.maxLife;
        const fade = Math.sin(lifeRatio * Math.PI) * p.alpha * (1 - state.dissolve * 0.45);
        if (fade <= 0.01) continue;

        if (p.kind === 'spark') {
          ctx.beginPath();
          ctx.strokeStyle = `rgba(255, 213, 128, ${fade})`;
          ctx.lineWidth = Math.max(1, p.r * 0.85);
          ctx.lineCap = 'round';
          ctx.moveTo(p.px, p.py);
          ctx.lineTo(p.x, p.y);
          ctx.stroke();
        }

        const rad = p.r * 3.0;
        const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, rad);
        grad.addColorStop(0, `rgba(255, 243, 220, ${fade})`);
        grad.addColorStop(0.35, `rgba(255, 179, 0, ${fade * 0.9})`);
        grad.addColorStop(0.7, `rgba(255, 89, 0, ${fade * 0.52})`);
        grad.addColorStop(1, 'rgba(160, 0, 18, 0)');
        ctx.beginPath();
        ctx.fillStyle = grad;
        ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    function clear() {
      particles.length = 0;
      ctx.clearRect(0, 0, width, height);
    }

    return { resize, burstAt, burstLogoDissolve, updateAndDraw, clear };
  };
})();
