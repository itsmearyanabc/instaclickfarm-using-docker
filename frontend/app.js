const API_BASE = window.location.origin;
let accounts = [];
let proxies = [];
let activeWorkers = [];
let currentImport = { accounts: [], proxies: [] };
let currentSection = 'dashboard';
let isSyncing = false;

// ==================== UTILITIES ====================

function setSyncing(syncing) {
    isSyncing = syncing;
    const el = document.getElementById('sync-indicator');
    if (!el) return;
    if (syncing) {
        el.classList.add('active', 'syncing');
    } else {
        el.classList.remove('syncing');
        // Keep active for a brief moment so it doesn't flicker too fast
        setTimeout(() => { if (!isSyncing) el.classList.remove('active'); }, 500);
    }
}

function initParticles() {
    const container = document.getElementById('particles');
    if (!container) return;
    for (let i = 0; i < 30; i++) {
        const p = document.createElement('div');
        p.className = 'particle';
        p.style.left = Math.random() * 100 + '%';
        p.style.animationDuration = (8 + Math.random() * 12) + 's';
        p.style.animationDelay = Math.random() * 10 + 's';
        p.style.width = p.style.height = (1 + Math.random() * 2) + 'px';
        container.appendChild(p);
    }
}

function updateClock() {
    const el = document.getElementById('live-clock');
    if (el) {
        const now = new Date();
        el.textContent = now.toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    }
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => { if (toast.parentNode) toast.remove(); }, 3000);
}

function addLog(message, type = 'info') {
    const log = document.getElementById('activity-log');
    if (!log) return;
    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;
    const time = new Date().toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    entry.textContent = `[${time}] ${message}`;
    log.appendChild(entry);
    log.scrollTop = log.scrollHeight;
    while (log.children.length > 100) log.removeChild(log.firstChild);
}

window.clearLog = () => {
    const log = document.getElementById('activity-log');
    if (log) log.innerHTML = '<div class="log-entry info">Log cleared.</div>';
};

// API Helper
async function fetchAPI(endpoint, method = 'GET', body = null, isFile = false) {
    try {
        const options = {
            method,
            headers: isFile ? {} : { 'Content-Type': 'application/json' },
            body: isFile ? body : (body ? JSON.stringify(body) : null)
        };
        const res = await fetch(`${API_BASE}${endpoint}`, options);
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.detail || `HTTP ${res.status}`);
        }
        return await res.json();
    } catch (err) {
        console.error(`API Error: ${endpoint}`, err);
        addLog(`API Error: ${err.message}`, 'error');
        return { status: "error", message: err.message };
    }
}

// ==================== NAVIGATION ====================

window.showSection = (id, e) => {
    currentSection = id;
    document.querySelectorAll('.content-body').forEach(el => el.style.display = 'none');
    const section = document.getElementById(`section-${id}`);
    if (section) section.style.display = 'block';
    document.querySelectorAll('.nav-links a').forEach(a => a.classList.remove('active'));
    if (e && e.target) {
        const navLink = e.target.closest('a');
        if (navLink) navLink.classList.add('active');
    }
    
    // Immediate refresh when switching
    smartRefresh(true);
};

window.switchTab = (tabName) => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    const tabBtn = document.querySelector(`.tab-btn[data-tab="${tabName}"]`);
    if (tabBtn) tabBtn.classList.add('active');
    document.getElementById('boost-tab').style.display = tabName === 'boost' ? 'block' : 'none';
    document.getElementById('single-tab').style.display = tabName === 'single' ? 'block' : 'none';
    document.getElementById('config-tab').style.display = tabName === 'config' ? 'block' : 'none';
    if (tabName === 'config') loadConfig();
    if (tabName === 'single') populateAccountDropdown();
};

// ==================== DATA LOADING ====================

