/**
 * MicroAI Enterprise Hub - Document AI & Invoice OCR Platform
 * Secure RBAC Client, Batch Ingestion, Vendor Intelligence, Financial Analytics & ERP Integrations
 */

// Application State
const state = {
  authToken: localStorage.getItem('microai_access_token') || null,
  refreshToken: localStorage.getItem('microai_refresh_token') || null,
  currentUser: null,
  currentDocId: null,
  currentDocData: null,
  zoomLevel: 1.0,
  historyFilter: 'ALL',
  historyData: [],
  selectedDocIds: new Set(),
  vendors: [],
  samples: [],
  users: [],
  healthData: null
};

// -----------------------------------------------------------------------------
// DOM Initialization & Session Bootstrap
// -----------------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', async () => {
  initTabs();
  initDropzone();
  initAccordion();
  checkServiceHealth();

  if (state.authToken) {
    const valid = await verifyCurrentSession();
    if (valid) {
      await initializeWorkspace();
      return;
    }
  }

  showAuthOverlay(true);
});

async function initializeWorkspace() {
  showAuthOverlay(false);
  updateUserInterface();
  await Promise.all([
    loadMetrics(),
    loadSampleCards(),
    loadHistory(),
    checkServiceHealth()
  ]);
}

// -----------------------------------------------------------------------------
// Health Diagnostics
// -----------------------------------------------------------------------------
async function checkServiceHealth() {
  try {
    const res = await fetch('/api/health');
    if (!res.ok) return;
    const data = await res.json();
    state.healthData = data;

    const pill = document.getElementById('header-health-pill');
    const textEl = document.getElementById('header-health-text');
    if (pill && textEl) {
      const isHealthy = data.status === 'healthy';
      pill.classList.toggle('degraded', !isHealthy);
      textEl.textContent = isHealthy ? 'Healthy' : 'Degraded';
      pill.title = `Version: ${data.version || '2.0.0'} | OCR: ${data.checks?.ocr_engine || 'ready'} | Uptime: ${data.uptime_seconds || 0}s`;
    }

    const uptimeEl = document.getElementById('stat-service-uptime');
    const checksEl = document.getElementById('stat-service-checks');
    if (uptimeEl && checksEl) {
      uptimeEl.textContent = (data.status || 'healthy').toUpperCase();
      checksEl.textContent = `DB: ${data.checks?.database || 'ok'} | OCR: ${data.checks?.ocr_engine || 'ok'}`;
    }
  } catch (err) {
    const pill = document.getElementById('header-health-pill');
    const textEl = document.getElementById('header-health-text');
    if (pill && textEl) {
      pill.classList.add('degraded');
      textEl.textContent = 'Offline';
    }
  }
}

// -----------------------------------------------------------------------------
// Authenticated HTTP Client (with Automatic Refresh Token Handling)
// -----------------------------------------------------------------------------
async function authFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.authToken) {
    headers.set('Authorization', `Bearer ${state.authToken}`);
  }
  options.headers = headers;
  let response = await fetch(url, options);

  if (response.status === 401 && state.refreshToken) {
    const refreshed = await attemptTokenRefresh();
    if (refreshed) {
      headers.set('Authorization', `Bearer ${state.authToken}`);
      options.headers = headers;
      response = await fetch(url, options);
    } else {
      handleSessionExpired();
      throw new Error("Session expired. Please sign in again.");
    }
  }

  return response;
}

async function attemptTokenRefresh() {
  try {
    const res = await fetch('/api/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: state.refreshToken })
    });
    if (!res.ok) return false;

    const data = await res.json();
    state.authToken = data.access_token;
    state.refreshToken = data.refresh_token;
    localStorage.setItem('microai_access_token', data.access_token);
    localStorage.setItem('microai_refresh_token', data.refresh_token);
    return true;
  } catch (e) {
    return false;
  }
}

function handleSessionExpired() {
  state.authToken = null;
  state.refreshToken = null;
  state.currentUser = null;
  localStorage.removeItem('microai_access_token');
  localStorage.removeItem('microai_refresh_token');
  resetRestrictedNav();
  showAuthOverlay(true);
  showToast("Your session has expired. Please sign in again.", "error");
}

// -----------------------------------------------------------------------------
// Authentication & User Session Logic
// -----------------------------------------------------------------------------
async function verifyCurrentSession() {
  try {
    const res = await authFetch('/api/auth/me');
    if (!res.ok) return false;
    const data = await res.json();
    state.currentUser = data.user;
    state.currentUser.permissions = data.permissions;
    state.currentUser.docCount = data.stats?.documents_processed || 0;
    return true;
  } catch (err) {
    return false;
  }
}

function showAuthOverlay(show) {
  const overlay = document.getElementById('auth-overlay');
  if (show) {
    overlay.classList.remove('hidden');
    overlay.style.display = 'flex';
  } else {
    overlay.classList.add('hidden');
    overlay.style.display = 'none';
  }
}

function switchAuthView(view) {
  const loginView = document.getElementById('auth-view-login');
  const regView = document.getElementById('auth-view-register');
  document.getElementById('login-error-msg').classList.remove('visible');
  document.getElementById('register-error-msg').classList.remove('visible');

  if (view === 'register') {
    loginView.style.display = 'none';
    regView.style.display = 'block';
  } else {
    regView.style.display = 'none';
    loginView.style.display = 'block';
  }
}

function togglePasswordVisibility(inputId, btn) {
  const input = document.getElementById(inputId);
  if (!input) return;
  if (input.type === 'password') {
    input.type = 'text';
    btn.textContent = 'Hide';
  } else {
    input.type = 'password';
    btn.textContent = 'Show';
  }
}

async function handleLoginSubmit(event) {
  event.preventDefault();
  const username = document.getElementById('login-username').value.trim();
  const password = document.getElementById('login-password').value;
  const submitBtn = document.getElementById('btn-login-submit');
  const errMsg = document.getElementById('login-error-msg');

  submitBtn.disabled = true;
  submitBtn.textContent = "Authenticating...";
  errMsg.classList.remove('visible');

  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Authentication failed");

    state.authToken = data.access_token;
    state.refreshToken = data.refresh_token;
    state.currentUser = data.user;
    state.currentUser.permissions = data.permissions;

    localStorage.setItem('microai_access_token', data.access_token);
    localStorage.setItem('microai_refresh_token', data.refresh_token);

    await verifyCurrentSession();
    showToast(`Signed in as ${data.user.full_name}`, "success");
    await initializeWorkspace();
  } catch (err) {
    errMsg.textContent = err.message;
    errMsg.classList.add('visible');
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Sign In to Workspace";
  }
}

async function handleRegisterSubmit(event) {
  event.preventDefault();
  const fullName = document.getElementById('reg-fullname').value.trim();
  const username = document.getElementById('reg-username').value.trim();
  const email = document.getElementById('reg-email').value.trim();
  const password = document.getElementById('reg-password').value;
  const submitBtn = document.getElementById('btn-register-submit');
  const errMsg = document.getElementById('register-error-msg');

  submitBtn.disabled = true;
  submitBtn.textContent = "Creating Account...";
  errMsg.classList.remove('visible');

  try {
    const res = await fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName, username, email, password })
    });
    const data = await res.json();
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
      throw new Error(detail || "Registration failed");
    }

    state.authToken = data.access_token;
    state.refreshToken = data.refresh_token;
    state.currentUser = data.user;
    state.currentUser.permissions = data.permissions;
    state.currentUser.docCount = 0;

    localStorage.setItem('microai_access_token', data.access_token);
    localStorage.setItem('microai_refresh_token', data.refresh_token);

    showToast(`Account created! Logged in as ${data.user.username}`, "success");
    await initializeWorkspace();
  } catch (err) {
    errMsg.textContent = err.message;
    errMsg.classList.add('visible');
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Create Account";
  }
}

