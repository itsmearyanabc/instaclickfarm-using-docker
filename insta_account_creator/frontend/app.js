const API = window.location.origin;
let currentSection = 'create';
let activeJobId = null;
let pollInterval = null;

// ===== UTILITIES =====

function showToast(msg, type = 'info') {
    const c = document.getElementById('toast-container');
    const t = document.createElement('div');
    t.className = `toast ${type}`;
    t.textContent = msg;
    c.appendChild(t);
    setTimeout(() => t.remove(), 4000);
}

function logLine(msg, type = '') {
    const log = document.getElementById('live-log');
    const line = document.createElement('div');
    line.className = `log-line ${type}`;
    line.textContent = msg;
    log.appendChild(line);
    log.scrollTop = log.scrollHeight;
    while (log.children.length > 300) log.removeChild(log.firstChild);
}

async function api(endpoint, method = 'GET', body = null) {
    try {
        const opts = {
            method,
            headers: { 'Content-Type': 'application/json' },
            body: body ? JSON.stringify(body) : null
        };
        const res = await fetch(`${API}${endpoint}`, opts);
        return await res.json();
    } catch (e) {
        return { status: 'error', message: e.message };
    }
}

window.showSection = (id, e) => {
    currentSection = id;
    document.querySelectorAll('.content-body').forEach(el => el.style.display = 'none');
    document.getElementById(`section-${id}`).style.display = 'block';
    document.querySelectorAll('.nav-links a').forEach(a => a.classList.remove('active'));
    if (e && e.target) e.target.closest('a')?.classList.add('active');

    if (id === 'accounts') loadAccounts();
    if (id === 'jobs') loadJobs();
};

// ===== STATS =====

async function refreshStats() {
    const data = await api('/stats');
    if (!data || data.status === 'error') return;
    document.getElementById('s-total').textContent = data.total_accounts || 0;
    document.getElementById('s-running').textContent = data.running_jobs || 0;
    const total = (data.total_created || 0) + (data.total_failed || 0);
    const rate = total > 0 ? Math.round((data.total_created / total) * 100) + '%' : '--';
    document.getElementById('s-rate').textContent = rate;
}

// ===== PROXY LOADING =====

async function loadProxies() {
    const data = await api('/proxies');
    const proxies = data.proxies || [];
    const select = document.getElementById('f-proxy');
    select.innerHTML = '<option value="">No Proxy (direct)</option>';
    proxies.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p;
        opt.textContent = p.length > 60 ? p.slice(0, 60) + '...' : p;
        select.appendChild(opt);
    });
    if (proxies.length > 0) {
        showToast(`${proxies.length} proxies loaded from farm`, 'info');
    }
}

// ===== CREATE FORM =====