async function smartRefresh(manual = false) {
    if (!manual && isSyncing) return;
    setSyncing(true);

    try {
        // 1. Refresh global stats (sidebar/dashboard cards)
        const stats = await fetchAPI('/stats');
        if (stats && stats.accounts_count !== undefined) {
            document.getElementById('accounts-count').innerText = stats.accounts_count;
            document.getElementById('proxy-count').innerText = stats.proxy_count;
            document.getElementById('side-proxy-count').innerText = stats.proxy_count;
            document.getElementById('active-count').innerText = stats.active_threads;
            document.getElementById('active-count-2').innerText = stats.active_threads;
            document.getElementById('stat-views').innerText = stats.total_views || 0;
            document.getElementById('stat-likes').innerText = stats.total_likes || 0;
            document.getElementById('stat-sessions').innerText = stats.total_sessions || 0;
            document.getElementById('side-total-views').innerText = stats.total_views || 0;
            document.getElementById('side-total-likes').innerText = stats.total_likes || 0;
        }

        // 2. Refresh active section data
        if (currentSection === 'dashboard') {
            const workData = await fetchAPI('/active-workers');
            if (workData && workData.active_workers) {
                activeWorkers = workData.active_workers;
                renderWorkers();
            }
        } 
        else if (currentSection === 'accounts') {
            await renderAccounts();
        } 
        else if (currentSection === 'proxies') {
            // Proxies refresh is a bit heavy (health check), so we only 
            // refresh the basic list. Health check stays on its own 60s timer.
            const res = await fetchAPI('/proxies');
            const proxyList = res.proxies || [];
            updateProxyTableBasic(proxyList);
            refreshRotatorStatus();
        } 
        else if (currentSection === 'tasks') {
            await refreshTasks();
        }

        // 3. Re-apply search if exists
        applyCurrentSearch();

    } catch (err) {
        console.error("Auto-refresh error", err);
    } finally {
        setSyncing(false);
    }
}

function applyCurrentSearch() {
    const searchInput = document.querySelector('.search-box input');
    if (!searchInput || !searchInput.value) return;
    
    const query = searchInput.value.toLowerCase().trim();
    let rows = [];
    
    if (currentSection === 'accounts') rows = document.querySelectorAll('#accounts-list tr');
    else if (currentSection === 'proxies') rows = document.querySelectorAll('#proxies-list tr');
    else if (currentSection === 'tasks') rows = document.querySelectorAll('#tasks-list tr');
    
    rows.forEach(row => {
        const text = row.textContent.toLowerCase();
        row.style.display = text.includes(query) ? '' : 'none';
    });
}

function updateProxyTableBasic(proxyList) {
    const list = document.getElementById('proxies-list');
    if (!list) return;
    
    // 1. Capture current selection (URLs)
    const selectedUrls = new Set(Array.from(list.querySelectorAll('.proxy-select:checked')).map(cb => cb.dataset.url));

    if (proxyList.length === 0) {
        list.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:2rem;">No proxies added yet</td></tr>';
        return;
    }

    // 2. Identify rows with health data to preserve them
    const existingHealthRows = {};
    Array.from(list.querySelectorAll('tr')).forEach(tr => {
        const url = tr.querySelector('[data-url]')?.dataset.url;
        if (url && !tr.innerHTML.includes('Unknown')) {
            existingHealthRows[url] = tr.innerHTML;
        }
    });

    // 3. Render
    list.innerHTML = proxyList.map(p => {
        if (existingHealthRows[p]) {
            return `<tr>${existingHealthRows[p]}</tr>`;
        }
        const safeHtml = p.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
        return `
        <tr>
            <td><input type="checkbox" class="proxy-select" data-url="${safeHtml}"></td>
            <td><code style="font-size:0.8rem;color:var(--text-secondary)">${safeHtml}</code></td>
            <td><span class="status-badge cooldown">Unknown</span></td>
            <td><small style="color:var(--text-muted)">--</small></td>
            <td><small style="color:var(--text-muted)">--</small></td>
            <td><button class="btn sm danger-outline" data-proxy-url="${safeHtml}" onclick="removeProxy(this.dataset.proxyUrl)">Remove</button></td>
        </tr>`;
    }).join('');

    // 4. Restore selection state directly on the new elements
    list.querySelectorAll('.proxy-select').forEach(cb => {
        if (selectedUrls.has(cb.dataset.url)) {
            cb.checked = true;
        }
    });
}

async function refreshData() {
    smartRefresh(true);
}