async function handleLogout(allDevices = false) {
  try {
    const endpoint = allDevices ? '/api/auth/logout-all' : '/api/auth/logout';
    await authFetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: state.refreshToken })
    });
  } catch (e) {
    // Ignore network error during logout
  }

  toggleProfilePanel(false);
  state.authToken = null;
  state.refreshToken = null;
  state.currentUser = null;
  state.currentDocId = null;
  state.currentDocData = null;
  state.selectedDocIds.clear();
  localStorage.removeItem('microai_access_token');
  localStorage.removeItem('microai_refresh_token');
  resetRestrictedNav();
  switchTab('upload-tab');

  showToast(allDevices ? "Signed out from all devices." : "Signed out successfully.", "info");
  showAuthOverlay(true);
}

function resetRestrictedNav() {
  ['nav-tab-vendors', 'nav-tab-analytics', 'nav-tab-integrations', 'nav-tab-admin'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = 'none';
  });
}

// -----------------------------------------------------------------------------
// Role-Based UI Adaptation & Profile Panel
// -----------------------------------------------------------------------------
function updateUserInterface() {
  if (!state.currentUser) return;
  const user = state.currentUser;

  const initials = (user.full_name || user.username).substring(0, 2).toUpperCase();
  document.getElementById('header-user-avatar').textContent = initials;
  document.getElementById('header-username').textContent = user.username;

  const roleBadge = document.getElementById('header-role-badge');
  roleBadge.textContent = user.role;
  roleBadge.className = `header-role-label role-${user.role}`;

  document.getElementById('panel-avatar-circle').textContent = initials;
  document.getElementById('panel-fullname').textContent = user.full_name;
  document.getElementById('panel-username').textContent = `@${user.username}`;
  document.getElementById('panel-doc-count').textContent = user.docCount ?? 0;

  const panelRole = document.getElementById('panel-role');
  panelRole.textContent = user.role;
  panelRole.className = `profile-role role-${user.role}`;

  document.getElementById('profile-edit-name').value = user.full_name;
  document.getElementById('profile-edit-email').value = user.email;

  const permsBox = document.getElementById('panel-perms-container');
  if (user.permissions && user.permissions.length > 0) {
    permsBox.innerHTML = user.permissions.map(p => `<span class="perm-tag">${escapeHtml(p)}</span>`).join('');
  } else {
    permsBox.innerHTML = '<span style="font-size:0.75rem; color: var(--text-dim);">Read-only access</span>';
  }

  document.getElementById('btn-header-profile').onclick = async () => {
    await verifyCurrentSession();
    document.getElementById('panel-doc-count').textContent = state.currentUser?.docCount ?? 0;
    toggleProfilePanel(true);
  };

  applyRoleRestrictions(user.role);
}

function applyRoleRestrictions(role) {
  const isViewer = role === 'VIEWER';
  const isReviewerPlus = role === 'REVIEWER' || role === 'MANAGER' || role === 'ADMIN';
  const isAdminOrManager = role === 'ADMIN' || role === 'MANAGER';

  document.getElementById('nav-tab-vendors').style.display = isReviewerPlus ? 'inline-block' : 'none';
  document.getElementById('nav-tab-analytics').style.display = isAdminOrManager ? 'inline-block' : 'none';
  document.getElementById('nav-tab-integrations').style.display = isAdminOrManager ? 'inline-block' : 'none';
  document.getElementById('nav-tab-admin').style.display = isAdminOrManager ? 'inline-block' : 'none';

  const btnSyncVendors = document.getElementById('btn-sync-vendors');
  if (btnSyncVendors) btnSyncVendors.style.display = isAdminOrManager ? 'inline-block' : 'none';

  // Upload tab restrictions
  const uploadViewerNotice = document.getElementById('upload-viewer-notice');
  const dropzone = document.getElementById('dropzone');
  const selectFileBtn = document.getElementById('btn-select-file');

  if (isViewer) {
    uploadViewerNotice.classList.add('visible');
    dropzone.style.opacity = '0.55';
    dropzone.style.cursor = 'not-allowed';
    selectFileBtn.disabled = true;
  } else {
    uploadViewerNotice.classList.remove('visible');
    dropzone.style.opacity = '1';
    dropzone.style.cursor = 'pointer';
    selectFileBtn.disabled = false;
  }

  // Review workspace restrictions
  const workspaceReadonlyBanner = document.getElementById('workspace-readonly-banner');
  const btnSaveDraft = document.getElementById('btn-save-draft');
  const btnReject = document.getElementById('btn-reject');
  const btnApprove = document.getElementById('btn-approve');
  const btnAddLineItem = document.getElementById('btn-add-line-item');

  if (isViewer) {
    workspaceReadonlyBanner.classList.add('visible');
    btnSaveDraft.disabled = true;
    btnReject.disabled = true;
    btnApprove.disabled = true;
    if (btnAddLineItem) btnAddLineItem.disabled = true;
  } else {
    workspaceReadonlyBanner.classList.remove('visible');
    btnSaveDraft.disabled = false;
    btnReject.disabled = false;
    btnApprove.disabled = false;
    if (btnAddLineItem) btnAddLineItem.disabled = false;
  }

  const btnDeleteDoc = document.getElementById('btn-delete-doc');
  if (btnDeleteDoc) {
    btnDeleteDoc.style.display = isAdminOrManager ? 'inline-block' : 'none';
  }

  // Bulk approve / export permissions
  const btnBulkApprove = document.getElementById('btn-bulk-approve');
  const btnBulkCsv = document.getElementById('btn-bulk-export-csv');
  const btnBulkJson = document.getElementById('btn-bulk-export-json');
  if (btnBulkApprove) btnBulkApprove.style.display = isReviewerPlus ? 'inline-block' : 'none';
  if (btnBulkCsv) btnBulkCsv.style.display = isReviewerPlus ? 'inline-block' : 'none';
  if (btnBulkJson) btnBulkJson.style.display = isReviewerPlus ? 'inline-block' : 'none';
}

function canAccessAdmin() {
  return state.currentUser && (state.currentUser.role === 'ADMIN' || state.currentUser.role === 'MANAGER');
}

function toggleProfilePanel(show) {
  const panel = document.getElementById('profile-panel');
  if (show) panel.classList.add('open');
  else panel.classList.remove('open');
}

function toggleChangePassForm() {
  document.getElementById('form-change-password').classList.toggle('open');
}

