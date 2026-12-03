/* Admin panel: sign-in, dashboard, styles CRUD, Excel import/export, duplicates. */
'use strict';

(() => {
  const { esc, isMissing, num, date, toast, dueBadge } = SMS;
  const $ = id => document.getElementById(id);
  const FIELDS = ['style_name', 'category', 'buyer', 'smv', 'fabric_type', 'pcd', 'delivery_date',
    'order_qty', 'balance_qty', 'hourly_output', 'daily_target', 'monthly_target', 'notes'];

  const state = { me: null, view: 'dashboard', page: 1, q: '', sort: 'style_name', desc: false,
    pages: 1, total: 0, editId: null, pendingImage: null, removeImage: false, existingImage: null,
    importFile: null };

  /* api() wrapper that returns to the sign-in screen when the session ends */
  async function call(path, opts) {
    try { return await SMS.api(path, opts); }
    catch (e) {
      if (e.status === 401 && state.me) { state.me = null; showLogin('Your session ended. Please sign in again.'); }
      throw e;
    }
  }

  /* ================= sign in / out ================= */
  function showLogin(message) {
    $('app-view').hidden = true;
    $('login-view').hidden = false;
    const err = $('login-error');
    err.hidden = !message;
    err.textContent = message || '';
    $('login-user').focus();
  }

  function showApp() {
    $('login-view').hidden = true;
    $('app-view').hidden = false;
    $('who').textContent = `Signed in as ${state.me.username}`;
    renderBanners();
    go(location.hash.replace('#', '') || 'dashboard');
  }

  $('login-form').addEventListener('submit', async e => {
    e.preventDefault();
    const btn = $('login-btn');
    btn.disabled = true;
    try {
      state.me = await SMS.api('/api/admin/login', { method: 'POST',
        body: { username: $('login-user').value, password: $('login-pass').value } });
      $('login-pass').value = '';
      showApp();
    } catch (err) {
      showLogin(err.message);
    } finally { btn.disabled = false; }
  });

  $('logout-btn').addEventListener('click', async () => {
    try { await SMS.api('/api/admin/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
    state.me = null;
    showLogin();
  });

  function renderBanners(stats) {
    const box = $('banners');
    let html = '';
    if (state.me && state.me.default_password) {
      html += `<div class="banner"><span><b>Change the default admin password.</b> Edit ADMIN_PASSWORD in the .env file and restart the app.</span></div>`;
    }
    if (stats && stats.sample_count > 0) {
      html += `<div class="banner info"><span>${stats.sample_count} demo style${stats.sample_count === 1 ? ' is' : 's are'} loaded so you can try the system.</span>
        <button class="btn btn-ghost btn-sm" data-action="remove-samples" type="button">Remove demo data</button></div>`;
    }
    box.innerHTML = html;
  }

  /* ================= navigation ================= */
  function go(view) {
    if (!['dashboard', 'styles', 'io', 'duplicates'].includes(view)) view = 'dashboard';
    state.view = view;
    location.hash = view;
    document.querySelectorAll('[data-view-panel]').forEach(p => { p.hidden = p.id !== `view-${view}`; });
    document.querySelectorAll('.nav button').forEach(b => b.classList.toggle('active', b.dataset.view === view));
    $('sidebar').classList.remove('open');
    if (view === 'dashboard') loadDashboard();
    if (view === 'styles') loadStyles();
    if (view === 'duplicates') loadDuplicates();
    refreshDupBadge();
  }
  document.querySelector('.nav').addEventListener('click', e => {
    const b = e.target.closest('button[data-view]');
    if (b) go(b.dataset.view);
  });
  $('menu-btn').addEventListener('click', () => $('sidebar').classList.toggle('open'));

  document.addEventListener('click', e => {
    const a = e.target.closest('[data-action]');
    if (!a) return;
    if (a.dataset.action === 'add') openForm(null);
    if (a.dataset.action === 'remove-samples') removeSamples();
  });

  async function refreshDupBadge() {
    try {
      const { groups } = await call('/api/admin/duplicates');
      const badge = $('dup-count');
      badge.hidden = groups.length === 0;
      badge.textContent = groups.length;
    } catch (e) { /* ignore */ }
  }

  /* ================= dashboard ================= */
  async function loadDashboard() {
    const body = $('dash-body');
    try {
      const s = await call('/api/admin/stats');
      renderBanners(s);
      const stat = (label, value, sub = '', hot = false) =>
        `<div class="glass stat ${hot ? 'hot' : ''}"><div class="stat-label">${esc(label)}</div><div class="stat-value">${esc(value)}</div><div class="stat-sub">${esc(sub)}</div></div>`;
      const bars = (items, empty) => {
        if (!items.length) return `<div class="empty-note">${esc(empty)}</div>`;
        const max = Math.max(...items.map(i => i.count));
        return items.map(i => `<div class="bar-row"><div class="bar-row-top"><span>${esc(i.name)}</span><span>${i.count}</span></div>
          <div class="bar"><span style="width:${Math.round((i.count / max) * 100)}%"></span></div></div>`).join('');
      };
      const upcoming = s.upcoming.length ? s.upcoming.map(u => `<div class="upcoming-row">
          <div><b>${esc(u.style_name)}</b><small>${esc(u.buyer || 'Buyer not in database')} - ${esc(date(u.delivery_date))}</small></div>${dueBadge(u)}</div>`).join('')
        : '<div class="empty-note">No upcoming deliveries yet. Add delivery dates to your styles.</div>';
      body.innerHTML = `
        <div class="stat-grid">
          ${stat('Total styles', num(s.total_styles), `${s.buyer_count} buyer${s.buyer_count === 1 ? '' : 's'}`)}
          ${stat('Total order quantity', num(s.total_order_qty), 'PCS across all styles')}
          ${stat('Total balance quantity', num(s.total_balance_qty), 'PCS still open')}
          ${stat('Data completeness', `${s.completeness_percent}%`, `${s.incomplete_records} style${s.incomplete_records === 1 ? '' : 's'} with missing info`)}
          ${stat('Due within 14 days', num(s.due_within_14_days), 'needs attention', s.due_within_14_days > 0)}
          ${stat('Overdue', num(s.overdue), 'delivery date has passed', s.overdue > 0)}
          ${stat('Duplicate groups', num(s.duplicate_groups), 'same style name entered twice', s.duplicate_groups > 0)}
          ${stat('Demo styles', num(s.sample_count), 'can be removed any time')}
        </div>
        <div class="panel-grid">
          <div class="glass panel"><h2>Styles by category</h2>${bars(s.by_category, 'No categories yet.')}</div>
          <div class="glass panel"><h2>Styles by buyer</h2>${bars(s.by_buyer, 'No buyers yet.')}</div>
          <div class="glass panel"><h2>Next deliveries</h2>${upcoming}</div>
        </div>`;
    } catch (e) { body.innerHTML = `<div class="form-error">${esc(e.message)}</div>`; }
  }

  async function removeSamples() {
    if (!await confirmBox('Remove demo data?', 'All demo styles (and their images) will be deleted. Styles you added or edited are kept.', 'Remove demo data')) return;
    try {
      const r = await call('/api/admin/samples', { method: 'DELETE' });
      toast(`Removed ${r.removed} demo style${r.removed === 1 ? '' : 's'}.`);
      refreshAll();
    } catch (e) { toast(e.message, 'err'); }
  }

  /* ================= styles table ================= */
  let searchTimer = null;
  $('search').addEventListener('input', e => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { state.q = e.target.value; state.page = 1; loadStyles(); }, 250);
  });
  document.querySelectorAll('th[data-sort]').forEach(th => th.addEventListener('click', () => {
    const key = th.dataset.sort;
    state.desc = state.sort === key ? !state.desc : false;
    state.sort = key;
    state.page = 1;
    loadStyles();
  }));
  $('prev-btn').addEventListener('click', () => { if (state.page > 1) { state.page--; loadStyles(); } });
  $('next-btn').addEventListener('click', () => { if (state.page < state.pages) { state.page++; loadStyles(); } });

  const thumb = s => s.image_url ? `<img class="thumb" src="${esc(s.image_url)}" alt="" loading="lazy">`
    : '<div class="thumb thumb-empty">No image</div>';
  const cellOrMissing = (v, fmt = x => x) => isMissing(v) ? '<span class="muted-missing">missing</span>' : esc(fmt(v));

  function rowHtml(s) {
    const miss = s.missing.length;
    return `<tr>
      <td>${thumb(s)}</td>
      <td><div class="cell-name">${esc(s.style_name)}</div><div class="cell-sub">${cellOrMissing(s.category)}</div></td>
      <td>${cellOrMissing(s.buyer)}</td>
      <td>${isMissing(s.delivery_date) ? '<span class="muted-missing">missing</span>' : `<div>${esc(date(s.delivery_date))}</div>`}${isMissing(s.delivery_date) ? '' : dueBadge(s)}</td>
      <td class="num">${cellOrMissing(s.order_qty, num)}</td>
      <td class="num">${cellOrMissing(s.balance_qty, num)}</td>
      <td class="num">${cellOrMissing(s.hourly_output, num)}</td>
      <td><span class="complete ${miss ? 'part' : 'full'}">${miss ? `${miss} missing` : 'Complete'}</span></td>
      <td><div class="row-actions">
        <button class="btn btn-ghost btn-sm" data-act="edit" data-id="${s.id}" type="button">Edit</button>
        <button class="btn btn-danger btn-sm" data-act="delete" data-id="${s.id}" data-name="${esc(s.style_name)}" type="button">Delete</button></div></td></tr>`;
  }

  async function loadStyles() {
    const body = $('styles-body');
    try {
      const qs = new URLSearchParams({ q: state.q, page: state.page, page_size: 15, sort: state.sort, desc: state.desc });
      const r = await call(`/api/admin/styles?${qs}`);
      state.page = r.page; state.pages = r.pages; state.total = r.total;
      body.innerHTML = r.items.length ? r.items.map(rowHtml).join('')
        : `<tr><td colspan="9"><div class="empty-note" style="padding:22px">${state.q ? 'No style matches your search.' : 'No styles yet. Choose "Add style" or import an Excel file.'}</div></td></tr>`;
      $('pager-info').textContent = r.total ? `${r.total} style${r.total === 1 ? '' : 's'} - page ${r.page} of ${r.pages}` : '';
      $('prev-btn').disabled = r.page <= 1;
      $('next-btn').disabled = r.page >= r.pages;
    } catch (e) { body.innerHTML = `<tr><td colspan="9"><div class="form-error">${esc(e.message)}</div></td></tr>`; }
  }

  async function onRowAction(e) {
    const b = e.target.closest('button[data-act]');
    if (!b) return;
    const id = Number(b.dataset.id);
    if (b.dataset.act === 'edit') openForm(id);
    if (b.dataset.act === 'delete') {
      const name = b.dataset.name || 'this style';
      if (!await confirmBox('Delete style?', `"${name}" and its image will be permanently deleted.`, 'Delete style')) return;
      try { await call(`/api/admin/styles/${id}`, { method: 'DELETE' }); toast(`Deleted ${name}.`); refreshAll(); }
      catch (err) { toast(err.message, 'err'); }
    }
  }
  $('styles-body').addEventListener('click', onRowAction);

  function refreshAll() {
    if (state.view === 'dashboard') loadDashboard();
    if (state.view === 'styles') loadStyles();
    if (state.view === 'duplicates') loadDuplicates();
    refreshDupBadge();
  }

  /* ================= add / edit form ================= */
  const modal = $('form-modal');
  const formEl = $('style-form');

  function clearErrors() {
    $('form-error').hidden = true;
    formEl.querySelectorAll('[data-err]').forEach(el => { el.textContent = ''; });
    formEl.querySelectorAll('.invalid').forEach(el => el.classList.remove('invalid'));
  }
  function showFieldErrors(errors) {
    Object.entries(errors || {}).forEach(([key, msg]) => {
      const holder = formEl.querySelector(`[data-err="${key}"]`);
      if (holder) holder.textContent = msg;
      const input = $(`f-${key}`);
      if (input) input.classList.add('invalid');
    });
    const first = formEl.querySelector('.invalid');
    if (first) first.focus();
  }
  formEl.addEventListener('input', e => {
    const holder = formEl.querySelector(`[data-err="${e.target.name}"]`);
    if (holder) holder.textContent = '';
    e.target.classList.remove('invalid');
  });
  function setPreview(url) {
    const box = $('img-preview');
    box.innerHTML = url ? `<img src="${esc(url)}" alt="Style image preview">` : 'No image';
    $('img-remove').hidden = !url;
  }

  async function openForm(id) {
    clearErrors();
    formEl.reset();
    state.editId = id; state.pendingImage = null; state.removeImage = false; state.existingImage = null;
    $('form-title').textContent = id ? 'Edit style' : 'Add style';
    $('form-save').textContent = id ? 'Save changes' : 'Add style';
    $('auto-hint').textContent = `Uses ${state.me.working_hours_per_day} working hours per day and ${state.me.working_days_per_month} days per month (set in .env). You can edit the numbers afterwards.`;
    setPreview(null);
    if (id) {
      try {
        const s = await call(`/api/admin/styles/${id}`);
        FIELDS.forEach(k => { $(`f-${k}`).value = s[k] ?? ''; });
        state.existingImage = s.image_url;
        setPreview(s.image_url);
      } catch (e) { toast(e.message, 'err'); return; }
    }
    modal.hidden = false;
    $('f-style_name').focus();
  }
  function closeForm() { modal.hidden = true; }
  $('form-cancel').addEventListener('click', closeForm);
  modal.addEventListener('mousedown', e => { if (e.target === modal) closeForm(); });

  $('f-image').addEventListener('change', e => {
    const file = e.target.files[0];
    if (!file) return;
    state.pendingImage = file; state.removeImage = false;
    setPreview(URL.createObjectURL(file));
  });
  $('img-remove').addEventListener('click', () => {
    state.pendingImage = null; $('f-image').value = '';
    state.removeImage = !!state.existingImage;
    setPreview(null);
  });

  $('auto-targets').addEventListener('click', async () => {
    try {
      const r = await call('/api/admin/targets', { method: 'POST', body: { hourly_output: $('f-hourly_output').value } });
      $('f-daily_target').value = r.daily_target;
      $('f-monthly_target').value = r.monthly_target;
    } catch (e) { toast(e.message, 'err'); }
  });

  formEl.addEventListener('submit', async e => {
    e.preventDefault();
    clearErrors();
    const payload = {};
    FIELDS.forEach(k => { payload[k] = $(`f-${k}`).value; });
    const saveBtn = $('form-save');
    saveBtn.disabled = true;
    try {
      const url = state.editId ? `/api/admin/styles/${state.editId}` : '/api/admin/styles';
      const saved = await call(url, { method: state.editId ? 'PUT' : 'POST', body: payload });
      let imageNote = '';
      try {
        if (state.pendingImage) {
          const fd = new FormData(); fd.append('file', state.pendingImage);
          await call(`/api/admin/styles/${saved.id}/image`, { method: 'POST', form: fd });
        } else if (state.removeImage) {
          await call(`/api/admin/styles/${saved.id}/image`, { method: 'DELETE' });
        }
      } catch (imgErr) { imageNote = ` The style was saved, but the image was not: ${imgErr.message}`; }
      closeForm();
      toast(`${state.editId ? 'Saved' : 'Added'} ${saved.style_name}.${imageNote}`, imageNote ? 'err' : 'ok', imageNote ? 8000 : 4200);
      refreshAll();
    } catch (err) {
      if (err.status === 422 && err.errors) { showFieldErrors(err.errors); }
      else { const box = $('form-error'); box.textContent = err.message; box.hidden = false; }
    } finally { saveBtn.disabled = false; }
  });

  /* ================= confirm dialog ================= */
  function confirmBox(title, text, okLabel = 'Delete') {
    return new Promise(resolve => {
      const m = $('confirm-modal');
      $('confirm-title').textContent = title;
      $('confirm-text').textContent = text;
      $('confirm-yes').textContent = okLabel;
      m.hidden = false;
      $('confirm-no').focus();
      const done = value => { m.hidden = true; $('confirm-yes').onclick = $('confirm-no').onclick = null; resolve(value); };
      $('confirm-yes').onclick = () => done(true);
      $('confirm-no').onclick = () => done(false);
    });
  }

  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (!$('confirm-modal').hidden) $('confirm-no').click();
    else if (!modal.hidden) closeForm();
  });

  /* ================= Excel ================= */
  async function download(path, fallbackName) {
    try {
      const res = await call(path);
      const blob = await res.blob();
      const match = /filename="?([^";]+)"?/.exec(res.headers.get('content-disposition') || '');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = match ? match[1] : fallbackName;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    } catch (e) { toast(e.message, 'err'); }
  }
  $('export-btn').addEventListener('click', () => download('/api/admin/export', 'styles.xlsx'));
  $('template-btn').addEventListener('click', () => download('/api/admin/template', 'template.xlsx'));

  const fileInput = $('import-file');
  function setImportFile(file) {
    state.importFile = file || null;
    $('drop-title').textContent = file ? file.name : 'Choose an Excel file or drop it here';
    $('import-btn').disabled = !file;
  }
  fileInput.addEventListener('change', () => setImportFile(fileInput.files[0]));
  const dz = $('dropzone');
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('over'); }));
  dz.addEventListener('drop', e => { if (e.dataTransfer.files[0]) setImportFile(e.dataTransfer.files[0]); });

  $('import-btn').addEventListener('click', async () => {
    if (!state.importFile) return;
    const mode = document.querySelector('input[name="mode"]:checked').value;
    const btn = $('import-btn');
    btn.disabled = true; btn.textContent = 'Importing...';
    const box = $('import-report');
    try {
      const fd = new FormData(); fd.append('file', state.importFile);
      const r = await call(`/api/admin/import?mode=${mode}`, { method: 'POST', form: fd });
      const list = (items, label) => items.length ? `<h2 style="margin-top:14px">${label} (${items.length})</h2><div class="report-list">${
        items.slice(0, 100).map(i => `<div><b>Row ${i.row}</b> ${esc(i.style || '')} - ${esc(i.message)}</div>`).join('')}${
        items.length > 100 ? `<div class="empty-note">...and ${items.length - 100} more.</div>` : ''}</div>` : '';
      box.hidden = false;
      box.innerHTML = `<h2>Import finished</h2>
        <div class="report-counts">
          <div class="glass stat"><div class="stat-label">Rows read</div><div class="stat-value">${r.rows_read}</div></div>
          <div class="glass stat hot"><div class="stat-label">Added</div><div class="stat-value">${r.created}</div></div>
          <div class="glass stat"><div class="stat-label">Updated</div><div class="stat-value">${r.updated}</div></div>
          <div class="glass stat"><div class="stat-label">Skipped</div><div class="stat-value">${r.skipped}</div></div>
          <div class="glass stat"><div class="stat-label">Errors</div><div class="stat-value">${r.errors.length}</div></div></div>
        <p class="field-hint">Columns found: ${r.columns.map(esc).join(', ') || 'none'}</p>
        ${list(r.duplicates, 'Duplicates')}${list(r.errors, 'Rows with errors (not imported)')}`;
      toast(`Import finished: ${r.created} added, ${r.updated} updated.`);
      setImportFile(null); fileInput.value = '';
      refreshDupBadge();
    } catch (e) {
      box.hidden = false;
      box.innerHTML = `<div class="form-error">${esc(e.message)}</div>`;
    } finally { btn.textContent = 'Import file'; btn.disabled = !state.importFile; }
  });

  /* ================= duplicates ================= */
  async function loadDuplicates() {
    const body = $('dup-body');
    try {
      const { groups } = await call('/api/admin/duplicates');
      body.innerHTML = groups.length ? groups.map(g => `<div class="glass dup-group">
          <h3>${g.styles.length} records look like the same style: ${esc(g.styles[0].style_name)}</h3>
          <div class="table-wrap"><table class="data" style="min-width:640px"><tbody>${g.styles.map(s => `<tr>
            <td><b>${esc(s.style_name)}</b></td><td>${cellOrMissing(s.buyer)}</td>
            <td>${cellOrMissing(s.delivery_date, date)}</td><td class="num">${cellOrMissing(s.order_qty, num)}</td>
            <td><span class="complete ${s.missing.length ? 'part' : 'full'}">${s.missing.length ? `${s.missing.length} missing` : 'Complete'}</span></td>
            <td><div class="row-actions">
              <button class="btn btn-ghost btn-sm" data-act="edit" data-id="${s.id}" type="button">Edit</button>
              <button class="btn btn-danger btn-sm" data-act="delete" data-id="${s.id}" data-name="${esc(s.style_name)}" type="button">Delete</button></div></td></tr>`).join('')}
          </tbody></table></div></div>`).join('')
        : '<div class="glass panel"><div class="empty-note">No duplicates found. Every style name is unique.</div></div>';
      const badge = $('dup-count'); badge.hidden = !groups.length; badge.textContent = groups.length;
    } catch (e) { body.innerHTML = `<div class="form-error">${esc(e.message)}</div>`; }
  }
  $('dup-body').addEventListener('click', onRowAction);
  $('rescan-btn').addEventListener('click', loadDuplicates);

  /* ================= start ================= */
  window.addEventListener('hashchange', () => {
    const v = location.hash.replace('#', '');
    if (state.me && v && v !== state.view) go(v);
  });
  (async () => {
    try { state.me = await SMS.api('/api/admin/me'); showApp(); }
    catch (e) { showLogin(); }
  })();
})();