async function checkProxyHealth() {
    setSyncing(true);
    const res = await fetchAPI('/proxies/health');
    if (res && res.score !== undefined) {
        const pct = Math.round(res.score);
        const barFill = document.querySelector('#proxy-health-bar .fill');
        if (barFill) barFill.style.width = `${pct}%`;
        const pctEl = document.getElementById('proxy-health-pct');
        if (pctEl) pctEl.innerText = `${pct}%`;
        const statusText = document.getElementById('proxy-status-text');
        if (statusText) statusText.innerText = `${pct}% Operational`;
        if (res.details && res.details.length > 0) {
            renderProxiesFromHealth(res.details);
        }
    } else {
        const barFill = document.querySelector('#proxy-health-bar .fill');
        if (barFill) barFill.style.width = '0%';
        const pctEl = document.getElementById('proxy-health-pct');
        if (pctEl) pctEl.innerText = '0%';
        const statusText = document.getElementById('proxy-status-text');
        if (statusText) statusText.innerText = 'No proxies';
    }
    applyCurrentSearch();
    setSyncing(false);
}

// ==================== WORKERS ====================

function renderWorkers() {
    const eWorkerList = document.getElementById('worker-list');
    if (!eWorkerList) return;
    if (activeWorkers.length === 0) {
        eWorkerList.innerHTML = `<div class="empty-state glass"><svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1" opacity="0.3"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg><p>Cluster Idle</p><small>Launch a boost to activate workers</small></div>`;
        return;
    }
    eWorkerList.innerHTML = activeWorkers.map(w => `
        <div class="worker-card">
            <div class="worker-info">
                <div>
                    <h5>Task: ${w.task_id || w.key}</h5>
                    <small>PID: ${w.pid} | ${w.key}</small>
                </div>
                <button class="btn icon-btn" onclick="terminateWorker('${w.key}')" title="Stop worker">&times;</button>
            </div>
            <div class="bar"><div class="fill loading" style="width: 100%"></div></div>
        </div>`).join('');
}

window.terminateWorker = async (key) => {
    addLog(`Terminating worker: ${key}`, 'warning');
    const taskId = key.substring(0, 8);
    const res = await fetchAPI(`/tasks/${taskId}/stop`, 'POST');
    if (res.status === 'success') {
        addLog(`Task ${taskId} stopped`, 'success');
        showToast(`Task ${taskId} stopped`, 'success');
    } else {
        addLog(`Failed to stop ${key}: ${res.message || 'unknown'}`, 'error');
    }
    smartRefresh(true);
};

window.stopAllWorkers = async () => {
    if (!confirm('Stop all running workers?')) return;
    addLog('Stopping all workers...', 'warning');
    const res = await fetchAPI('/tasks/stop-all', 'POST');
    if (res.status === 'success') {
        addLog('All workers stopped', 'success');
        showToast('All workers stopped', 'success');
    }
    smartRefresh(true);
};

// ==================== ACCOUNTS ====================

async function renderAccounts() {
    // Capture selected accounts before refresh
    const selected = new Set(Array.from(document.querySelectorAll('.acc-select:checked')).map(cb => cb.dataset.user));
    
    const res = await fetchAPI('/accounts');
    accounts = res.accounts || [];
    const list = document.getElementById('accounts-list');
    if (!list) return;
    if (accounts.length === 0) {
        list.innerHTML = '<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:2rem;">No accounts added yet</td></tr>';
        return;
    }
    list.innerHTML = accounts.map(a => `
        <tr>
            <td><input type="checkbox" class="acc-select" data-user="${a.username}" ${selected.has(a.username) ? 'checked' : ''}></td>
            <td><strong>${a.username}</strong></td>
            <td><small style="color:var(--text-muted)">${a.proxy || 'Auto-assign'}</small></td>
            <td><span class="status-badge ${a.status ? a.status.toLowerCase() : 'active'}">${a.status || 'Active'}</span></td>
            <td>${a.total_views || 0}</td>
            <td>${a.total_likes || 0}</td>
            <td><button class="btn sm secondary" onclick="verifyAccount('${a.username}')">Verify</button></td>
        </tr>`).join('');
}

