const API_BASE = window.location.origin;

// Elements
const eActiveCount = document.getElementById('active-count');
const eSideActiveCount = document.getElementById('side-active-count');
const eWorkerList = document.getElementById('worker-list');
const eAccountsCount = document.getElementById('accounts-count');
const eProxyCount = document.getElementById('proxy-count');

const eImportModal = document.getElementById('import-modal');
const eImportTrigger = document.getElementById('import-trigger');
const eCloseModal = document.querySelector('.close-modal');
const eDropZone = document.getElementById('drop-zone');
const eFileInput = document.getElementById('file-input');
const eImportResults = document.getElementById('import-results');

const eBoostForm = document.getElementById('boost-form');
const eBoostMsg = document.getElementById('boost-msg');

let accounts = [];
let proxies = [];
let activeWorkers = [];

// API
async function fetchAPI(endpoint, method = 'GET', body = null, isFile = false) {
    try {
        const options = {
            method,
            headers: isFile ? {} : { 'Content-Type': 'application/json' },
        };
        if (body) {
            options.body = isFile ? body : JSON.stringify(body);
        }
        const res = await fetch(`${API_BASE}${endpoint}`, options);
        return await res.json();
    } catch (err) {
        console.error(`API Error on ${endpoint}:`, err);
        return { status: "error", message: err.message };
    }
}

// Load Core Data
async function refreshData() {
    const [accData, proxData, workData] = await Promise.all([
        fetchAPI('/accounts'),
        fetchAPI('/proxies'),
        fetchAPI('/bot/active')
    ]);

    if (accData.accounts) {
        accounts = accData.accounts;
        eAccountsCount.innerText = accounts.length;
    }
    if (proxData.proxies) {
        proxies = proxData.proxies;
        eProxyCount.innerText = proxies.length;
    }
    if (workData.active_bots) {
        activeWorkers = workData.active_bots;
        const count = activeWorkers.length;
        eActiveCount.innerText = count;
        eSideActiveCount.innerText = count;
        renderWorkers();
    }
}

function renderWorkers() {
    if (activeWorkers.length === 0) {
        eWorkerList.innerHTML = `<div class="empty-state">No Threads Active</div>`;
        return;
    }
    eWorkerList.innerHTML = activeWorkers.map(w => `
        <div class="worker-card glass">
            <div class="worker-info">
                <div>
                    <h5 style="margin:0">${w}</h5>
                    <small style="color:var(--text-secondary)">Active Session</small>
                </div>
                <button class="btn icon-btn" onclick="terminateWorker('${w}')">×</button>
            </div>
            <div class="bar" style="margin-top:1rem"><div class="fill" style="width: 100%"></div></div>
        </div>
    `).join('');
}

// Bulk Import
eImportTrigger.onclick = () => eImportModal.style.display = 'flex';
eCloseModal.onclick = () => eImportModal.style.display = 'none';
window.onclick = (event) => { if (event.target == eImportModal) eImportModal.style.display = "none"; }

eDropZone.onclick = () => eFileInput.click();
eFileInput.onchange = (e) => handleFiles(e.target.files);

async function handleFiles(files) {
    if (!files.length) return;
    eImportResults.innerHTML = "Processing files...";
    
    for (let file of files) {
        const formData = new FormData();
        formData.append('file', file);
        
        const res = await fetchAPI('/bulk-import', 'POST', formData, true);
        if (res.status === 'success') {
            eImportResults.innerHTML += `<div style="color:#10b981">✓ ${file.name}: ${res.message}</div>`;
        } else {
            eImportResults.innerHTML += `<div style="color:#ef4444">✗ ${file.name}: Error</div>`;
        }
    }
    refreshData();
}

// Targeted Boost
eBoostForm.onsubmit = async (e) => {
    e.preventDefault();
    const url = document.getElementById('b-url').value;
    const amount = parseInt(document.getElementById('b-amount').value);
    
    if (accounts.length === 0) {
        alert("Account pool is empty. Please add accounts first.");
        return;
    }

    const launchCount = Math.min(amount, accounts.length);
    eBoostMsg.innerText = `Deploying ${launchCount} workers...`;
    
    // Staggered launch to avoid detection
    for (let i = 0; i < launchCount; i++) {
        const acc = accounts[i];
        if (activeWorkers.includes(acc.username)) continue;
        
        fetchAPI('/bot/start', 'POST', {
            username: acc.username,
            target_url: url,
            amount: 1
        });
        
        await new Promise(r => setTimeout(r, 2000)); // 2s stagger
    }
    
    eBoostMsg.innerText = "Deployment sequence initiated.";
    setTimeout(() => { eBoostMsg.innerText = ""; }, 3000);
    refreshData();
};

window.terminateWorker = async (user) => {
    await fetchAPI(`/bot/stop?username=${user}`, 'POST');
    refreshData();
};

// Tabs
document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.onclick = () => {
        document.querySelector('.tab-btn.active').classList.remove('active');
        btn.classList.add('active');
        // Handle tab visibility if needed in future
    }
});

// Init
refreshData();
setInterval(refreshData, 5000);
