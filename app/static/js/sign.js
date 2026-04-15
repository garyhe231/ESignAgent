/* ── sign.js — Recipient signing UI ───────────────────────────────────────── */

const signRoot = document.getElementById('sign-root');
const token = signRoot.dataset.token;
const pageCount = parseInt(signRoot.dataset.pageCount, 10);
const myRecipientId = parseInt(signRoot.dataset.recipientId, 10);

const allFields = JSON.parse(document.getElementById('fields-data').textContent);
const RECIPIENT_COLORS = ['r0', 'r1', 'r2', 'r3', 'r4', 'r5'];

let currentPage = 0;
const fieldValues = {};   // { field_id: value }
let activeFieldId = null; // which field the canvas modal is for

// ── DOM refs ──────────────────────────────────────────────────────────────
const pageImg = document.getElementById('sign-page-img');
const pageContainer = document.getElementById('sign-page-container');
const pageLabel = document.getElementById('sign-page-label');
const sigModal = document.getElementById('sig-modal');
const sigCanvas = document.getElementById('sig-canvas');
const sigTypeInput = document.getElementById('sig-type-input');
const ctx = sigCanvas.getContext('2d');

// ── Init ──────────────────────────────────────────────────────────────────
async function init() {
  // Pre-fill date fields
  const today = new Date().toLocaleDateString('en-US', { year: 'numeric', month: '2-digit', day: '2-digit' });
  allFields.forEach(f => {
    if (f.is_mine && f.field_type === 'date') {
      fieldValues[f.id] = today;
    }
  });

  await loadPage(0);
}

async function loadPage(pageNum) {
  currentPage = pageNum;
  pageLabel.textContent = `Page ${pageNum + 1} of ${pageCount}`;
  document.getElementById('sign-prev-btn').disabled = pageNum === 0;
  document.getElementById('sign-next-btn').disabled = pageNum === pageCount - 1;

  pageImg.src = `/api/envelopes/${signRoot.dataset.envelopeId}/pages/${pageNum}`;
  await new Promise(resolve => { pageImg.onload = resolve; });

  renderOverlays();
}

function renderOverlays() {
  document.querySelectorAll('.field-overlay').forEach(el => el.remove());
  const cw = pageContainer.offsetWidth;
  const ch = pageContainer.offsetHeight;

  allFields
    .filter(f => f.page === currentPage)
    .forEach(f => createSignOverlay(f, cw, ch));
}

function createSignOverlay(field, cw, ch) {
  const el = document.createElement('div');
  el.dataset.fieldId = field.id;
  el.style.left   = (field.x      * cw) + 'px';
  el.style.top    = (field.y      * ch) + 'px';
  el.style.width  = (field.width  * cw) + 'px';
  el.style.height = (field.height * ch) + 'px';

  const isMine = field.is_mine;
  const isFilled = fieldValues[field.id] !== undefined;

  if (!isMine) {
    // Locked overlay — other recipient's field
    const rIdx = allFields.findIndex(f2 => f2.id === field.id);
    el.className = 'field-overlay locked r-color-0';
    el.innerHTML = `<span class="fo-label" style="opacity:0.5">${field.field_type}</span>`;
  } else {
    el.className = `field-overlay interactive${isFilled ? ' filled' : ''}`;
    renderFieldContent(el, field, isFilled);
    bindFieldInteraction(el, field);
  }

  pageContainer.appendChild(el);
}

function renderFieldContent(el, field, isFilled) {
  el.innerHTML = '';
  if (isFilled) {
    const val = fieldValues[field.id];
    if (field.field_type === 'signature' || field.field_type === 'initials') {
      const img = document.createElement('img');
      img.src = val;
      img.style.cssText = 'width:100%;height:100%;object-fit:contain;pointer-events:none';
      el.appendChild(img);
    } else if (field.field_type === 'checkbox') {
      el.textContent = val === 'true' ? '✓' : '';
      el.style.fontSize = '1.2em';
      el.style.display = 'flex';
      el.style.alignItems = 'center';
      el.style.justifyContent = 'center';
    } else {
      el.textContent = val;
      el.style.fontSize = '0.75em';
      el.style.padding = '2px 4px';
      el.style.overflow = 'hidden';
    }
  } else {
    const hint = document.createElement('span');
    hint.className = 'fo-label';
    hint.style.color = 'rgba(255,255,255,0.6)';
    hint.textContent = field.field_type === 'signature' ? 'Click to sign'
                     : field.field_type === 'initials' ? 'Click to initial'
                     : field.field_type === 'date' ? 'Date'
                     : field.field_type === 'checkbox' ? '☐ Check'
                     : 'Click to fill';
    el.appendChild(hint);
  }
}

function bindFieldInteraction(el, field) {
  if (field.field_type === 'signature' || field.field_type === 'initials') {
    el.addEventListener('click', () => openSigModal(field));
  } else if (field.field_type === 'date') {
    el.addEventListener('click', () => {
      const val = prompt('Date:', fieldValues[field.id] || '');
      if (val !== null) {
        fieldValues[field.id] = val;
        el.classList.add('filled');
        renderFieldContent(el, field, true);
        updateFinishBtn();
      }
    });
  } else if (field.field_type === 'text') {
    el.addEventListener('click', () => {
      const val = prompt(field.label || 'Enter text:', fieldValues[field.id] || '');
      if (val !== null) {
        fieldValues[field.id] = val;
        el.classList.add('filled');
        renderFieldContent(el, field, true);
        updateFinishBtn();
      }
    });
  } else if (field.field_type === 'checkbox') {
    el.addEventListener('click', () => {
      const current = fieldValues[field.id];
      fieldValues[field.id] = current === 'true' ? 'false' : 'true';
      el.classList.add('filled');
      renderFieldContent(el, field, true);
      updateFinishBtn();
    });
  }
}