// ==================== PROXIES ====================

async function renderProxiesList() {
    setSyncing(true);
    const res = await fetchAPI('/proxies');
    const proxyList = res.proxies || [];
    updateProxyTableBasic(proxyList);
    checkProxyHealth();
}

function renderProxiesFromHealth(details) {
    const list = document.getElementById('proxies-list');
    if (!list) return;

    // Capture current selection
    const selectedUrls = new Set(Array.from(list.querySelectorAll('.proxy-select:checked')).map(cb => cb.dataset.url));

    if (details.length === 0) {
        list.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:2rem;">No proxies added yet</td></tr>';
        return;
    }
    list.innerHTML = details.map(p => {
        const safeHtml = p.url.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
        const reasonColor = p.status === 'Online' ? 'var(--text-muted)' : '#ef4444';
        return `
        <tr>
            <td><input type="checkbox" class="proxy-select" data-url="${safeHtml}"></td>
            <td><code style="font-size:0.8rem;color:var(--text-secondary)">${safeHtml}</code></td>
            <td><span class="status-badge ${p.status === 'Online' ? 'active' : 'dead'}">${p.status}</span></td>
            <td><small style="color:var(--text-muted)">${p.latency ? p.latency + 'ms' : '--'}</small></td>
            <td><small style="color:${reasonColor}">${p.reason || '--'}</small></td>
            <td><button class="btn sm danger-outline" data-proxy-url="${safeHtml}" onclick="removeProxy(this.dataset.proxyUrl)">Remove</button></td>
        </tr>`;
    }).join('');

    // Restore selection state
    list.querySelectorAll('.proxy-select').forEach(cb => {
        if (selectedUrls.has(cb.dataset.url)) {
            cb.checked = true;
        }
    });
}

window.verifyAccount = async (user) => {
    addLog(`Verifying: ${user}`, 'info');
    showToast(`Verifying ${user}...`, 'info');
    const res = await fetchAPI(`/accounts/verify?username=${encodeURIComponent(user)}`, 'POST');
    if (res.verified) {
        addLog(`${user} verified ✓`, 'success');
        showToast(`${user} is active!`, 'success');
    } else {
        addLog(`${user} verification failed`, 'error');
        showToast(`${user} failed`, 'error');
    }
    renderAccounts();
};

window.verifyAllAccounts = async () => {
    addLog('Verifying all accounts...', 'info');
    showToast('Verifying all...', 'info');
    for (const acc of accounts) {
        await fetchAPI(`/accounts/verify?username=${encodeURIComponent(acc.username)}`, 'POST');
    }
    addLog('All accounts verified', 'success');
    showToast('Verification complete', 'success');
    renderAccounts();
};

window.bulkDelete = async () => {
    const selected = Array.from(document.querySelectorAll('.acc-select:checked')).map(cb => cb.dataset.user);
    if (!selected.length) return showToast('No accounts selected', 'error');
    if (!confirm(`Delete ${selected.length} accounts?`)) return;
    addLog(`Deleting ${selected.length} accounts`, 'warning');
    await fetchAPI('/accounts/bulk-delete', 'POST', { usernames: selected });
    showToast(`Deleted ${selected.length} accounts`, 'success');
    smartRefresh(true);
};

window.removeProxy = async (url) => {
    if (!confirm(`Remove proxy:\n${url}?`)) return;
    addLog(`Removing proxy: ${url.slice(0, 50)}...`, 'warning');
    
    // Find and dim the row immediately for instant feedback
    const btn = document.querySelector(`button[data-proxy-url="${url.replace(/"/g, '&quot;')}"]`);
    if (btn) {
        const tr = btn.closest('tr');
        tr.style.opacity = '0.3';
        tr.style.pointerEvents = 'none';
    }

    // Using POST /proxies/delete for maximum compatibility
    const res = await fetchAPI('/proxies/delete', 'POST', { proxy: url });
    if (res && res.status === 'success') {
        showToast('Proxy removed', 'success');
    } else {
        showToast(res.message || 'Failed to remove proxy', 'error');
    }
    smartRefresh(true);
};

