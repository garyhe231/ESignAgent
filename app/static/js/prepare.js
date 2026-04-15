/* ── prepare.js — Field placement UI ──────────────────────────────────────── */

const envelopeId = document.getElementById('prepare-root').dataset.envelopeId;
const pageCount = parseInt(document.getElementById('prepare-root').dataset.pageCount, 10);
const recipients = JSON.parse(document.getElementById('prepare-root').dataset.recipients);

const RECIPIENT_COLORS = ['r0', 'r1', 'r2', 'r3', 'r4', 'r5'];

// Default field sizes as fraction of page dims
const DEFAULT_SIZE = {
  signature: { w: 0.22, h: 0.06 },
  initials:  { w: 0.10, h: 0.06 },
  date:      { w: 0.14, h: 0.04 },
  text:      { w: 0.20, h: 0.04 },
  checkbox:  { w: 0.04, h: 0.04 },
};

const FIELD_LABELS = { signature: 'Signature', initials: 'Initials', date: 'Date', text: 'Text', checkbox: 'Checkbox' };

// State: fields per page
const pageFields = {};   // { 0: [{...}, ...], 1: [...], ... }
for (let i = 0; i < pageCount; i++) pageFields[i] = [];

let currentPage = 0;
let activeRecipientId = recipients[0]?.id || null;
let draggingType = null;

// ── DOM refs ──────────────────────────────────────────────────────────────
const pageImg = document.getElementById('page-img');
const pageContainer = document.getElementById('page-container');
const pageLabel = document.getElementById('page-label');
const fieldsList = document.getElementById('fields-list');
const saveBtn = document.getElementById('save-btn');
const statusMsg = document.getElementById('status-msg');

// ── Init ──────────────────────────────────────────────────────────────────
async function init() {
  buildRecipientButtons();
  await loadExistingFields();
  await loadPage(0);
}