// ── Signature modal ───────────────────────────────────────────────────────
function openSigModal(field) {
  activeFieldId = field.id;
  sigModal.classList.remove('hidden');
  clearCanvas();
  sigTypeInput.value = '';
  switchTab('draw');
}

function closeModal() {
  sigModal.classList.add('hidden');
  activeFieldId = null;
}

function clearCanvas() {
  ctx.clearRect(0, 0, sigCanvas.width, sigCanvas.height);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, sigCanvas.width, sigCanvas.height);
}

function switchTab(tab) {
  document.querySelectorAll('.sig-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
  document.getElementById('draw-panel').style.display = tab === 'draw' ? '' : 'none';
  document.getElementById('type-panel').style.display = tab === 'type' ? '' : 'none';
}

// Draw on canvas
let drawing = false;
sigCanvas.addEventListener('pointerdown', e => {
  drawing = true;
  ctx.beginPath();
  const r = sigCanvas.getBoundingClientRect();
  const sx = sigCanvas.width  / r.width;
  const sy = sigCanvas.height / r.height;
  ctx.moveTo((e.clientX - r.left) * sx, (e.clientY - r.top) * sy);
});
sigCanvas.addEventListener('pointermove', e => {
  if (!drawing) return;
  const r = sigCanvas.getBoundingClientRect();
  const sx = sigCanvas.width  / r.width;
  const sy = sigCanvas.height / r.height;
  ctx.lineWidth = 2;
  ctx.lineCap = 'round';
  ctx.strokeStyle = '#1a1a2e';
  ctx.lineTo((e.clientX - r.left) * sx, (e.clientY - r.top) * sy);
  ctx.stroke();
});
sigCanvas.addEventListener('pointerup', () => { drawing = false; });
sigCanvas.addEventListener('pointerleave', () => { drawing = false; });

document.getElementById('clear-canvas-btn').addEventListener('click', clearCanvas);

// Type tab — render text to canvas preview
sigTypeInput.addEventListener('input', () => {
  const text = sigTypeInput.value;
  clearCanvas();
  if (text) {
    ctx.font = `italic 48px "Dancing Script", cursive`;
    ctx.fillStyle = '#1a1a2e';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, sigCanvas.width / 2, sigCanvas.height / 2);
  }
});

document.querySelectorAll('.sig-tab').forEach(tab => {
  tab.addEventListener('click', () => switchTab(tab.dataset.tab));
});

document.getElementById('cancel-sig-btn').addEventListener('click', closeModal);

document.getElementById('confirm-sig-btn').addEventListener('click', () => {
  const activeTab = document.querySelector('.sig-tab.active')?.dataset.tab;
  let dataUrl;

  if (activeTab === 'type') {
    // Render typed text to canvas if not already
    const text = sigTypeInput.value.trim();
    if (!text) { alert('Please draw or type a signature.'); return; }
    clearCanvas();
    ctx.font = `italic 48px "Dancing Script", cursive`;
    ctx.fillStyle = '#1a1a2e';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, sigCanvas.width / 2, sigCanvas.height / 2);
  }
  dataUrl = sigCanvas.toDataURL('image/png');

  if (activeFieldId !== null) {
    fieldValues[activeFieldId] = dataUrl;
    // Update overlay
    const el = pageContainer.querySelector(`[data-field-id="${activeFieldId}"]`);
    if (el) {
      el.classList.add('filled');
      const field = allFields.find(f => f.id === activeFieldId);
      if (field) renderFieldContent(el, field, true);
    }
    updateFinishBtn();
  }
  closeModal();
});

// ── Page navigation ───────────────────────────────────────────────────────
document.getElementById('sign-prev-btn').addEventListener('click', () => {
  if (currentPage > 0) loadPage(currentPage - 1);
});
document.getElementById('sign-next-btn').addEventListener('click', () => {
  if (currentPage < pageCount - 1) loadPage(currentPage + 1);
});

// ── Finish button ─────────────────────────────────────────────────────────
function updateFinishBtn() {
  const myRequired = allFields.filter(f => f.is_mine && f.required);
  const allFilled = myRequired.every(f => fieldValues[f.id] !== undefined);
  document.getElementById('finish-btn').disabled = !allFilled;

  const missing = myRequired.filter(f => fieldValues[f.id] === undefined).length;
  const notice = document.getElementById('required-notice');
  if (missing > 0) {
    notice.textContent = `${missing} required field(s) remaining`;
  } else {
    notice.textContent = '';
  }
}

document.getElementById('finish-btn').addEventListener('click', async () => {
  const btn = document.getElementById('finish-btn');
  btn.disabled = true;
  btn.textContent = 'Submitting…';

  // Validate required fields
  const myRequired = allFields.filter(f => f.is_mine && f.required);
  const missing = myRequired.filter(f => fieldValues[f.id] === undefined);
  if (missing.length > 0) {
    alert(`Please fill in all required fields (${missing.length} remaining).`);
    btn.disabled = false;
    btn.textContent = 'Finish Signing';
    return;
  }

  try {
    const res = await fetch(`/sign/${token}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(fieldValues),
    });
    const data = await res.json();
    if (data.redirect) {
      window.location.href = data.redirect;
    }
  } catch (err) {
    alert('Submission failed. Please try again.');
    btn.disabled = false;
    btn.textContent = 'Finish Signing';
  }
});

// ── Boot ──────────────────────────────────────────────────────────────────
updateFinishBtn();
init();