window.bulkDeleteProxies = async () => {
    const selected = Array.from(document.querySelectorAll('.proxy-select:checked')).map(cb => cb.dataset.url);
    if (!selected.length) return showToast('No proxies selected', 'error');
    if (!confirm(`Delete ${selected.length} proxies?`)) return;
    
    addLog(`Deleting ${selected.length} proxies`, 'warning');
    
    // Optimistic UI: hide rows immediately
    const list = document.getElementById('proxies-list');
    Array.from(list.querySelectorAll('.proxy-select:checked')).forEach(cb => {
        cb.closest('tr').style.opacity = '0.3';
        cb.closest('tr').style.pointerEvents = 'none';
    });

    const res = await fetchAPI('/proxies/bulk-delete', 'POST', { proxies: selected });
    if (res && res.status === 'success') {
        showToast(`Deleted ${selected.length} proxies`, 'success');
    }
    smartRefresh(true);
};

window.selectAllProxies = (checkbox) => {
    document.querySelectorAll('.proxy-select').forEach(cb => cb.checked = checkbox.checked);
};

// ==================== IP ROTATION ====================

async function refreshRotatorStatus() {
    const res = await fetchAPI('/proxies/rotator-status');
    if (!res || res.status === 'error') return;
    const el = (id) => document.getElementById(id);
    if (el('rot-total')) el('rot-total').textContent = res.total || 0;
    if (el('rot-available')) el('rot-available').textContent = res.available || 0;
    if (el('rot-blacklisted')) el('rot-blacklisted').textContent = res.blacklisted || 0;
}

window.updateRotationMode = async (mode) => {
    addLog(`Setting rotation mode: ${mode}`, 'info');
    await fetchAPI('/config', 'POST', { rotation_mode: mode });
    showToast(`Rotation mode: ${mode}`, 'success');
};

window.resetBlacklist = async () => {
    const res = await fetchAPI('/proxies/rotator-reset', 'POST');
    if (res && res.status === 'success') {
        showToast('Blacklist cleared — all proxies available', 'success');
        refreshRotatorStatus();
    }
};


// ==================== ACCOUNT DROPDOWN FOR SINGLE BOOST ====================

async function populateAccountDropdown() {
    const res = await fetchAPI('/accounts');
    const accs = (res.accounts || []).filter(a => a.status === 'Active');
    const select = document.getElementById('s-account');
    if (!select) return;
    select.innerHTML = '<option value="">Select account...</option>' +
        accs.map(a => `<option value="${a.username}">${a.username}</option>`).join('');
}

// ==================== PROXY MODAL ====================

window.showAddProxyModal = () => { document.getElementById('proxy-modal').style.display = 'flex'; };

document.getElementById('add-proxy-form').onsubmit = async (e) => {
    e.preventDefault();
    const rawValue = document.getElementById('p-url').value.trim();
    if (!rawValue) return;

    // Support multi-line paste — add each line as a separate proxy
    const lines = rawValue.split(/\n/).map(l => l.trim()).filter(l => l.length > 0);
    let addedCount = 0;
    let skippedCount = 0;

    // Close modal immediately for instant feedback
    document.getElementById('proxy-modal').style.display = 'none';
    document.getElementById('p-url').value = '';

    addLog(`Adding ${lines.length} proxies...`, 'info');

    for (const url of lines) {
        const res = await fetchAPI('/proxies', 'POST', { proxy: url });
        if (res && res.status === 'success') {
            addedCount++;
        } else {
            skippedCount++;
        }
    }

    // Single summary toast
    if (addedCount > 0 && skippedCount === 0) {
        showToast(`✅ ${addedCount} ${addedCount === 1 ? 'proxy' : 'proxies'} added successfully!`, 'success');
        addLog(`${addedCount} proxies added`, 'success');
    } else if (addedCount > 0) {
        showToast(`✅ ${addedCount} added, ${skippedCount} skipped (duplicates)`, 'success');
        addLog(`${addedCount} added, ${skippedCount} skipped`, 'warning');
    } else {
        showToast('No new proxies added (all duplicates?)', 'error');
        addLog('No new proxies added', 'error');
    }

    smartRefresh(true);
};

// ==================== BULK IMPORT ====================

