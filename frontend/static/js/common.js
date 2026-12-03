/* Shared helpers for the chatbot and the admin panel. */
'use strict';

const SMS = (() => {
  const nf = new Intl.NumberFormat('en-US');
  const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }
  const isMissing = v => v === null || v === undefined || v === '';
  const num = v => nf.format(v);
  function date(iso) {
    if (!iso) return '';
    const [y, m, d] = iso.split('-').map(Number);
    return `${d} ${MONTHS[m - 1]} ${y}`;
  }

  /* fetch wrapper: JSON in/out, readable errors, always sends the CSRF header */
  async function api(path, { method = 'GET', body, form } = {}) {
    const opts = { method, headers: { 'X-Requested-With': 'StyleMatrix' }, credentials: 'same-origin' };
    if (form) opts.body = form;
    else if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
    let res;
    try { res = await fetch(path, opts); }
    catch (e) { throw Object.assign(new Error('Cannot reach the server. Is the Style Matrix window still running?'), { status: 0 }); }
    const type = res.headers.get('content-type') || '';
    if (!res.ok) {
      let detail = {};
      if (type.includes('json')) { try { detail = (await res.json()).detail || {}; } catch (e) { /* ignore */ } }
      if (typeof detail === 'string') detail = { message: detail };
      if (Array.isArray(detail)) detail = { message: 'The request was not valid.' };
      throw Object.assign(new Error(detail.message || `Request failed (${res.status})`),
        { status: res.status, errors: detail.errors || null, detail });
    }
    if (type.includes('json')) return res.json();
    return res;
  }

  /* ---------- toasts ---------- */
  function toast(message, kind = 'ok', ms = 4200) {
    let box = document.getElementById('toasts');
    if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'toasts'; document.body.appendChild(box); }
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.setAttribute('role', kind === 'err' ? 'alert' : 'status');
    el.textContent = message;
    box.appendChild(el);
    setTimeout(() => el.remove(), ms);
  }

  /* ---------- style card (used by chatbot and admin preview) ---------- */
  const missingTile = label => `<div class="tile tile-missing"><span class="tile-label">${esc(label)}</span><span class="tile-value">Not in database</span></div>`;
  const tile = (label, value, unit = '', extra = '') => isMissing(value) ? missingTile(label)
    : `<div class="tile ${extra}"><span class="tile-label">${esc(label)}</span><span class="tile-value">${esc(value)}${unit ? ` <small>${esc(unit)}</small>` : ''}</span></div>`;
  const chip = (label, value) => isMissing(value)
    ? `<span class="chip chip-missing">${esc(label)}: not in database</span>`
    : `<span class="chip">${esc(value)}</span>`;

  function dueBadge(s) {
    if (s.days_left === null || s.days_left === undefined) return '<span class="due due-unknown">Not in database</span>';
    return `<span class="due due-${esc(s.delivery_status)}">${esc(s.days_label)}</span>`;
  }

  function styleCard(s) {
    const photo = s.image_url
      ? `<div class="sc-photo"><img src="${esc(s.image_url)}" alt="${esc(s.style_name)}" loading="lazy"></div>`
      : '<div class="sc-photo empty">No image uploaded</div>';
    const hourlyMissing = isMissing(s.hourly_output);
    const hero = `<div class="sc-output ${hourlyMissing ? 'missing' : ''}">
        <span class="sc-output-label">Approx. hourly output</span>
        <span class="sc-output-num">${hourlyMissing ? 'Not in database' : esc(num(s.hourly_output))}</span>
        <span class="sc-output-unit">${hourlyMissing ? 'PCS / hour' : 'PCS / hour'}</span></div>`;

    let balance = '';
    if (!isMissing(s.order_qty) && !isMissing(s.balance_qty) && s.order_qty > 0) {
      const pct = Math.round((s.balance_qty / s.order_qty) * 100);
      const width = Math.max(0, Math.min(100, pct));
      balance = `<div class="sc-balance"><div class="sc-balance-top"><span>Balance vs order</span>
        <span>${esc(num(s.balance_qty))} of ${esc(num(s.order_qty))} PCS (${pct}%)</span></div>
        <div class="bar"><span style="width:${width}%"></span></div></div>`;
    }
    const notes = isMissing(s.notes)
      ? '<p class="sc-notes empty">No additional notes.</p>'
      : `<p class="sc-notes">${esc(s.notes)}</p>`;
    const missing = s.missing && s.missing.length
      ? `<p class="sc-missing">Missing from the database: ${s.missing.map(esc).join(', ')}.</p>` : '';
    const daysTile = isMissing(s.days_left) ? missingTile('Days left until delivery')
      : `<div class="tile tile-status-${esc(s.delivery_status)}"><span class="tile-label">Days left until delivery</span><span class="tile-value">${dueBadge(s)}</span></div>`;

    return `<article class="style-card glass" data-id="${esc(s.id)}">
      <div class="sc-head">${photo}
        <div><h3 class="sc-name">${esc(s.style_name)}</h3>
          <div class="sc-meta">${chip('Category', s.category)}${chip('Buyer', s.buyer)}${chip('Fabric', s.fabric_type)}</div></div>
        ${hero}</div>
      <div class="sc-grid">
        ${tile('Order quantity', isMissing(s.order_qty) ? null : num(s.order_qty), 'PCS')}
        ${tile('Balance quantity', isMissing(s.balance_qty) ? null : num(s.balance_qty), 'PCS')}
        ${tile('Daily production target', isMissing(s.daily_target) ? null : num(s.daily_target), 'PCS')}
        ${tile('Monthly production target', isMissing(s.monthly_target) ? null : num(s.monthly_target), 'PCS')}
        ${tile('SMV', s.smv)}
        ${tile('PCD', isMissing(s.pcd) ? null : date(s.pcd))}
        ${tile('Delivery date', isMissing(s.delivery_date) ? null : date(s.delivery_date))}
        ${daysTile}
      </div>${balance}${notes}${missing}
      <p class="sc-ai" data-ai></p></article>`;
  }

  return { esc, isMissing, num, date, api, toast, styleCard, dueBadge };
})();
