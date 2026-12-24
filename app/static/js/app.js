/* ============================================================
   FEASTLY Interactive Frontend Controller
   Real-Time Cart Synchronization, Request Sequencing,
   Favorites, Coupons, Location Selection, Toasts, & GSAP
   ============================================================ */
(function () {
  if (window.__feastlyAppInitialized) return;
  window.__feastlyAppInitialized = true;

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  window.showFeastlyToast = function (message, variant = 'success') {
    const container = document.getElementById('feastly-toast-container');
    if (!container) return;
    const icon =
      variant === 'danger'
        ? 'bi-exclamation-triangle-fill text-danger'
        : variant === 'warning'
        ? 'bi-info-circle-fill text-warning'
        : 'bi-check-circle-fill text-success';

    const el = document.createElement('div');
    el.className = 'toast feastly-toast align-items-center show mb-2';
    el.setAttribute('role', 'alert');
    el.innerHTML = `
      <div class="d-flex">
        <div class="toast-body d-flex align-items-center gap-2">
          <i class="bi ${icon}"></i>
          <span>${escapeHtml(message)}</span>
        </div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
      </div>`;
    el.querySelector('.btn-close').addEventListener('click', () => el.remove());
    container.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  };

  async function apiPost(url, payload = {}) {
    const resp = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCsrfToken(),
        'X-Requested-With': 'XMLHttpRequest',
      },
      body: JSON.stringify(payload),
    });
    const data = await resp.json().catch(() => ({}));
    return { ok: resp.ok, status: resp.status, data };
  }

  // Serialized mutation queue & sequence guard so rapid clicks never lose updates
  // and older responses never overwrite newer cart state.
  let mutationQueue = Promise.resolve();
  let cartSeq = 0;
  let appliedSeq = 0;

  function enqueueCartMutation(taskFn) {
    const seq = ++cartSeq;
    const run = mutationQueue.then(() => taskFn(seq));
    mutationQueue = run.catch(() => {});
    return run;
  }

  function updateCartBadges(count) {
    const num = Math.max(0, Number(count || 0));
    document.querySelectorAll('.cart-count-badge').forEach((badge) => {
      badge.textContent = String(num);
      badge.classList.toggle('is-zero', num === 0);
    });
  }

  function renderCartSidebar(data) {
    const body = document.getElementById('cart-sidebar-body');
    const footer = document.getElementById('cart-sidebar-footer');
    if (!body) return;

    if (data && data.authenticated === false) {
      body.innerHTML = `
        <div class="text-center py-5 text-secondary">
          <i class="bi bi-bag-heart fs-1 text-warning mb-3 d-block"></i>
          <p class="mb-3">Sign in to save items in your cart and checkout fast.</p>
          <a href="/auth/login" class="btn btn-flame btn-sm">Sign In</a>
        </div>`;
      if (footer) footer.innerHTML = '';
      return;
    }

    const items = Array.isArray(data?.items) ? data.items : [];
    const totals = data?.totals || {
      item_count: 0,
      subtotal: '0.00',
      discount_amount: '0.00',
      delivery_fee: '0.00',
      tax_amount: '0.00',
      platform_fee: '0.00',
      total_amount: '0.00',
    };

    if (items.length === 0) {
      body.innerHTML = `
        <div class="text-center py-5 text-secondary">
          <i class="bi bi-cart-x fs-1 text-warning mb-3 d-block"></i>
          <h6 class="text-white fw-bold">Your cart is empty</h6>
          <p class="small mb-3">Explore our curated restaurants and add your favorite dishes.</p>
          <a href="/restaurants" class="btn btn-flame btn-sm">Browse Restaurants</a>
        </div>`;
      if (footer) footer.innerHTML = '';
      return;
    }

    let html = '';
    if (data.restaurant) {
      html += `<div class="p-2 px-3 rounded-3 mb-3" style="background: rgba(255,69,0,0.14); border: 1px solid rgba(255,69,0,0.34);">
        <small class="text-secondary d-block">Ordering from</small>
        <a href="/restaurant/${encodeURIComponent(data.restaurant.slug)}" class="fw-semibold text-white">${escapeHtml(data.restaurant.name)}</a>
      </div>`;
    }

    for (const item of items) {
      const addonsText = Array.isArray(item.addons) && item.addons.length
        ? item.addons.map((a) => a.name).join(', ')
        : '';
      html += `
        <div class="d-flex gap-2 align-items-center py-2 border-bottom border-secondary border-opacity-25">
          <img src="${escapeHtml(item.image_url || '/static/icons/feastly-mark.svg')}" alt="${escapeHtml(item.name)}" class="rounded-3 flex-shrink-0" style="width:52px;height:52px;object-fit:cover;">
          <div class="flex-grow-1 min-w-0">
            <div class="fw-semibold small text-white text-truncate">${escapeHtml(item.name)}</div>
            ${item.customization ? `<div class="text-secondary text-truncate" style="font-size:0.74rem;">${escapeHtml(item.customization)}</div>` : ''}
            ${addonsText ? `<div class="text-secondary text-truncate" style="font-size:0.74rem;">+ ${escapeHtml(addonsText)}</div>` : ''}
            <div class="text-warning small fw-semibold font-tech">₹${escapeHtml(item.line_total)}</div>
          </div>
          <div class="cart-qty-stepper">
            <button type="button" class="cart-qty-btn" data-cart-action="dec" data-cart-item-id="${item.id}" aria-label="Decrease quantity">-</button>
            <span class="cart-qty-val">${item.quantity}</span>
            <button type="button" class="cart-qty-btn" data-cart-action="inc" data-cart-item-id="${item.id}" aria-label="Increase quantity">+</button>
          </div>
          <button type="button" class="btn btn-outline-danger btn-sm cart-remove-btn" data-cart-action="remove" data-cart-item-id="${item.id}" aria-label="Remove item">
            <i class="bi bi-trash"></i>
          </button>
        </div>`;
    }
    body.innerHTML = html;

    if (footer) {
      const discountRow = Number(totals.discount_amount || 0) > 0
        ? `<div class="d-flex justify-content-between mb-1 small text-success"><span>Discount</span><span>-₹${escapeHtml(totals.discount_amount)}</span></div>`
        : '';
      footer.innerHTML = `
        <div class="d-flex justify-content-between mb-1 small text-secondary">
          <span>Subtotal</span><span class="text-white fw-semibold font-tech">₹${escapeHtml(totals.subtotal)}</span>
        </div>
        ${discountRow}
        <div class="d-flex justify-content-between mb-2 small text-secondary">
          <span>Delivery + Tax + Fee</span><span class="text-white font-tech">₹${(Number(totals.delivery_fee || 0) + Number(totals.tax_amount || 0) + Number(totals.platform_fee || 0)).toFixed(2)}</span>
        </div>
        <div class="d-flex justify-content-between mb-3 fw-bold">
          <span>Total</span><span class="text-warning font-tech">₹${escapeHtml(totals.total_amount)}</span>
        </div>
        <div class="d-grid gap-2">
          <a href="/checkout" class="btn btn-flame">Proceed to Checkout &middot; ₹${escapeHtml(totals.total_amount)}</a>
          <a href="/cart" class="btn btn-gold-outline btn-sm">View Full Cart</a>
        </div>`;
    }
  }

  function renderCartPage(data) {
    const root = document.getElementById('cart-page-root');
    if (!root) return;

    const emptyEl = document.getElementById('cart-empty-state');
    const activeEl = document.getElementById('cart-active-layout');
    const itemsList = document.getElementById('cart-items-list');
    const restLink = document.getElementById('cart-restaurant-link');

    const items = Array.isArray(data?.items) ? data.items : [];
    const totals = data?.totals || {
      item_count: 0,
      subtotal: '0.00',
      discount_amount: '0.00',
      delivery_fee: '0.00',
      tax_amount: '0.00',
      platform_fee: '0.00',
      total_amount: '0.00',
      coupon_code: null,
    };

    if (items.length === 0) {
      if (emptyEl) emptyEl.classList.remove('d-none');
      if (activeEl) activeEl.classList.add('d-none');
      if (itemsList) itemsList.innerHTML = '';
    } else {
      if (emptyEl) emptyEl.classList.add('d-none');
      if (activeEl) activeEl.classList.remove('d-none');

      if (restLink && data.restaurant) {
        restLink.textContent = data.restaurant.name;
        restLink.href = `/restaurant/${encodeURIComponent(data.restaurant.slug)}`;
      }

      if (itemsList) {
        itemsList.innerHTML = items.map((item) => {
          const addonsText = Array.isArray(item.addons) && item.addons.length
            ? item.addons.map((a) => a.name).join(', ')
            : '';
          return `
            <div class="cart-item-row" data-cart-item-id="${item.id}">
              <img src="${escapeHtml(item.image_url || '/static/icons/feastly-mark.svg')}" alt="${escapeHtml(item.name)}" class="cart-item-thumb">
              <div class="cart-item-info">
                <div class="d-flex align-items-center gap-2">
                  <span class="${item.is_veg ? 'veg-dot' : 'nonveg-dot'}"></span>
                  <span class="fw-bold text-white text-truncate">${escapeHtml(item.name)}</span>
                </div>
                ${item.customization ? `<div class="small text-secondary text-truncate">Option: ${escapeHtml(item.customization)}</div>` : ''}
                ${addonsText ? `<div class="small text-secondary text-truncate">Add-ons: ${escapeHtml(addonsText)}</div>` : ''}
                ${item.special_instructions ? `<div class="small text-warning text-truncate">Note: ${escapeHtml(item.special_instructions)}</div>` : ''}
                <div class="small text-secondary mt-1">₹${escapeHtml(item.unit_price)} each</div>
              </div>
              <div class="cart-item-controls-wrap">
                <div class="cart-qty-stepper">
                  <button type="button" class="cart-qty-btn" data-cart-action="dec" data-cart-item-id="${item.id}" aria-label="Decrease quantity of ${escapeHtml(item.name)}">-</button>
                  <span class="cart-qty-val">${item.quantity}</span>
                  <button type="button" class="cart-qty-btn" data-cart-action="inc" data-cart-item-id="${item.id}" aria-label="Increase quantity of ${escapeHtml(item.name)}">+</button>
                </div>
                <div class="cart-item-total">₹${escapeHtml(item.line_total)}</div>
                <button type="button" class="btn btn-outline-danger btn-sm cart-remove-btn" data-cart-action="remove" data-cart-item-id="${item.id}" aria-label="Remove ${escapeHtml(item.name)}" title="Remove item">
                  <i class="bi bi-trash"></i>
                </button>
              </div>
            </div>`;
        }).join('');
      }
    }

    // Update bill summary fields
    const setTxt = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    setTxt('bill-item-count', String(totals.item_count ?? 0));
    setTxt('bill-subtotal', `₹${totals.subtotal || '0.00'}`);
    setTxt('bill-delivery', `₹${totals.delivery_fee || '0.00'}`);
    setTxt('bill-tax', `₹${totals.tax_amount || '0.00'}`);
    setTxt('bill-platform', `₹${totals.platform_fee || '0.00'}`);
    setTxt('bill-total', `₹${totals.total_amount || '0.00'}`);
    setTxt('cart-checkout-amount', `₹${totals.total_amount || '0.00'}`);

    const discRow = document.getElementById('bill-discount-row');
    if (discRow) {
      if (Number(totals.discount_amount || 0) > 0) {
        discRow.classList.remove('d-none');
        setTxt('bill-discount', `-₹${totals.discount_amount}`);
      } else {
        discRow.classList.add('d-none');
        setTxt('bill-discount', '-₹0.00');
      }
    }

    // Coupon applied/input state
    const appliedWrap = document.getElementById('coupon-applied-wrap');
    const inputWrap = document.getElementById('coupon-input-wrap');
    if (appliedWrap && inputWrap) {
      if (totals.coupon_code) {
        setTxt('applied-coupon-code', totals.coupon_code);
        appliedWrap.classList.remove('d-none');
        inputWrap.classList.add('d-none');
      } else {
        appliedWrap.classList.add('d-none');
        inputWrap.classList.remove('d-none');
      }
    }

    const checkoutBtn = document.getElementById('cart-checkout-btn');
    if (checkoutBtn) {
      const isEmpty = items.length === 0;
      checkoutBtn.classList.toggle('disabled', isEmpty);
      if (isEmpty) {
        checkoutBtn.setAttribute('aria-disabled', 'true');
        checkoutBtn.setAttribute('tabindex', '-1');
      } else {
        checkoutBtn.removeAttribute('aria-disabled');
        checkoutBtn.removeAttribute('tabindex');
      }
    }
  }

  function applyCartResponse(data, seq) {
    if (seq < appliedSeq) return;
    appliedSeq = seq;
    const count = data?.totals ? data.totals.item_count : (data?.cart_count ?? 0);
    updateCartBadges(count);
    renderCartSidebar(data);
    renderCartPage(data);
  }

  window.refreshCartSidebar = function () {
    return enqueueCartMutation(async (seq) => {
      try {
        const resp = await fetch('/api/cart/summary', { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
        const data = await resp.json();
        if (seq >= appliedSeq) {
          applyCartResponse(data, seq);
        }
      } catch (err) {
        console.error(err);
      }
    });
  };

  window.feastlyAddToCart = function (payload, btnEl) {
    if (btnEl && btnEl.dataset.inFlight === '1') return Promise.resolve();
    if (btnEl) {
      btnEl.dataset.inFlight = '1';
      btnEl.disabled = true;
    }
    return enqueueCartMutation(async (seq) => {
      try {
        const res = await apiPost('/api/cart/add', payload);
        if (res.status === 401) {
          window.location.href = '/auth/login?next=' + encodeURIComponent(window.location.pathname);
          return;
        }
        if (res.status === 409 && res.data.conflict) {
          if (confirm(res.data.message)) {
            const confirmRes = await apiPost('/api/cart/add', { ...payload, confirm_clear: true });
            if (confirmRes.ok) {
              applyCartResponse(confirmRes.data, seq);
              window.showFeastlyToast(confirmRes.data.message || 'Added to cart!');
            } else {
              window.showFeastlyToast(confirmRes.data.error || 'Could not add item.', 'danger');
            }
          }
          return;
        }
        if (!res.ok) {
          window.showFeastlyToast(res.data.error || 'Could not add item.', 'danger');
          return;
        }
        applyCartResponse(res.data, seq);
        window.showFeastlyToast(res.data.message || 'Added to cart!');
      } finally {
        if (btnEl) {
          delete btnEl.dataset.inFlight;
          btnEl.disabled = false;
        }
      }
    });
  };

  window.feastlyUpdateCartItem = function (cartItemId, newQty, delta = null) {
    return enqueueCartMutation(async (seq) => {
      const payload = delta !== null
        ? { cart_item_id: Number(cartItemId), delta: Number(delta) }
        : { cart_item_id: Number(cartItemId), quantity: Math.max(0, Number(newQty)) };

      const res = await apiPost('/api/cart/update', payload);
      if (res.ok) {
        applyCartResponse(res.data, seq);
        if (res.data.totals && res.data.totals.coupon_message && !res.data.totals.coupon_code) {
          window.showFeastlyToast(res.data.totals.coupon_message, 'warning');
        }
      } else {
        window.showFeastlyToast(res.data.error || 'Update failed', 'danger');
      }
    });
  };

  // Single delegated click handler across Quick Add, Cart Stepper, Cart Clear, Coupons & Favorites
  document.addEventListener('click', (e) => {
    const cartBtn = e.target.closest('[data-cart-action]');
    if (cartBtn) {
      e.preventDefault();
      const action = cartBtn.dataset.cartAction;
      const itemId = Number(cartBtn.dataset.cartItemId);
      if (!itemId) return;
      if (action === 'inc') {
        window.feastlyUpdateCartItem(itemId, null, 1);
      } else if (action === 'dec') {
        window.feastlyUpdateCartItem(itemId, null, -1);
      } else if (action === 'remove') {
        window.feastlyUpdateCartItem(itemId, 0, null);
      }
      return;
    }

    if (e.target.closest('#clearCartBtn')) {
      e.preventDefault();
      if (!confirm('Clear all items from your cart?')) return;
      enqueueCartMutation(async (seq) => {
        const res = await apiPost('/api/cart/clear');
        if (res.ok) {
          applyCartResponse(res.data, seq);
          window.showFeastlyToast('Cart cleared.', 'info');
        }
      });
      return;
    }

    if (e.target.closest('#applyCouponBtn')) {
      e.preventDefault();
      const input = document.getElementById('couponCodeInput');
      const code = input ? input.value.trim() : '';
      enqueueCartMutation(async (seq) => {
        const res = await apiPost('/api/cart/apply-coupon', { code });
        if (res.ok) {
          applyCartResponse(res.data, seq);
          window.showFeastlyToast(res.data.message || 'Coupon applied!');
        } else {
          window.showFeastlyToast(res.data.error || 'Invalid coupon', 'danger');
        }
      });
      return;
    }

    if (e.target.closest('#removeCouponBtn')) {
      e.preventDefault();
      enqueueCartMutation(async (seq) => {
        const res = await apiPost('/api/cart/remove-coupon');
        if (res.ok) {
          applyCartResponse(res.data, seq);
          window.showFeastlyToast('Coupon removed.', 'info');
        }
      });
      return;
    }

    const quickCoupon = e.target.closest('.quick-coupon-btn');
    if (quickCoupon) {
      e.preventDefault();
      const input = document.getElementById('couponCodeInput');
      if (input) input.value = quickCoupon.dataset.code || '';
      const applyBtn = document.getElementById('applyCouponBtn');
      if (applyBtn) applyBtn.click();
      return;
    }

    const quickBtn = e.target.closest('.btn-quick-add');
    if (quickBtn) {
      const itemId = quickBtn.dataset.itemId;
      window.feastlyAddToCart({ menu_item_id: Number(itemId), quantity: 1 }, quickBtn);
      return;
    }

    const favBtn = e.target.closest('.fav-heart-btn');
    if (favBtn) {
      e.preventDefault();
      e.stopPropagation();
      const restId = favBtn.dataset.restaurantId;
      const itemId = favBtn.dataset.itemId;
      apiPost('/api/favorites/toggle', {
        restaurant_id: restId ? Number(restId) : null,
        menu_item_id: itemId ? Number(itemId) : null,
      }).then((res) => {
        if (res.status === 401) {
          window.location.href = '/auth/login';
          return;
        }
        if (res.ok) {
          favBtn.classList.toggle('active', res.data.favorited);
          const icon = favBtn.querySelector('i');
          if (icon) {
            icon.className = res.data.favorited ? 'bi bi-heart-fill' : 'bi bi-heart';
          }
          window.showFeastlyToast(
            res.data.favorited ? 'Added to favorites!' : 'Removed from favorites.',
            'info'
          );
        }
      });
    }
  });

  // Location selection
  document.querySelectorAll('.select-location-opt').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const city = btn.dataset.location;
      const res = await apiPost('/api/location', { city });
      if (res.ok) {
        document.querySelectorAll('.current-location-label').forEach((el) => {
          el.textContent = res.data.location;
        });
        window.showFeastlyToast(`Delivery area set to ${res.data.location}`);
      }
    });
  });

  // Load cart sidebar when opened
  const offcanvasEl = document.getElementById('cartSidebar');
  if (offcanvasEl) {
    offcanvasEl.addEventListener('show.bs.offcanvas', () => {
      window.refreshCartSidebar();
    });
  }

  // GSAP subtle entrance animations (respects reduced motion)
  const prefersReduced =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!prefersReduced && typeof gsap !== 'undefined') {
    gsap.from('.gsap-reveal', {
      y: 12,
      opacity: 0,
      duration: 0.42,
      stagger: 0.03,
      ease: 'power2.out',
      clearProps: 'transform,opacity',
    });
  }
})();