document.getElementById('import-trigger').onclick = (e) => {
    e.preventDefault();
    resetImport();
    document.getElementById('import-modal').style.display = 'flex';
};

document.querySelectorAll('.close-modal').forEach(btn => {
    btn.onclick = () => btn.closest('.modal-overlay').style.display = 'none';
});
document.querySelectorAll('.modal-overlay').forEach(overlay => {
    overlay.onclick = (e) => { if (e.target === overlay) overlay.style.display = 'none'; };
});

const dropZone = document.getElementById('drop-zone');
const eFileInput = document.getElementById('file-input');
if (dropZone && eFileInput) {
    dropZone.onclick = () => eFileInput.click();
    eFileInput.onchange = (e) => handleImportFile(e.target.files[0]);
    dropZone.ondragover = (e) => { e.preventDefault(); dropZone.style.borderColor = 'var(--accent-primary)'; };
    dropZone.ondragleave = () => { dropZone.style.borderColor = ''; };
    dropZone.ondrop = (e) => { e.preventDefault(); dropZone.style.borderColor = ''; if (e.dataTransfer.files.length) handleImportFile(e.dataTransfer.files[0]); };
}

async function handleImportFile(file) {
    if (!file) return;
    addLog(`Importing: ${file.name}`, 'info');
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetchAPI('/bulk-import-preview', 'POST', formData, true);
    if (res.accounts) {
        currentImport = res;
        showImportPreview();
        addLog(`Parsed: ${res.accounts.length} accounts, ${res.proxies.length} proxies`, 'success');
    } else {
        addLog('Import failed: ' + (res.message || 'Unknown error'), 'error');
        showToast('Import failed', 'error');
    }
}

function showImportPreview() {
    document.getElementById('import-step-upload').style.display = 'none';
    document.getElementById('import-step-preview').style.display = 'block';
    document.getElementById('p-count-acc').innerText = currentImport.accounts.length;
    document.getElementById('p-count-prox').innerText = currentImport.proxies.length;
    document.getElementById('p-list-acc').innerHTML = currentImport.accounts.slice(0, 15).map(a => `<li>${a.username}</li>`).join('') + (currentImport.accounts.length > 15 ? '<li style="color:var(--text-muted)">...</li>' : '');
    document.getElementById('p-list-prox').innerHTML = currentImport.proxies.slice(0, 15).map(p => `<li>${p.url || p}</li>`).join('') + (currentImport.proxies.length > 15 ? '<li style="color:var(--text-muted)">...</li>' : '');
}

window.resetImport = () => {
    document.getElementById('import-step-upload').style.display = 'block';
    document.getElementById('import-step-preview').style.display = 'none';
    if (eFileInput) eFileInput.value = '';
};

window.commitImport = async () => {
    const btn = document.querySelector('#import-step-preview .primary-glow');
    if (btn) {
        btn.innerText = "Importing...";
        btn.disabled = true;
    }
    addLog('Committing import...', 'info');
    const res = await fetchAPI('/bulk-import-confirm', 'POST', currentImport);
    if (res.status === 'success') {
        addLog(`Imported: ${res.added_accounts} accounts, ${res.added_proxies} proxies`, 'success');
        showToast(`Imported ${res.added_accounts} accounts & ${res.added_proxies} proxies!`, 'success');
        document.getElementById('import-modal').style.display = 'none';
        smartRefresh(true);
        checkProxyHealth();
    } else {
        showToast('Import failed: ' + (res.message || 'Unknown error'), 'error');
    }
    if (btn) {
        btn.innerText = "Confirm & Import";
        btn.disabled = false;
    }
};

// ==================== CONFIG ====================

window.loadConfig = async () => {
    const config = await fetchAPI('/config');
    if (!config || config.status === 'error') return;
    const el = (id) => document.getElementById(id);
    if (el('c-tags')) el('c-tags').value = config.hashtags?.join(', ') || '';
    if (el('c-amount')) el('c-amount').value = config.amount || 50;
    if (el('c-min')) el('c-min').value = config.delay_min || 2;
    if (el('c-max')) el('c-max').value = config.delay_max || 5;
    if (el('c-vdmin')) el('c-vdmin').value = config.view_duration_min || 8;
    if (el('c-vdmax')) el('c-vdmax').value = config.view_duration_max || 25;
    if (el('c-scroll')) el('c-scroll').checked = config.scroll_simulation !== false;
    if (el('c-stagger')) el('c-stagger').checked = config.stagger_workers !== false;
};