document.getElementById('create-form').onsubmit = async (e) => {
    e.preventDefault();
    const count = parseInt(document.getElementById('f-count').value) || 1;
    const useRandom = document.getElementById('f-random-proxy').checked;
    let proxy = document.getElementById('f-proxy').value;

    if (useRandom) {
        const proxies = await api('/proxies');
        const list = proxies.proxies || [];
        if (list.length > 0) {
            proxy = list[Math.floor(Math.random() * list.length)];
        }
    }

    const btn = document.getElementById('start-btn');
    btn.disabled = true;
    btn.textContent = 'Starting...';

    // Clear log
    document.getElementById('live-log').innerHTML = '';
    logLine(`Starting batch: ${count} accounts...`, 'info');
    if (proxy) logLine(`Proxy: ${proxy.slice(0, 60)}`, 'info');

    const res = await api('/jobs/create', 'POST', { count, proxy: proxy || null });

    if (res.status === 'success') {
        activeJobId = res.job_id;
        showToast(`Job ${res.job_id} started!`, 'success');
        logLine(`Job ID: ${res.job_id}`, 'info');
        startPolling(res.job_id, count);
        document.getElementById('active-job-card').style.display = 'block';
        document.getElementById('active-job-id').textContent = res.job_id;
        document.getElementById('aj-total').textContent = count;
    } else {
        showToast('Failed to start job: ' + (res.message || 'Unknown'), 'error');
        logLine('Failed to start job!', 'error');
    }

    btn.disabled = false;
    btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg> Start Creating Accounts`;
};

// ===== JOB POLLING =====

function startPolling(jobId, total) {
    if (pollInterval) clearInterval(pollInterval);

    // Update badge
    const badge = document.getElementById('job-status-badge');
    badge.textContent = 'Running';
    badge.className = 'status-badge running';

    pollInterval = setInterval(async () => {
        const job = await api(`/jobs/${jobId}`);
        if (!job || job.status === 'error') return;

        // Update progress
        const done = job.success + job.failed;
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;
        document.getElementById('job-fill').style.width = `${pct}%`;
        document.getElementById('job-progress-text').textContent = `${done}/${total}`;
        document.getElementById('aj-success').textContent = job.success;
        document.getElementById('aj-failed').textContent = job.failed;
        document.getElementById('aj-current').textContent = job.current;

        // Append new log lines
        const log = document.getElementById('live-log');
        const currentLines = log.children.length;
        const allLines = job.log || [];
        if (allLines.length > currentLines) {
            for (let i = currentLines; i < allLines.length; i++) {
                const msg = allLines[i];
                const type = msg.includes('✅') ? 'success' : msg.includes('❌') ? 'error' : '';
                logLine(msg, type);
            }
        }

        // Done?
        if (job.status === 'completed' || job.status === 'cancelled') {
            clearInterval(pollInterval);
            pollInterval = null;
            badge.textContent = job.status === 'completed' ? 'Completed' : 'Cancelled';
            badge.className = `status-badge ${job.status === 'completed' ? 'active' : 'dead'}`;
            document.getElementById('job-fill').style.width = '100%';
            if (job.status === 'completed') {
                showToast(`Done! ${job.success} accounts created, ${job.failed} failed.`, job.success > 0 ? 'success' : 'warning');
                logLine(`\nJob complete: ${job.success} created, ${job.failed} failed.`, 'success');
            }
            refreshStats();
        }
    }, 3000);
}

window.cancelJob = async () => {
    if (!activeJobId) return;
    await api(`/jobs/${activeJobId}/cancel`, 'POST');
    showToast('Cancel requested', 'warning');
    logLine('Cancel requested...', 'error');
};

// ===== ACCOUNTS =====

window.loadAccounts = async () => {
    const data = await api('/accounts');
    const accounts = data.accounts || [];
    const tbody = document.getElementById('accounts-list');

    if (accounts.length === 0) {
        tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:2rem;">No accounts created yet. Run a batch job first.</td></tr>`;
        return;
    }

    tbody.innerHTML = accounts.map((a, i) => `
        <tr>
            <td><small style="color:var(--text-muted)">${i + 1}</small></td>
            <td><strong>${a.username}</strong></td>
            <td><code>${a.password}</code></td>
            <td><small style="color:var(--text-muted)">${a.email || '--'}</small></td>
        </tr>
    `).join('');
};

window.downloadAccounts = () => {
    window.location.href = `${API}/accounts/download`;
};

window.clearAccounts = async () => {
    if (!confirm('Clear ALL created accounts? This cannot be undone.')) return;
    await api('/accounts', 'DELETE');
    showToast('Accounts list cleared', 'warning');
    loadAccounts();
    refreshStats();
};

// ===== JOBS =====

window.loadJobs = async () => {
    const data = await api('/jobs');
    const jobs = data.jobs || [];
    const tbody = document.getElementById('jobs-list');

    if (jobs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:2rem;">No jobs yet</td></tr>`;
        return;
    }

    const sorted = [...jobs].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
    tbody.innerHTML = sorted.map(j => {
        const statusClass = j.status === 'completed' ? 'active' : j.status === 'running' ? 'running' : j.status === 'cancelled' ? 'dead' : 'queued';
        return `
        <tr>
            <td><code>${j.id}</code></td>
            <td><span class="status-badge ${statusClass}">${j.status}</span></td>
            <td>${j.count}</td>
            <td style="color:var(--success)">${j.success || 0}</td>
            <td style="color:var(--danger)">${j.failed || 0}</td>
            <td><small style="color:var(--text-muted)">${j.created_at ? new Date(j.created_at).toLocaleString() : '--'}</small></td>
        </tr>`;
    }).join('');
};

// ===== INIT =====

async function init() {
    await loadProxies();
    await refreshStats();
    setInterval(refreshStats, 10000);
}

init();
