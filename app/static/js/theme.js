/* ==========================================================================
   FEASTLY — Global Fire Theme Controller
   Handles Replay Intro controls, button loading states, & Chart.js defaults.
   ========================================================================== */
(function () {
  // Configure global Chart.js fire-theme defaults
  if (typeof Chart !== 'undefined') {
    Chart.defaults.color = '#B8B1AA';
    Chart.defaults.borderColor = 'rgba(255, 176, 0, 0.1)';
    Chart.defaults.font.family = "'Inter', -apple-system, BlinkMacSystemFont, sans-serif";
  }

  // Expose helper to build molten orange-gold canvas gradients for Chart.js
  window.createFireChartGradient = function (ctx, chartArea) {
    if (!ctx || !chartArea) return '#FF4500';
    const grad = ctx.createLinearGradient(0, chartArea.bottom, 0, chartArea.top);
    grad.addColorStop(0, 'rgba(217, 24, 0, 0.78)');
    grad.addColorStop(0.55, 'rgba(255, 69, 0, 0.92)');
    grad.addColorStop(1, 'rgba(255, 176, 0, 0.98)');
    return grad;
  };

  window.createFireAreaGradient = function (ctx, chartArea) {
    if (!ctx || !chartArea) return 'rgba(255, 69, 0, 0.2)';
    const grad = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
    grad.addColorStop(0, 'rgba(255, 176, 0, 0.38)');
    grad.addColorStop(0.55, 'rgba(255, 69, 0, 0.18)');
    grad.addColorStop(1, 'rgba(80, 10, 0, 0.02)');
    return grad;
  };

  document.addEventListener('DOMContentLoaded', () => {
    // Replay Intro buttons (in settings, footer, or anywhere marked [data-replay-intro])
    document.addEventListener('click', (e) => {
      const replayBtn = e.target.closest('[data-replay-intro]');
      if (!replayBtn) return;
      e.preventDefault();
      if (window.FeastlyIntro && typeof window.FeastlyIntro.replay === 'function') {
        window.FeastlyIntro.replay();
      }
    });

    // Subtle animated loading state on form submit buttons
    document.addEventListener('submit', (e) => {
      const form = e.target;
      if (!form || form.hasAttribute('data-no-loading')) return;
      const submitBtn = form.querySelector('button[type="submit"].btn-flame, button[type="submit"].btn-gold-outline');
      if (submitBtn && !submitBtn.classList.contains('is-loading')) {
        submitBtn.classList.add('is-loading');
        setTimeout(() => {
          submitBtn.classList.remove('is-loading');
        }, 5000);
      }
    });
  });
})();