async function handleProfileUpdate(event) {
  event.preventDefault();
  const fullName = document.getElementById('profile-edit-name').value.trim();
  const email = document.getElementById('profile-edit-email').value.trim();

  try {
    const res = await authFetch('/api/auth/me/profile', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName, email })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Update failed");

    state.currentUser.full_name = data.user.full_name;
    state.currentUser.email = data.user.email;
    updateUserInterface();
    showToast("Profile updated successfully.", "success");
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

async function handlePasswordChange(event) {
  event.preventDefault();
  const currentPassword = document.getElementById('pass-current').value;
  const newPassword = document.getElementById('pass-new').value;
  const confirmPassword = document.getElementById('pass-confirm').value;

  if (newPassword !== confirmPassword) {
    showToast("New passwords do not match.", "error");
    return;
  }

  try {
    const res = await authFetch('/api/auth/me/password', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
    });
    const data = await res.json();
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
      throw new Error(detail || "Password change failed");
    }

    document.getElementById('form-change-password').reset();
    toggleChangePassForm();
    showToast("Password updated. Other sessions revoked.", "success");
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

// -----------------------------------------------------------------------------
// Toast Notifications & Loading Overlay
// -----------------------------------------------------------------------------
function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `<span>${escapeHtml(message)}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function toggleLoading(show, title = "Processing Document...", subtitle = "Running OCR & layout parsing...") {
  const overlay = document.getElementById('loading-overlay');
  document.getElementById('loading-text').textContent = title;
  document.getElementById('loading-sub').textContent = subtitle;
  overlay.classList.toggle('active', show);
}

// -----------------------------------------------------------------------------
// Tab Switching
// -----------------------------------------------------------------------------
function initTabs() {
  document.querySelectorAll('.nav-tab-btn').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });
}

function switchTab(tabId) {
  document.querySelectorAll('.nav-tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.toggle('active', p.id === tabId));

  if (tabId === 'history-tab') {
    loadHistory();
  } else if (tabId === 'vendors-tab') {
    loadVendorsDirectory();
  } else if (tabId === 'analytics-tab') {
    loadAnalyticsDashboard();
  } else if (tabId === 'integrations-tab') {
    loadIntegrationsTab();
  } else if (tabId === 'admin-tab') {
    loadAdminDashboard();
    checkServiceHealth();
  }
}

// -----------------------------------------------------------------------------
// Single & Multi-Document Batch File Upload
// -----------------------------------------------------------------------------
function initDropzone() {
  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('file-input');

  dropzone.addEventListener('click', () => {
    if (state.currentUser && state.currentUser.role === 'VIEWER') {
      showToast("Viewer accounts have read-only privileges. Ingestion is restricted.", "error");
      return;
    }
    fileInput.click();
  });

  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    if (state.currentUser && state.currentUser.role === 'VIEWER') {
      showToast("Viewer accounts have read-only privileges. Ingestion is restricted.", "error");
      return;
    }
    const files = Array.from(e.dataTransfer.files || []);
    dispatchUploadSelection(files);
  });

  fileInput.addEventListener('change', (e) => {
    const files = Array.from(e.target.files || []);
    dispatchUploadSelection(files);
    e.target.value = '';
  });
}

function dispatchUploadSelection(files) {
  if (!files || files.length === 0) return;
  if (files.length === 1) {
    handleFileUpload(files[0]);
  } else {
    handleBatchUpload(files);
  }
}

async function handleFileUpload(file) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('auto_process', 'true');

  toggleLoading(true, "Ingesting Document...", `Uploading ${file.name} and executing OCR extraction...`);

  try {
    const res = await authFetch('/api/invoice/upload', {
      method: 'POST',
      body: formData
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Upload failed");

    showToast("OCR extraction completed and vendor directory synchronized.", "success");
    await loadMetrics();
    await openDocumentReview(data.document_id);
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

async function handleBatchUpload(files) {
  if (files.length > 20) {
    showToast("Maximum batch limit is 20 files per job.", "error");
    return;
  }

  const formData = new FormData();
  files.forEach(f => formData.append('files', f));

  toggleLoading(true, "Executing Batch Ingestion...", `Processing ${files.length} invoice documents in parallel...`);

  try {
    const res = await authFetch('/api/enterprise/batch/upload', {
      method: 'POST',
      body: formData
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Batch upload failed");

    renderBatchSummary(data);
    await Promise.all([loadMetrics(), loadHistory()]);
    showToast(`Batch completed: ${data.successfully_processed}/${data.total_documents} processed.`, "success");
  } catch (err) {
    showToast(`Batch error: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

function renderBatchSummary(data) {
  const card = document.getElementById('batch-summary-card');
  const meta = document.getElementById('batch-summary-meta');
  const chips = document.getElementById('batch-doc-chips');
  if (!card || !meta || !chips) return;

  meta.textContent = `Batch ID: ${data.batch_id} | Processed: ${data.successfully_processed}/${data.total_documents} | Failed: ${data.failed_documents}`;
  chips.innerHTML = (data.document_ids || []).map(id => `
    <button type="button" class="batch-doc-chip" onclick="openDocumentReview('${escapeHtml(id)}')">
      Inspect ${escapeHtml(id)}
    </button>
  `).join('');
  card.classList.add('visible');
}

function toggleReferenceTemplates() {
  const body = document.getElementById('templates-body');
  const label = document.getElementById('templates-toggle-label');
  const isOpen = body.classList.toggle('open');
  if (label) label.textContent = isOpen ? 'Hide' : 'Show';
}

// -----------------------------------------------------------------------------
// Reference Invoice Templates Loader
// -----------------------------------------------------------------------------
async function loadSampleCards() {
  try {
    const res = await authFetch('/api/sample-documents');
    if (!res.ok) return;
    const samples = await res.json();
    state.samples = samples;

    const isViewer = state.currentUser && state.currentUser.role === 'VIEWER';
    const grid = document.getElementById('sample-grid');
    grid.innerHTML = samples.map(s => `
      <div class="sample-card">
        <div>
          <span class="sample-tag">${escapeHtml(s.category)}</span>
          <h4 class="sample-name">${escapeHtml(s.name)}</h4>
          <p class="sample-desc">${escapeHtml(s.description)}</p>
        </div>
        <button class="load-sample-btn" ${isViewer ? 'disabled style="opacity:0.4; cursor:not-allowed;"' : ''} onclick="triggerSampleLoad('${s.id}')">
          Run Pipeline
        </button>
      </div>
    `).join('');
  } catch (err) {
    console.error("Failed to load reference documents", err);
  }
}

async function triggerSampleLoad(sampleId) {
  if (state.currentUser && state.currentUser.role === 'VIEWER') {
    showToast("Viewer role is read-only. Cannot ingest documents.", "error");
    return;
  }

  toggleLoading(true, "Processing Template...", "Executing OCR & field parsing...");
  try {
    const res = await authFetch(`/api/sample-documents/load/${sampleId}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Document processing failed");

    showToast("Document parsed and vendor profile synchronized.", "success");
    await loadMetrics();
    await openDocumentReview(data.document_id);
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

// -----------------------------------------------------------------------------
// Side-by-Side Review Workspace Loader & Editor
// -----------------------------------------------------------------------------
async function openDocumentReview(docId) {
  toggleLoading(true, "Opening Document...", "Loading structured outputs and file preview...");
  try {
    const res = await authFetch(`/api/invoice/${docId}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load document");

    state.currentDocId = docId;
    state.currentDocData = data;

    renderDocumentViewer(data.document);
    renderExtractedFields(data.extracted_data, data.ocr_pages);
    renderAuditLogs(data.audit_logs);

    switchTab('review-tab');
  } catch (err) {
    showToast(`Error loading review: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

function renderDocumentViewer(doc) {
  document.getElementById('viewer-filename').textContent = doc.file_name;
  document.getElementById('viewer-status-badge').textContent = doc.upload_status;

  const viewerBody = document.getElementById('viewer-body');
  viewerBody.innerHTML = '';
  state.zoomLevel = 1.0;

  const fileUrl = `/api/invoice/${doc.id}/file?token=${encodeURIComponent(state.authToken || '')}`;
  const isPdf = doc.mime_type === 'application/pdf' || doc.file_name.toLowerCase().endsWith('.pdf');

  if (isPdf) {
    const iframe = document.createElement('iframe');
    iframe.src = fileUrl;
    iframe.style.width = '100%';
    iframe.style.height = '100%';
    iframe.style.border = 'none';
    iframe.id = 'doc-preview-element';
    viewerBody.appendChild(iframe);
  } else {
    const imgWrapper = document.createElement('div');
    imgWrapper.style.cssText = 'width:100%;height:100%;overflow:auto;display:flex;align-items:flex-start;justify-content:center;padding:1.5rem;';

    const img = document.createElement('img');
    img.src = fileUrl;
    img.id = 'doc-preview-element';
    img.style.cssText = 'max-width:100%;object-fit:contain;border-radius:var(--radius-md);box-shadow:0 10px 30px rgba(0,0,0,0.5);transition:transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);';
    imgWrapper.appendChild(img);
    viewerBody.appendChild(imgWrapper);
  }
  updateZoomDisplay();
}

function adjustZoom(delta) {
  state.zoomLevel = Math.max(0.5, Math.min(3.0, state.zoomLevel + delta));
  applyZoom();
}

function resetZoom() {
  state.zoomLevel = 1.0;
  applyZoom();
}

function applyZoom() {
  const el = document.getElementById('doc-preview-element');
  if (el && el.tagName === 'IMG') {
    el.style.transform = `scale(${state.zoomLevel})`;
    el.style.transformOrigin = 'top center';
  }
  updateZoomDisplay();
}

function updateZoomDisplay() {
  const indicator = document.getElementById('zoom-indicator');
  if (indicator) indicator.textContent = `${Math.round(state.zoomLevel * 100)}%`;
}

function renderExtractedFields(ext, ocrPages) {
  if (!ext) return;

  const subtotalField = document.getElementById('field-subtotal');
  if (subtotalField) delete subtotalField.dataset.userEdited;

  document.getElementById('field-vendor-name').value = ext.vendor_name || '';
  document.getElementById('field-invoice-number').value = ext.invoice_number || '';
  document.getElementById('field-invoice-date').value = ext.invoice_date || '';
  document.getElementById('field-due-date').value = ext.due_date || '';
  document.getElementById('field-gst-number').value = ext.gst_number || '';

  document.getElementById('field-subtotal').value = (ext.subtotal !== null && ext.subtotal !== undefined) ? ext.subtotal : '';
  document.getElementById('field-tax-amount').value = (ext.tax_amount !== null && ext.tax_amount !== undefined) ? ext.tax_amount : '';
  document.getElementById('field-discount').value = (ext.discount !== null && ext.discount !== undefined) ? ext.discount : '';
  document.getElementById('field-total-amount').value = (ext.total_amount !== null && ext.total_amount !== undefined) ? ext.total_amount : '';
  document.getElementById('field-currency').value = ext.currency || 'USD';
  document.getElementById('field-review-notes').value = ext.validation_notes || '';

  const confBadge = document.getElementById('confidence-badge');
  const confScore = Math.round(ext.confidence_score || 0);
  confBadge.textContent = `Confidence: ${confScore}%`;
  confBadge.style.color = confScore > 80 ? 'var(--accent-emerald)' : (confScore > 50 ? 'var(--accent-amber)' : 'var(--accent-rose)');

  const statusBadge = document.getElementById('review-badge-status');
  statusBadge.textContent = ext.review_status;
  statusBadge.className = `doc-badge badge-${ext.review_status.toLowerCase().replace('_', '-')}`;

  const flagsBox = document.getElementById('validation-flags-box');
  const flags = (ext.validation_flags || []).filter(f => f.severity === 'warning' || f.severity === 'error');
  if (flags.length > 0) {
    flagsBox.innerHTML = `<strong>Automated Validation Checks:</strong> ` +
      flags.map(f => `<div style="margin-top:0.25rem;">• [${escapeHtml(f.field)}] ${escapeHtml(f.message)}</div>`).join('');
    flagsBox.classList.add('visible');
  } else {
    flagsBox.classList.remove('visible');
    flagsBox.innerHTML = '';
  }

  const rawTextEl = document.getElementById('raw-ocr-text');
  if (ocrPages && ocrPages.length > 0) {
    rawTextEl.value = ocrPages.map(p => `--- PAGE ${p.page_number} ---\n${p.raw_text}`).join('\n\n');
  } else {
    rawTextEl.value = "No OCR text extracted.";
  }

  renderLineItems(ext.line_items || []);
}

function renderLineItems(items) {
  const tbody = document.getElementById('line-items-tbody');
  const isViewer = state.currentUser && state.currentUser.role === 'VIEWER';
  tbody.innerHTML = '';

  if (!items || items.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-dim); padding: 1.5rem;">No itemized line items detected.</td></tr>`;
    return;
  }

  items.forEach(item => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><input type="text" class="line-item-input item-desc" value="${escapeHtml(item.item_name || '')}" ${isViewer ? 'readonly' : ''} placeholder="Description"></td>
      <td><input type="number" step="1" class="line-item-input item-qty" value="${item.quantity || 1}" ${isViewer ? 'readonly' : ''} oninput="recalcLineTotal(this)"></td>
      <td><input type="number" step="0.01" class="line-item-input item-price" value="${item.unit_price || 0}" ${isViewer ? 'readonly' : ''} oninput="recalcLineTotal(this)"></td>
      <td><input type="number" step="0.01" class="line-item-input item-tax" value="${item.tax_percent || 0}" ${isViewer ? 'readonly' : ''} oninput="recalcLineTotal(this)"></td>
      <td><input type="number" step="0.01" class="line-item-input item-total" value="${item.line_total || 0}" ${isViewer ? 'readonly' : ''} oninput="recalcTotals()"></td>
      <td style="text-align: center;">
        <button type="button" class="btn-remove-line" ${isViewer ? 'disabled style="opacity:0.3;"' : ''} onclick="removeLineItemRow(this)" title="Remove item">×</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function addLineItemRow() {
  const tbody = document.getElementById('line-items-tbody');
  if (state.currentUser && state.currentUser.role === 'VIEWER') return;

  if (tbody.children.length === 1 && tbody.children[0].children.length === 1) {
    tbody.innerHTML = '';
  }

  const tr = document.createElement('tr');
  tr.innerHTML = `
    <td><input type="text" class="line-item-input item-desc" placeholder="New item description"></td>
    <td><input type="number" step="1" class="line-item-input item-qty" value="1" oninput="recalcLineTotal(this)"></td>
    <td><input type="number" step="0.01" class="line-item-input item-price" value="0.00" oninput="recalcLineTotal(this)"></td>
    <td><input type="number" step="0.01" class="line-item-input item-tax" value="0.00" oninput="recalcLineTotal(this)"></td>
    <td><input type="number" step="0.01" class="line-item-input item-total" value="0.00" oninput="recalcTotals()"></td>
    <td style="text-align: center;"><button type="button" class="btn-remove-line" onclick="removeLineItemRow(this)" title="Remove item">×</button></td>
  `;
  tbody.appendChild(tr);
}

function markSubtotalEdited() {
  const subtotalField = document.getElementById('field-subtotal');
  if (subtotalField) subtotalField.dataset.userEdited = 'true';
}

function removeLineItemRow(btn) {
  const subtotalField = document.getElementById('field-subtotal');
  if (subtotalField) delete subtotalField.dataset.userEdited;
  btn.closest('tr').remove();
  recalcTotals();
}

function recalcLineTotal(input) {
  const subtotalField = document.getElementById('field-subtotal');
  if (subtotalField) delete subtotalField.dataset.userEdited;
  const row = input.closest('tr');
  const qty = parseFloat(row.querySelector('.item-qty').value) || 0;
  const price = parseFloat(row.querySelector('.item-price').value) || 0;
  row.querySelector('.item-total').value = (qty * price).toFixed(2);
  recalcTotals();
}

function recalcTotals() {
  let subtotal = 0;
  document.querySelectorAll('#line-items-tbody tr').forEach(row => {
    const totalInput = row.querySelector('.item-total');
    if (totalInput) subtotal += parseFloat(totalInput.value) || 0;
  });

  const subtotalField = document.getElementById('field-subtotal');
  if (subtotal > 0 && subtotalField && !subtotalField.dataset.userEdited) {
    subtotalField.value = subtotal.toFixed(2);
  }

  const tax = parseFloat(document.getElementById('field-tax-amount').value) || 0;
  const discount = parseFloat(document.getElementById('field-discount').value) || 0;
  const effectiveSubtotal = parseFloat(subtotalField ? subtotalField.value : '') || 0;
  const grandTotal = effectiveSubtotal + tax - discount;
  document.getElementById('field-total-amount').value = Math.max(0, grandTotal).toFixed(2);
}

function renderAuditLogs(logs) {
  const list = document.getElementById('audit-list');
  list.innerHTML = '';

  if (!logs || logs.length === 0) {
    list.innerHTML = '<div style="color: var(--text-dim); font-size: 0.8rem;">No audit records available.</div>';
    return;
  }

  logs.forEach(log => {
    const item = document.createElement('div');
    item.className = 'audit-entry';
    const timeFormatted = new Date(log.created_at).toLocaleString();
    let detailsStr = '';
    try {
      const parsed = typeof log.details === 'string' ? JSON.parse(log.details) : log.details;
      detailsStr = Object.entries(parsed).map(([k, v]) => `${k}: ${v}`).join(' | ');
    } catch (e) {
      detailsStr = log.details || '';
    }

    item.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.2rem;">
        <strong style="color: var(--accent-cyan); font-size: 0.78rem;">${escapeHtml(log.action)}</strong>
        <span style="color: var(--text-dim); font-size: 0.7rem;">${escapeHtml(timeFormatted)}</span>
      </div>
      <div style="color: var(--text-muted); font-size: 0.75rem;">${escapeHtml(detailsStr)}</div>
    `;
    list.appendChild(item);
  });
}

// -----------------------------------------------------------------------------
// Review Submission & Export
// -----------------------------------------------------------------------------
async function submitReview(status) {
  if (!state.currentDocId) {
    showToast("No active document loaded.", "error");
    return;
  }

  if (state.currentUser && state.currentUser.role === 'VIEWER') {
    showToast("Permission denied: Viewer accounts cannot modify or approve invoices.", "error");
    return;
  }

  const lineItems = [];
  document.querySelectorAll('#line-items-tbody tr').forEach(row => {
    const desc = row.querySelector('.item-desc');
    if (!desc) return;
    lineItems.push({
      item_name: desc.value.trim() || "Item",
      quantity: parseFloat(row.querySelector('.item-qty').value) || 1,
      unit_price: parseFloat(row.querySelector('.item-price').value) || 0,
      tax_percent: parseFloat(row.querySelector('.item-tax').value) || 0,
      line_total: parseFloat(row.querySelector('.item-total').value) || 0
    });
  });

  const payload = {
    vendor_name: document.getElementById('field-vendor-name').value.trim(),
    invoice_number: document.getElementById('field-invoice-number').value.trim(),
    invoice_date: document.getElementById('field-invoice-date').value.trim(),
    due_date: document.getElementById('field-due-date').value.trim(),
    gst_number: document.getElementById('field-gst-number').value.trim(),
    subtotal: parseFloat(document.getElementById('field-subtotal').value) || 0,
    tax_amount: parseFloat(document.getElementById('field-tax-amount').value) || 0,
    discount: parseFloat(document.getElementById('field-discount').value) || 0,
    total_amount: parseFloat(document.getElementById('field-total-amount').value) || 0,
    currency: document.getElementById('field-currency').value.trim() || 'USD',
    review_status: status,
    notes: document.getElementById('field-review-notes').value.trim(),
    line_items: lineItems
  };

  toggleLoading(true, "Saving Verification...", `Persisting invoice changes with status [${status}]...`);

  try {
    const res = await authFetch(`/api/invoice/${state.currentDocId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Save failed");

    showToast(`Invoice updated: ${status}`, "success");
    await loadMetrics();
    await openDocumentReview(state.currentDocId);
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

async function downloadExport(format) {
  if (!state.currentDocId) {
    showToast("No document loaded to export.", "error");
    return;
  }

  try {
    const res = await authFetch(`/api/invoice/${state.currentDocId}/export?format=${format}`);
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Export failed");
    }

    const blob = await res.blob();
    triggerBlobDownload(blob, `invoice_${state.currentDocId}.${format}`);
    showToast(`Exported invoice as ${format.toUpperCase()}`, "success");
  } catch (err) {
    showToast(`Export error: ${err.message}`, "error");
  }
}

function triggerBlobDownload(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

// -----------------------------------------------------------------------------
// Document History, Filter & Bulk Actions
// -----------------------------------------------------------------------------
async function loadHistory() {
  try {
    const res = await authFetch('/api/invoice/history');
    if (!res.ok) return;
    const data = await res.json();
    state.historyData = data.documents || [];

    updateMetricPills(data.stats);
    filterHistoryTable();
  } catch (err) {
    console.error("Failed to load document history", err);
  }
}

async function loadMetrics() {
  try {
    const res = await authFetch('/api/invoice/history');
    if (!res.ok) return;
    const data = await res.json();
    updateMetricPills(data.stats);
  } catch (err) {
    // Ignore
  }
}

function updateMetricPills(stats) {
  if (!stats) return;
  document.getElementById('metric-total').textContent = stats.total || 0;
  document.getElementById('metric-review').textContent = stats.needs_review || 0;
  document.getElementById('metric-verified').textContent = stats.verified || 0;
  document.getElementById('metric-approved').textContent = stats.approved || 0;
}

function setHistoryFilter(status, btn) {
  state.historyFilter = status;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  filterHistoryTable();
}

function getFilteredHistory() {
  const searchTerm = (document.getElementById('history-search').value || '').toLowerCase().trim();
  return state.historyData.filter(doc => {
    const matchesFilter = state.historyFilter === 'ALL' ||
      (doc.review_status && doc.review_status.toUpperCase() === state.historyFilter) ||
      (doc.upload_status && doc.upload_status.toUpperCase() === state.historyFilter);

    const vendor = (doc.vendor_name || '').toLowerCase();
    const invNum = (doc.invoice_number || '').toLowerCase();
    const fileName = (doc.file_name || '').toLowerCase();
    const matchesSearch = !searchTerm || vendor.includes(searchTerm) || invNum.includes(searchTerm) || fileName.includes(searchTerm);
    return matchesFilter && matchesSearch;
  });
}

function filterHistoryTable() {
  const tbody = document.getElementById('history-tbody');
  tbody.innerHTML = '';
  const filtered = getFilteredHistory();

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; color: var(--text-dim); padding: 2rem;">No documents found matching filters.</td></tr>`;
    updateBulkActionBar();
    return;
  }

  const canDelete = state.currentUser && (state.currentUser.role === 'ADMIN' || state.currentUser.role === 'MANAGER');

  filtered.forEach(doc => {
    const tr = document.createElement('tr');
    const status = doc.review_status || doc.upload_status || 'UPLOADED';
    const statusClass = `badge-${status.toLowerCase().replace('_', '-')}`;
    const dateFormatted = doc.invoice_date || (doc.created_at ? doc.created_at.substring(0, 10) : '--');
    const totalFormatted = doc.total_amount ? `${doc.currency || '$'}${parseFloat(doc.total_amount).toFixed(2)}` : '--';
    const confFormatted = doc.confidence_score ? `${Math.round(doc.confidence_score)}%` : '--';
    const checked = state.selectedDocIds.has(doc.id) ? 'checked' : '';

    tr.innerHTML = `
      <td style="text-align: center;">
        <input type="checkbox" class="table-checkbox history-row-cb" value="${escapeHtml(doc.id)}" ${checked} onchange="toggleDocSelection('${escapeHtml(doc.id)}', this.checked)">
      </td>
      <td><strong>${escapeHtml(doc.vendor_name || 'Vendor Pending')}</strong></td>
      <td><code>${escapeHtml(doc.invoice_number || doc.id)}</code></td>
      <td>${escapeHtml(dateFormatted)}</td>
      <td><strong>${escapeHtml(totalFormatted)}</strong></td>
      <td>${escapeHtml(confFormatted)}</td>
      <td><span class="doc-badge ${statusClass}">${escapeHtml(status)}</span></td>
      <td style="color: var(--text-dim); font-size: 0.78rem;">${escapeHtml(doc.file_name)}</td>
      <td style="white-space: nowrap;">
        <button class="btn-secondary" style="padding: 0.3rem 0.65rem; font-size: 0.75rem;" onclick="openDocumentReview('${escapeHtml(doc.id)}')">
          Inspect
        </button>
        ${canDelete ? `
          <button class="btn-deactivate" style="padding: 0.3rem 0.65rem; font-size: 0.75rem; margin-left: 0.35rem;" onclick="handleDeleteDocument('${escapeHtml(doc.id)}')">
            Delete
          </button>
        ` : ''}
      </td>
    `;
    tbody.appendChild(tr);
  });

  updateBulkActionBar();
}

function toggleDocSelection(docId, checked) {
  if (checked) state.selectedDocIds.add(docId);
  else state.selectedDocIds.delete(docId);
  updateBulkActionBar();
}

function toggleSelectAllHistory(checked) {
  const filtered = getFilteredHistory();
  if (checked) {
    filtered.forEach(d => state.selectedDocIds.add(d.id));
  } else {
    filtered.forEach(d => state.selectedDocIds.delete(d.id));
  }
  filterHistoryTable();
}

function clearHistorySelection() {
  state.selectedDocIds.clear();
  const selectAll = document.getElementById('history-select-all');
  if (selectAll) selectAll.checked = false;
  filterHistoryTable();
}

function updateBulkActionBar() {
  const bar = document.getElementById('bulk-action-bar');
  const countEl = document.getElementById('bulk-selected-count');
  if (!bar || !countEl) return;

  const count = state.selectedDocIds.size;
  countEl.textContent = count;
  bar.classList.toggle('visible', count > 0);
}

async function handleBulkApprove() {
  const ids = Array.from(state.selectedDocIds);
  if (ids.length === 0) return;

  toggleLoading(true, "Bulk Approving...", `Approving ${ids.length} selected invoice(s)...`);
  try {
    const res = await authFetch('/api/enterprise/invoices/bulk-approve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: ids })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Bulk approve failed");

    showToast(`Approved ${data.approved_count} invoice(s).`, "success");
    clearHistorySelection();
    await loadHistory();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}

async function handleBulkExport(format) {
  const ids = Array.from(state.selectedDocIds);
  if (ids.length === 0) return;

  try {
    const res = await authFetch('/api/enterprise/invoices/bulk-export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: ids, format })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Bulk export failed");
    }
    const blob = await res.blob();
    triggerBlobDownload(blob, `bulk_invoices.${format}`);
    showToast(`Exported ${ids.length} invoice(s) as ${format.toUpperCase()}`, "success");
  } catch (err) {
    showToast(`Export error: ${err.message}`, "error");
  }
}

// -----------------------------------------------------------------------------
// Vendor Master Intelligence Directory
// -----------------------------------------------------------------------------
async function loadVendorsDirectory() {
  try {
    const res = await authFetch('/api/enterprise/vendors');
    if (!res.ok) return;
    const data = await res.json();
    state.vendors = data.vendors || [];
    renderVendorsTable();
  } catch (err) {
    console.error("Failed to load vendors", err);
  }
}

function renderVendorsTable() {
  const tbody = document.getElementById('vendors-tbody');
  if (!tbody) return;
  const search = (document.getElementById('vendor-search')?.value || '').toLowerCase().trim();
  const canManage = canAccessAdmin();

  const filtered = state.vendors.filter(v =>
    !search ||
    (v.name || '').toLowerCase().includes(search) ||
    (v.gstin || '').toLowerCase().includes(search) ||
    (v.email || '').toLowerCase().includes(search)
  );

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-dim); padding: 2rem;">No vendors recorded yet. Process invoices to populate vendor intelligence automatically.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map(v => `
    <tr>
      <td><strong>${escapeHtml(v.name)}</strong></td>
      <td><code>${escapeHtml(v.gstin || '--')}</code></td>
      <td>${v.total_invoices || 0}</td>
      <td><strong style="color: var(--accent-emerald);">${Number(v.total_spend || 0).toFixed(2)}</strong></td>
      <td style="color: var(--text-muted);">${escapeHtml(v.email || '--')}</td>
      <td style="color: var(--text-muted);">${escapeHtml(v.phone || '--')}</td>
      <td style="text-align: right;">
        ${canManage ? `
          <button type="button" class="btn-secondary" style="padding: 0.3rem 0.65rem; font-size: 0.75rem;" onclick="openVendorModal('${escapeHtml(v.id)}')">
            Edit Profile
          </button>
        ` : '<span style="color: var(--text-dim); font-size: 0.75rem;">Read Only</span>'}
      </td>
    </tr>
  `).join('');
}

async function syncVendorsCatalog() {
  try {
    const res = await authFetch('/api/enterprise/vendors/sync', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Sync failed");
    state.vendors = data.vendors || [];
    renderVendorsTable();
    showToast(`Reconciled ${data.synced_vendors} vendor records.`, "success");
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

function openVendorModal(vendorId) {
  const vendor = state.vendors.find(v => v.id === vendorId);
  if (!vendor) return;
  document.getElementById('edit-vendor-id').value = vendor.id;
  document.getElementById('vendor-modal-title').textContent = `Edit Vendor: ${vendor.name}`;
  document.getElementById('edit-vendor-email').value = vendor.email || '';
  document.getElementById('edit-vendor-phone').value = vendor.phone || '';
  document.getElementById('edit-vendor-address').value = vendor.address || '';
  document.getElementById('modal-edit-vendor').classList.remove('hidden');
}

function closeVendorModal() {
  document.getElementById('modal-edit-vendor').classList.add('hidden');
}

async function handleSaveVendor(event) {
  event.preventDefault();
  const vendorId = document.getElementById('edit-vendor-id').value;
  const payload = {
    email: document.getElementById('edit-vendor-email').value.trim(),
    phone: document.getElementById('edit-vendor-phone').value.trim(),
    address: document.getElementById('edit-vendor-address').value.trim()
  };

  try {
    const res = await authFetch(`/api/enterprise/vendors/${vendorId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Vendor update failed");
    closeVendorModal();
    showToast("Vendor profile updated.", "success");
    await loadVendorsDirectory();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

// -----------------------------------------------------------------------------
// Executive Financial Analytics Tab
// -----------------------------------------------------------------------------
async function loadAnalyticsDashboard() {
  if (!canAccessAdmin()) return;
  try {
    const res = await authFetch('/api/enterprise/analytics');
    if (!res.ok) return;
    const data = await res.json();
    const a = data.analytics;
    if (!a) return;

    document.getElementById('analytics-total-spend').textContent = Number(a.summary.total_spend || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    document.getElementById('analytics-total-invoices').textContent = `${a.summary.total_invoices || 0} Processed Invoices`;
    document.getElementById('analytics-total-tax').textContent = Number(a.summary.total_tax || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    document.getElementById('analytics-total-discount').textContent = Number(a.summary.total_discount || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    document.getElementById('analytics-avg-confidence').textContent = `${a.summary.avg_confidence || 0}%`;

    renderStatusBars(a.status_distribution || {}, a.summary.total_invoices || 0);
    renderMonthlyTrendBars(a.monthly_trends || []);
    renderTopVendorBars(a.top_vendors || []);
    renderCurrencyBreakdown(a.currencies || []);
  } catch (err) {
    console.error("Failed to load analytics", err);
  }
}

function renderStatusBars(dist, total) {
  const el = document.getElementById('analytics-status-bars');
  const entries = Object.entries(dist);
  if (entries.length === 0) {
    el.innerHTML = '<div style="color: var(--text-dim); font-size: 0.82rem;">No invoice status data available yet.</div>';
    return;
  }
  el.innerHTML = entries.map(([status, count]) => {
    const pct = total > 0 ? Math.round((count / total) * 100) : 0;
    const colorClass = status === 'APPROVED' ? 'emerald' : (status === 'NEEDS_REVIEW' ? 'amber' : 'cyan');
    return `
      <div class="bar-row">
        <div class="bar-row-meta">
          <span><strong>${escapeHtml(status)}</strong></span>
          <span style="color: var(--text-muted);">${count} (${pct}%)</span>
        </div>
        <div class="bar-track"><div class="bar-fill ${colorClass}" style="width: ${pct}%;"></div></div>
      </div>
    `;
  }).join('');
}

function renderMonthlyTrendBars(trends) {
  const el = document.getElementById('analytics-monthly-bars');
  if (!trends.length) {
    el.innerHTML = '<div style="color: var(--text-dim); font-size: 0.82rem;">No dated invoices available yet.</div>';
    return;
  }
  const maxSpend = Math.max(...trends.map(t => Number(t.spend || 0)), 1);
  el.innerHTML = trends.map(t => {
    const pct = Math.round((Number(t.spend || 0) / maxSpend) * 100);
    return `
      <div class="bar-row">
        <div class="bar-row-meta">
          <span><code>${escapeHtml(t.month)}</code> (${t.cnt} inv)</span>
          <strong>${Number(t.spend || 0).toFixed(2)}</strong>
        </div>
        <div class="bar-track"><div class="bar-fill cyan" style="width: ${pct}%;"></div></div>
      </div>
    `;
  }).join('');
}

function renderTopVendorBars(vendors) {
  const el = document.getElementById('analytics-top-vendors');
  if (!vendors.length) {
    el.innerHTML = '<div style="color: var(--text-dim); font-size: 0.82rem;">No vendor spend recorded yet.</div>';
    return;
  }
  const maxSpend = Math.max(...vendors.map(v => Number(v.total_spend || 0)), 1);
  el.innerHTML = vendors.map(v => {
    const pct = Math.round((Number(v.total_spend || 0) / maxSpend) * 100);
    return `
      <div class="bar-row">
        <div class="bar-row-meta">
          <span><strong>${escapeHtml(v.name)}</strong> (${v.total_invoices} inv)</span>
          <strong style="color: var(--accent-emerald);">${Number(v.total_spend || 0).toFixed(2)}</strong>
        </div>
        <div class="bar-track"><div class="bar-fill emerald" style="width: ${pct}%;"></div></div>
      </div>
    `;
  }).join('');
}

function renderCurrencyBreakdown(currencies) {
  const el = document.getElementById('analytics-currencies');
  if (!currencies.length) {
    el.innerHTML = '<div style="color: var(--text-dim); font-size: 0.82rem;">No currency metrics available yet.</div>';
    return;
  }
  el.innerHTML = currencies.map(c => `
    <div style="display:flex; justify-content:space-between; padding:0.65rem 0; border-bottom:1px solid rgba(38,51,77,0.5);">
      <span><strong style="color: var(--accent-cyan);">${escapeHtml(c.currency || 'USD')}</strong> <span style="color:var(--text-dim); font-size:0.78rem;">(${c.count} invoices)</span></span>
      <strong>${Number(c.total || 0).toFixed(2)}</strong>
    </div>
  `).join('');
}

// -----------------------------------------------------------------------------
// Integrations Tab (API Keys & Webhooks)
// -----------------------------------------------------------------------------
async function loadIntegrationsTab() {
  if (!canAccessAdmin()) return;
  try {
    const [keysRes, whRes] = await Promise.all([
      authFetch('/api/enterprise/api-keys'),
      authFetch('/api/enterprise/webhooks')
    ]);
    if (keysRes.ok) {
      const kData = await keysRes.json();
      renderApiKeysTable(kData.keys || []);
    }
    if (whRes.ok) {
      const wData = await whRes.json();
      renderWebhooksTable(wData.webhooks || []);
    }
  } catch (err) {
    console.error("Failed to load integrations", err);
  }
}

function renderApiKeysTable(keys) {
  const tbody = document.getElementById('apikeys-tbody');
  if (!tbody) return;
  if (!keys.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-dim); padding:1.25rem;">No API keys issued yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = keys.map(k => `
    <tr>
      <td><strong>${escapeHtml(k.name)}</strong></td>
      <td><code>${escapeHtml(k.prefix)}...</code></td>
      <td><span class="doc-badge ${k.revoked ? 'badge-rejected' : 'badge-approved'}">${k.revoked ? 'REVOKED' : 'ACTIVE'}</span></td>
      <td style="color:var(--text-dim); font-size:0.75rem;">${k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : 'Never'}</td>
      <td style="text-align:right;">
        ${!k.revoked ? `<button type="button" class="btn-deactivate" onclick="revokeApiKey('${escapeHtml(k.id)}')">Revoke</button>` : '--'}
      </td>
    </tr>
  `).join('');
}

async function handleCreateApiKey(event) {
  event.preventDefault();
  const name = document.getElementById('apikey-name').value.trim();
  const expiresInDays = parseInt(document.getElementById('apikey-expiry').value, 10) || 365;

  try {
    const res = await authFetch('/api/enterprise/api-keys', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, expires_in_days: expiresInDays })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "API key creation failed");

    document.getElementById('apikey-reveal-value').textContent = data.api_key;
    document.getElementById('apikey-reveal-box').classList.add('visible');
    document.getElementById('apikey-name').value = '';
    showToast("API key generated. Copy it securely now.", "success");
    await loadIntegrationsTab();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

async function revokeApiKey(keyId) {
  if (!confirm("Revoke this API key immediately? Any ERP integration using it will fail authentication.")) return;
  try {
    const res = await authFetch(`/api/enterprise/api-keys/${keyId}/revoke`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Revoke failed");
    showToast("API key revoked.", "success");
    await loadIntegrationsTab();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

function renderWebhooksTable(webhooks) {
  const tbody = document.getElementById('webhooks-tbody');
  if (!tbody) return;
  if (!webhooks.length) {
    tbody.innerHTML = `<tr><td colspan="3" style="text-align:center; color:var(--text-dim); padding:1.25rem;">No webhooks registered yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = webhooks.map(w => `
    <tr>
      <td><code>${escapeHtml(w.url)}</code></td>
      <td style="font-size:0.75rem; color:var(--text-muted);">${escapeHtml((w.events || []).join(', '))}</td>
      <td style="text-align:right;">
        <button type="button" class="btn-deactivate" onclick="deleteWebhookItem('${escapeHtml(w.id)}')">Remove</button>
      </td>
    </tr>
  `).join('');
}

async function handleCreateWebhook(event) {
  event.preventDefault();
  const url = document.getElementById('webhook-url').value.trim();
  const events = Array.from(document.querySelectorAll('.wh-event-cb:checked')).map(cb => cb.value);

  if (events.length === 0) {
    showToast("Select at least one webhook event.", "error");
    return;
  }

  try {
    const res = await authFetch('/api/enterprise/webhooks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, events })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Webhook registration failed");

    document.getElementById('webhook-reveal-secret').textContent = data.webhook.secret;
    document.getElementById('webhook-reveal-box').classList.add('visible');
    document.getElementById('webhook-url').value = '';
    showToast("Webhook registered with HMAC-SHA256 signing secret.", "success");
    await loadIntegrationsTab();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

async function deleteWebhookItem(webhookId) {
  try {
    const res = await authFetch(`/api/enterprise/webhooks/${webhookId}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Delete failed");
    showToast("Webhook unregistered.", "success");
    await loadIntegrationsTab();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

async function copyTextFromId(elementId) {
  const el = document.getElementById(elementId);
  if (!el) return;
  try {
    await navigator.clipboard.writeText(el.textContent);
    showToast("Copied to clipboard.", "success");
  } catch (e) {
    showToast("Copy failed—please copy manually.", "info");
  }
}

// -----------------------------------------------------------------------------
// Admin & Security Dashboard Functions
// -----------------------------------------------------------------------------
async function loadAdminDashboard() {
  if (!canAccessAdmin()) return;

  try {
    const [usersRes, auditRes, dashRes] = await Promise.all([
      authFetch('/api/auth/admin/users'),
      authFetch('/api/auth/admin/audit-logs'),
      state.currentUser?.role === 'ADMIN' ? authFetch('/api/auth/admin/dashboard') : Promise.resolve(null)
    ]);

    if (usersRes.ok) {
      const usersData = await usersRes.json();
      state.users = usersData.users || [];
      document.getElementById('stat-total-users').textContent = state.users.length;
      document.getElementById('stat-active-users').textContent = `${state.users.filter(u => u.is_active).length} Active Accounts`;
      renderUsersTable(state.users);
    }

    if (dashRes && dashRes.ok) {
      const dashData = await dashRes.json();
      document.getElementById('stat-total-docs').textContent = dashData.document_stats.total;
      document.getElementById('stat-audit-count').textContent = dashData.recent_audit.length;
      renderSystemAuditLogs(dashData.recent_audit);
    } else if (auditRes.ok) {
      const auditData = await auditRes.json();
      document.getElementById('stat-total-docs').textContent = state.historyData.length;
      document.getElementById('stat-audit-count').textContent = auditData.logs.length;
      renderSystemAuditLogs(auditData.logs || []);
    }
  } catch (err) {
    console.error("Failed to load admin dashboard", err);
  }
}

function renderUsersTable(users) {
  const tbody = document.getElementById('users-tbody');
  tbody.innerHTML = '';
  const isAdmin = state.currentUser && state.currentUser.role === 'ADMIN';

  users.forEach(u => {
    const tr = document.createElement('tr');
    if (!u.is_active) tr.classList.add('user-inactive');

    const initials = (u.full_name || u.username).substring(0, 2).toUpperCase();
    const isSelf = state.currentUser && state.currentUser.id === u.id;

    tr.innerHTML = `
      <td>
        <div class="user-avatar-small">${initials}</div>
        <strong style="font-size: 0.85rem;">${escapeHtml(u.full_name)}</strong>
        <span style="color: var(--text-dim); font-size: 0.75rem; margin-left: 0.35rem;">@${escapeHtml(u.username)}</span>
      </td>
      <td style="color: var(--text-muted);">${escapeHtml(u.email)}</td>
      <td>
        ${isAdmin && !isSelf ? `
          <select class="role-select-inline" onchange="handleUserRoleChange('${escapeHtml(u.id)}', this.value)">
            <option value="VIEWER" ${u.role === 'VIEWER' ? 'selected' : ''}>VIEWER</option>
            <option value="REVIEWER" ${u.role === 'REVIEWER' ? 'selected' : ''}>REVIEWER</option>
            <option value="MANAGER" ${u.role === 'MANAGER' ? 'selected' : ''}>MANAGER</option>
            <option value="ADMIN" ${u.role === 'ADMIN' ? 'selected' : ''}>ADMIN</option>
          </select>
        ` : `<span class="role-badge-sm role-${escapeHtml(u.role)}">${escapeHtml(u.role)}</span>`}
      </td>
      <td>
        <span class="doc-badge ${u.is_active ? 'badge-approved' : 'badge-rejected'}" style="font-size: 0.68rem;">
          ${u.is_active ? 'ACTIVE' : 'DEACTIVATED'}
        </span>
      </td>
      <td style="color: var(--text-dim); font-size: 0.75rem;">
        ${u.last_login ? new Date(u.last_login).toLocaleDateString() : (u.created_at ? new Date(u.created_at).toLocaleDateString() : '--')}
      </td>
      <td style="text-align: right;">
        ${isAdmin && !isSelf ? `
          <button class="${u.is_active ? 'btn-deactivate' : 'btn-activate'}" onclick="toggleUserActiveState('${escapeHtml(u.id)}', ${!u.is_active})">
            ${u.is_active ? 'Deactivate' : 'Activate'}
          </button>
        ` : (isSelf ? '<span style="font-size:0.75rem; color:var(--text-dim);">You</span>' : '--')}
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function renderSystemAuditLogs(logs) {
  const container = document.getElementById('system-audit-container');
  container.innerHTML = '';

  if (!logs || logs.length === 0) {
    container.innerHTML = '<div style="color: var(--text-dim); font-size: 0.8rem;">No system audit entries found.</div>';
    return;
  }

  logs.forEach(log => {
    const item = document.createElement('div');
    item.className = 'audit-system-entry';

    let badgeClass = 'login';
    const action = log.action.toUpperCase();
    if (action.includes('LOGOUT')) badgeClass = 'logout';
    else if (action.includes('ADMIN') || action.includes('ROLE') || action.includes('API_KEY')) badgeClass = 'admin';
    else if (action.includes('FAILED') || action.includes('BLOCKED') || action.includes('REVOKED')) badgeClass = 'security';
    else if (action.includes('DEACTIVATE') || action.includes('DELETED')) badgeClass = 'warning';

    const timeFormatted = new Date(log.created_at).toLocaleString();

    item.innerHTML = `
      <span class="audit-action-badge ${badgeClass}">${escapeHtml(log.action)}</span>
      <div style="flex: 1;">
        <div style="display: flex; justify-content: space-between; align-items: baseline;">
          <strong style="font-size: 0.82rem; color: var(--text-main);">
            ${escapeHtml(log.username || 'System')}
            <span style="font-size: 0.72rem; color: var(--text-dim); font-weight: normal; margin-left: 0.4rem;">
              ${log.ip_address ? `(${escapeHtml(log.ip_address)})` : ''}
            </span>
          </strong>
          <span style="color: var(--text-dim); font-size: 0.7rem;">${escapeHtml(timeFormatted)}</span>
        </div>
        <div style="color: var(--text-muted); font-size: 0.76rem; margin-top: 0.15rem;">
          ${escapeHtml(log.details || log.target || '')}
        </div>
      </div>
    `;
    container.appendChild(item);
  });
}

async function handleUserRoleChange(userId, newRole) {
  try {
    const res = await authFetch(`/api/auth/admin/users/${userId}/role`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role: newRole })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update role");

    showToast(`Role updated to ${newRole}`, "success");
    await loadAdminDashboard();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
    await loadAdminDashboard();
  }
}

async function toggleUserActiveState(userId, activate) {
  try {
    const action = activate ? 'activate' : 'deactivate';
    const res = await authFetch(`/api/auth/admin/users/${userId}/${action}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Action failed");

    showToast(data.message || "User status updated", "success");
    await loadAdminDashboard();
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

function openCreateUserModal() {
  if (!state.currentUser || state.currentUser.role !== 'ADMIN') {
    showToast("Only Administrators can provision new users.", "error");
    return;
  }
  document.getElementById('modal-create-user').classList.remove('hidden');
}

function closeCreateUserModal() {
  document.getElementById('modal-create-user').classList.add('hidden');
  document.getElementById('form-admin-create-user').reset();
}

async function handleAdminCreateUser(event) {
  event.preventDefault();
  const fullName = document.getElementById('newuser-fullname').value.trim();
  const username = document.getElementById('newuser-username').value.trim();
  const email = document.getElementById('newuser-email').value.trim();
  const password = document.getElementById('newuser-password').value;
  const role = document.getElementById('newuser-role').value;

  try {
    const res = await authFetch('/api/auth/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName, username, email, password, role })
    });
    const data = await res.json();
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
      throw new Error(detail || "Creation failed");
    }

    showToast(`User ${username} provisioned as ${role}`, "success");
    closeCreateUserModal();
    await loadAdminDashboard();
  } catch (err) {
    showToast(`Provisioning failed: ${err.message}`, "error");
  }
}

// -----------------------------------------------------------------------------
// Accordions, Deletion & Utility Helpers
// -----------------------------------------------------------------------------
function initAccordion() {
  document.querySelectorAll('.accordion-header').forEach(header => {
    header.addEventListener('click', () => {
      const box = header.parentElement;
      const isOpen = box.classList.toggle('open');
      const arrow = header.querySelector('.accordion-arrow');
      if (arrow) arrow.textContent = isOpen ? 'Hide' : 'Show';
    });
  });
}

function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

async function handleDeleteDocument(docId) {
  if (!docId) {
    showToast("No document selected for deletion.", "error");
    return;
  }
  if (!confirm(`Are you sure you want to permanently delete document ${docId}? This will purge the stored file and all extracted records.`)) {
    return;
  }
  toggleLoading(true, "Deleting Document...", "Purging file and records from database...");
  try {
    const res = await authFetch(`/api/invoice/${docId}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Delete failed");
    state.selectedDocIds.delete(docId);
    showToast("Document deleted successfully.", "success");
    await Promise.all([loadHistory(), loadMetrics()]);
    if (state.currentDocId === docId) {
      state.currentDocId = null;
      state.currentDocData = null;
      document.getElementById('viewer-filename').textContent = "No document loaded";
      document.getElementById('viewer-body').innerHTML = `
        <div class="viewer-empty">
          <p style="font-size: 0.95rem; font-weight: 600; color: var(--text-muted); margin-bottom: 0.35rem;">No Document Selected</p>
          <p style="font-size: 0.82rem; color: var(--text-dim);">Upload a document or select one from Document History to inspect.</p>
        </div>`;
      document.getElementById('field-vendor-name').value = '';
      document.getElementById('field-invoice-number').value = '';
      document.getElementById('field-invoice-date').value = '';
      document.getElementById('field-due-date').value = '';
      document.getElementById('field-gst-number').value = '';
      document.getElementById('field-subtotal').value = '';
      document.getElementById('field-tax-amount').value = '';
      document.getElementById('field-discount').value = '';
      document.getElementById('field-total-amount').value = '';
      document.getElementById('field-currency').value = 'USD';
      document.getElementById('line-items-tbody').innerHTML = '';
      document.getElementById('raw-ocr-text').value = '';
      document.getElementById('audit-list').innerHTML = '';
      switchTab('history-tab');
    }
  } catch (err) {
    showToast(`Error deleting document: ${err.message}`, "error");
  } finally {
    toggleLoading(false);
  }
}