document.getElementById('config-form').onsubmit = async (e) => {
    e.preventDefault();
    const config = {
        hashtags: document.getElementById('c-tags').value.split(',').map(s => s.trim()).filter(Boolean),
        amount: parseInt(document.getElementById('c-amount').value) || 50,
        delay_min: parseInt(document.getElementById('c-min').value) || 2,
        delay_max: parseInt(document.getElementById('c-max').value) || 5,
        view_duration_min: parseInt(document.getElementById('c-vdmin').value) || 8,
        view_duration_max: parseInt(document.getElementById('c-vdmax').value) || 25,
        scroll_simulation: document.getElementById('c-scroll').checked,
        stagger_workers: document.getElementById('c-stagger').checked,
    };
    await fetchAPI('/config', 'POST', config);
    addLog('Configuration saved', 'success');
    showToast('Configuration saved!', 'success');
};

// ==================== VIEW BOOST (Multi-Account) ====================

document.getElementById('boost-form').onsubmit = async (e) => {
    e.preventDefault();
    const url = document.getElementById('b-url').value.trim();
    const amount = parseInt(document.getElementById('b-amount').value) || 1;
    const autoLike = document.getElementById('b-autolike').checked;
    const msg = document.getElementById('boost-msg');

    if (!url) { showToast('Please enter a target URL', 'error'); return; }

    msg.innerText = "Deploying workers...";
    addLog(`View Boost: ${amount} workers -> ${url}`, 'info');

    const res = await fetchAPI('/boost/views', 'POST', {
        target_url: url,
        worker_count: amount,
        auto_like: autoLike
    });

    if (res.status === 'success') {
        msg.innerText = `Task ${res.task_id}: ${res.workers} workers launched!`;
        addLog(`Task ${res.task_id}: ${res.workers} workers deployed`, 'success');
        showToast(`${res.workers} workers deployed!`, 'success');
    } else {
        msg.innerText = res.message || res.detail || 'Failed';
        addLog(`Boost failed: ${res.message || 'Unknown'}`, 'error');
        showToast(res.message || 'Boost failed', 'error');
    }
    setTimeout(() => { if (msg) msg.innerText = ""; }, 5000);
    smartRefresh(true);
};

// ==================== SINGLE ACCOUNT BOOST ====================

document.getElementById('single-boost-form').onsubmit = async (e) => {
    e.preventDefault();
    const url = document.getElementById('s-url').value.trim();
    const username = document.getElementById('s-account').value;
    const proxyCount = parseInt(document.getElementById('s-proxy-count').value) || 1;
    const autoLike = document.getElementById('s-autolike').checked;
    const msg = document.getElementById('single-msg');

    if (!url) { showToast('Please enter a target URL', 'error'); return; }
    if (!username) { showToast('Please select an account', 'error'); return; }

    msg.innerText = "Launching proxy rotation...";
    addLog(`Single-Account Boost: ${username} x ${proxyCount} proxies -> ${url}`, 'info');

    const res = await fetchAPI('/boost/single-account', 'POST', {
        target_url: url,
        username: username,
        proxy_count: proxyCount,
        auto_like: autoLike
    });

    if (res.status === 'success') {
        msg.innerText = `Task ${res.task_id}: ${res.workers} proxy sessions launched!`;
        addLog(`Task ${res.task_id}: ${res.workers} sessions for ${username}`, 'success');
        showToast(`${res.workers} proxy sessions launched!`, 'success');
    } else {
        msg.innerText = res.message || res.detail || 'Failed';
        addLog(`Single-account boost failed: ${res.message || 'Unknown'}`, 'error');
        showToast(res.message || 'Failed', 'error');
    }
    setTimeout(() => { if (msg) msg.innerText = ""; }, 5000);
    smartRefresh(true);
};