function buildRecipientButtons() {
  const container = document.getElementById('recipient-btns');
  container.innerHTML = '';
  recipients.forEach((r, i) => {
    const btn = document.createElement('button');
    btn.className = 'recipient-btn' + (r.id === activeRecipientId ? ' active' : '');
    btn.style.color = `var(--${RECIPIENT_COLORS[i % RECIPIENT_COLORS.length]})`;
    btn.innerHTML = `<span class="r-dot" style="background:var(--${RECIPIENT_COLORS[i % RECIPIENT_COLORS.length]})"></span>${r.name}`;
    btn.addEventListener('click', () => {
      activeRecipientId = r.id;
      document.querySelectorAll('.recipient-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    });
    container.appendChild(btn);
  });
}

async function loadExistingFields() {
  const res = await fetch(`/api/envelopes/${envelopeId}/fields`);
  const fields = await res.json();
  for (let i = 0; i < pageCount; i++) pageFields[i] = [];
  fields.forEach(f => {
    if (!pageFields[f.page]) pageFields[f.page] = [];
    pageFields[f.page].push(f);
  });
}

async function loadPage(pageNum) {
  currentPage = pageNum;
  pageLabel.textContent = `Page ${pageNum + 1} of ${pageCount}`;
  document.getElementById('prev-btn').disabled = pageNum === 0;
  document.getElementById('next-btn').disabled = pageNum === pageCount - 1;

  pageImg.src = `/api/envelopes/${envelopeId}/pages/${pageNum}`;
  await new Promise(resolve => { pageImg.onload = resolve; });

  renderOverlays();
  renderFieldsList();
}

function renderOverlays() {
  // Remove existing overlays
  document.querySelectorAll('.field-overlay').forEach(el => el.remove());

  const cw = pageContainer.offsetWidth;
  const ch = pageContainer.offsetHeight;

  (pageFields[currentPage] || []).forEach(field => {
    createOverlayEl(field, cw, ch);
  });
}

function createOverlayEl(field, cw, ch) {
  if (!cw) cw = pageContainer.offsetWidth;
  if (!ch) ch = pageContainer.offsetHeight;

  const rIdx = recipients.findIndex(r => r.id === field.recipient_id);
  const colorClass = `r-color-${rIdx >= 0 ? rIdx % RECIPIENT_COLORS.length : 0}`;

  const el = document.createElement('div');
  el.className = `field-overlay ${colorClass}`;
  el.style.left = (field.x * cw) + 'px';
  el.style.top  = (field.y * ch) + 'px';
  el.style.width  = (field.width  * cw) + 'px';
  el.style.height = (field.height * ch) + 'px';
  el.dataset.fieldId = field.id || field._tmpId;

  el.innerHTML = `<span class="fo-label">${FIELD_LABELS[field.field_type] || field.field_type}</span>
                  <span class="fo-delete" title="Remove">✕</span>`;

  // Delete
  el.querySelector('.fo-delete').addEventListener('click', e => {
    e.stopPropagation();
    removeField(field);
    el.remove();
    renderFieldsList();
  });

  // Drag-move
  makeDraggable(el, field);

  // Resize observer: update field dimensions when browser resize handle is used
  const ro = new ResizeObserver(() => {
    const pcw = pageContainer.offsetWidth;
    const pch = pageContainer.offsetHeight;
    field.width  = el.offsetWidth  / pcw;
    field.height = el.offsetHeight / pch;
  });
  ro.observe(el);

  pageContainer.appendChild(el);
}

function makeDraggable(el, field) {
  let ox, oy, sx, sy;
  el.addEventListener('mousedown', e => {
    if (e.target.classList.contains('fo-delete')) return;
    e.preventDefault();
    const pr = pageContainer.getBoundingClientRect();
    sx = e.clientX;
    sy = e.clientY;
    ox = el.offsetLeft;
    oy = el.offsetTop;

    function onMove(me) {
      const nx = ox + (me.clientX - sx);
      const ny = oy + (me.clientY - sy);
      const cw = pageContainer.offsetWidth;
      const ch = pageContainer.offsetHeight;
      el.style.left = Math.max(0, Math.min(nx, cw - el.offsetWidth)) + 'px';
      el.style.top  = Math.max(0, Math.min(ny, ch - el.offsetHeight)) + 'px';
      field.x = el.offsetLeft / cw;
      field.y = el.offsetTop  / ch;
    }
    function onUp() {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
    }
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
}

function removeField(field) {
  const arr = pageFields[currentPage];
  const idx = arr.indexOf(field);
  if (idx !== -1) arr.splice(idx, 1);
}

function renderFieldsList() {
  fieldsList.innerHTML = '';
  const fields = pageFields[currentPage] || [];
  if (fields.length === 0) {
    fieldsList.innerHTML = '<p class="text-muted text-sm">No fields on this page</p>';
    return;
  }
  fields.forEach((f, i) => {
    const rIdx = recipients.findIndex(r => r.id === f.recipient_id);
    const color = `var(--${RECIPIENT_COLORS[rIdx >= 0 ? rIdx % RECIPIENT_COLORS.length : 0]})`;
    const rName = recipients[rIdx]?.name || 'Unknown';
    const div = document.createElement('div');
    div.className = 'placed-field-item';
    div.style.borderLeft = `3px solid ${color}`;
    div.innerHTML = `<span>${FIELD_LABELS[f.field_type]} — ${rName}</span>
                     <span style="cursor:pointer;color:var(--danger)" data-idx="${i}">✕</span>`;
    div.querySelector('[data-idx]').addEventListener('click', () => {
      pageFields[currentPage].splice(i, 1);
      renderOverlays();
      renderFieldsList();
    });
    fieldsList.appendChild(div);
  });
}

// ── Drag from palette ─────────────────────────────────────────────────────
document.querySelectorAll('.field-item').forEach(item => {
  item.setAttribute('draggable', 'true');
  item.addEventListener('dragstart', e => {
    draggingType = item.dataset.type;
    e.dataTransfer.effectAllowed = 'copy';
  });
});

pageContainer.addEventListener('dragover', e => { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
pageContainer.addEventListener('drop', e => {
  e.preventDefault();
  if (!draggingType) return;

  const cw = pageContainer.offsetWidth;
  const ch = pageContainer.offsetHeight;
  const pr = pageContainer.getBoundingClientRect();
  const px = (e.clientX - pr.left) / cw;
  const py = (e.clientY - pr.top)  / ch;

  const ds = DEFAULT_SIZE[draggingType] || { w: 0.15, h: 0.05 };
  const field = {
    _tmpId: Date.now() + Math.random(),
    recipient_id: activeRecipientId,
    field_type: draggingType,
    page: currentPage,
    x: Math.max(0, Math.min(px, 1 - ds.w)),
    y: Math.max(0, Math.min(py, 1 - ds.h)),
    width: ds.w,
    height: ds.h,
    required: true,
    label: null,
  };

  if (!pageFields[currentPage]) pageFields[currentPage] = [];
  pageFields[currentPage].push(field);
  createOverlayEl(field, cw, ch);
  renderFieldsList();
  draggingType = null;
});

// ── Page navigation ───────────────────────────────────────────────────────
document.getElementById('prev-btn').addEventListener('click', () => {
  if (currentPage > 0) loadPage(currentPage - 1);
});
document.getElementById('next-btn').addEventListener('click', () => {
  if (currentPage < pageCount - 1) loadPage(currentPage + 1);
});

// ── Save ──────────────────────────────────────────────────────────────────
saveBtn.addEventListener('click', async () => {
  saveBtn.disabled = true;
  statusMsg.textContent = 'Saving…';
  statusMsg.style.color = 'var(--muted)';

  // Collect all fields across all pages
  const allFields = [];
  for (let pg = 0; pg < pageCount; pg++) {
    (pageFields[pg] || []).forEach(f => {
      allFields.push({
        recipient_id: f.recipient_id,
        field_type: f.field_type,
        page: pg,
        x: f.x,
        y: f.y,
        width: f.width,
        height: f.height,
        required: f.required !== false,
        label: f.label || null,
      });
    });
  }

  try {
    const res = await fetch(`/api/envelopes/${envelopeId}/fields`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fields: allFields }),
    });
    const data = await res.json();
    statusMsg.textContent = `Saved ${data.count} field(s)`;
    statusMsg.style.color = 'var(--success)';
    // Reload to get server-assigned IDs
    await loadExistingFields();
    renderOverlays();
  } catch (err) {
    statusMsg.textContent = 'Save failed';
    statusMsg.style.color = 'var(--danger)';
  } finally {
    saveBtn.disabled = false;
  }
});

// ── Boot ──────────────────────────────────────────────────────────────────
init();