// ==================== QUICK ADD ACCOUNT ====================

document.getElementById('add-account-form').onsubmit = async (e) => {
    e.preventDefault();
    const btn = e.target.querySelector('button');
    const username = document.getElementById('a-username').value.trim();
    const password = document.getElementById('a-password').value;
    if (!username || !password) { showToast('Username and password required', 'error'); return; }

    btn.innerText = "...";
    const res = await fetchAPI('/accounts', 'POST', { username, password });
    if (res.status === 'success') {
        document.getElementById('a-username').value = '';
        document.getElementById('a-password').value = '';
        addLog(`Account added: ${username}`, 'success');
        showToast(`${username} added!`, 'success');
        smartRefresh(true);
    } else {
        showToast(res.message || res.detail || 'Failed', 'error');
    }
    btn.innerText = '+';
};

// ==================== TASKS ====================

window.refreshTasks = async () => {
    const res = await fetchAPI('/tasks');
    const tasks = res.tasks || {};
    const list = document.getElementById('tasks-list');
    if (!list) return;

    const taskArr = Object.values(tasks).sort((a, b) =>
        (b.started_at || '').localeCompare(a.started_at || '')
    );

    if (taskArr.length === 0) {
        list.innerHTML = '<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:2rem;">No tasks yet</td></tr>';
        return;
    }

    list.innerHTML = taskArr.map(t => {
        const typeLabel = t.type === 'view_boost' ? 'View Boost' :
                          t.type === 'single_account_boost' ? '1-Account Boost' :
                          t.type === 'like_boost' ? 'Like Boost' : t.type;
        const progressPct = t.progress || 0;
        const statusClass = t.status === 'completed' ? 'active' :
                           t.status === 'running' ? 'cooldown' :
                           t.status === 'stopped' ? 'dead' : 'flagged';
        return `
        <tr>
            <td><code>${t.id}</code></td>
            <td>${typeLabel}</td>
            <td><small style="color:var(--text-secondary);max-width:200px;display:inline-block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${t.target_url || ''}</small></td>
            <td>${t.worker_count || 0}</td>
            <td>
                <div class="progress-cell">
                    <div class="bar" style="width:80px"><div class="fill" style="width:${progressPct}%;${t.status === 'running' ? ' background: linear-gradient(90deg, var(--accent-primary), var(--accent-secondary), var(--accent-primary)); background-size: 200% 100%; animation: shimmer 2s linear infinite;' : ''}"></div></div>
                    <small>${t.completed || 0}/${t.worker_count || 0}</small>
                </div>
            </td>
            <td><span class="status-badge ${statusClass}">${t.status}</span></td>
            <td>
                ${t.status === 'running' ? `<button class="btn sm danger-outline" onclick="stopTask('${t.id}')">Stop</button>` : ''}
                <button class="btn sm secondary" onclick="viewTaskLog('${t.id}')">Log</button>
            </td>
        </tr>`;
    }).join('');
};

window.stopTask = async (taskId) => {
    addLog(`Stopping task ${taskId}...`, 'warning');
    const res = await fetchAPI(`/tasks/${taskId}/stop`, 'POST');
    if (res.status === 'success') {
        showToast(`Task ${taskId} stopped`, 'success');
    }
    smartRefresh(true);
};

window.viewTaskLog = async (taskId) => {
    const task = await fetchAPI(`/tasks/${taskId}`);
    if (task && task.log) {
        addLog(`--- Task ${taskId} Log ---`, 'info');
        task.log.slice(-20).forEach(line => addLog(line, 'info'));
        addLog(`--- End Log ---`, 'info');
    } else {
        addLog(`No log available for task ${taskId}`, 'warning');
    }
};

// ==================== SEARCH ====================

document.querySelector('.search-box input')?.addEventListener('input', function() {
    applyCurrentSearch();
});

// ==================== INIT ====================

initParticles();
updateClock();
setInterval(updateClock, 1000);
smartRefresh(true);
addLog('InstaPy Pro Control Center v2.0 initialized', 'success');

// Set up intelligent polling
setInterval(() => smartRefresh(), 3000);
setInterval(checkProxyHealth, 60000);