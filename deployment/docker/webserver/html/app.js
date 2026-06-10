// Global App State
const appState = {
    theme: localStorage.getItem('theme') || 'light',
    workflowRunning: false,
    currentScope: null,
    currentReport: null,
    tokenCost: parseFloat(localStorage.getItem('tokenCost')) || 0.0000002,
    token: localStorage.getItem('astatine_token') || null,
    pollingInterval: null
};

// Detect API Base
const API_BASE = 'http://192.168.1.30:8000/api/v1';

/**
 * Switch between application tabs.
 * Globally defined to handle inline onclick.
 */
window.switchTab = function(tabId) {
    // Toggle Nav Link Active State
    document.querySelectorAll('.nav-link').forEach(link => {
        link.classList.toggle('active', link.getAttribute('data-tab') === tabId);
    });

    // Toggle Tab Pane Active State
    document.querySelectorAll('.tab-pane').forEach(pane => {
        pane.classList.toggle('active', pane.id === `tab-${tabId}`);
    });

    // Action Logic
    if (tabId === 'scope') fetchScope();
    if (tabId === 'report') fetchReport();
    if (tabId === 'plan') fetchPlan();
};


document.addEventListener('DOMContentLoaded', () => {
    applyTheme(appState.theme);
    setupEventListeners();
    
    if (appState.token) {
        showApp();
    } else {
        showLogin();
    }
});

function showApp() {
    document.getElementById('login-overlay').style.display = 'none';
    document.getElementById('main-nav').style.display = 'block';
    document.getElementById('main-content').style.display = 'block';
    
    // Fetch initial data only when authenticated
    fetchInitialData();
    startPolling();
}

function showLogin() {
    document.getElementById('login-overlay').style.display = 'flex';
    document.getElementById('main-nav').style.display = 'none';
    document.getElementById('main-content').style.display = 'none';
}

function setupEventListeners() {
    console.log('[DEBUG] Setting up event listeners');
    // Tab Navigation
    document.querySelectorAll('.nav-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const tabId = link.getAttribute('data-tab');
            console.log('[DEBUG] Nav click:', tabId);
            if (tabId) switchTab(tabId);
        });
    });

    // Theme Toggle
    const themeBtn = document.getElementById('theme-toggle');
    if (themeBtn) {
        themeBtn.addEventListener('click', () => {
            appState.theme = appState.theme === 'light' ? 'dark' : 'light';
            applyTheme(appState.theme);
        });
    }

    // Start Workflow
    const startBtn = document.getElementById('start-btn');
    if (startBtn) {
        startBtn.addEventListener('click', startWorkflow);
    }

    // Chat
    const sendChatBtn = document.getElementById('send-chat-btn');
    if (sendChatBtn) {
        sendChatBtn.addEventListener('click', sendChat);
    }
    const chatInput = document.getElementById('chat-input');
    if (chatInput) {
        chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendChat();
        });
    }

    // Scope Modal
    const editScopeBtn = document.getElementById('edit-scope-btn');
    if (editScopeBtn) {
        editScopeBtn.addEventListener('click', () => {
            const modal = document.getElementById('scope-modal');
            if (modal) modal.style.display = 'flex';
        });
    }

    const closeBtn = document.querySelector('.close-modal');
    if (closeBtn) {
        closeBtn.addEventListener('click', () => {
            const modal = document.getElementById('scope-modal');
            if (modal) modal.style.display = 'none';
        });
    }

    const submitScopeBtn = document.getElementById('submit-scope-btn');
    if (submitScopeBtn) {
        submitScopeBtn.addEventListener('click', submitScope);
    }

    const fillMockBtn = document.getElementById('fill-mock-btn');
    if (fillMockBtn) {
        fillMockBtn.addEventListener('click', fillMockData);
    }

    // Settings
    const saveSettingsBtn = document.getElementById('save-settings-btn');
    if (saveSettingsBtn) {
        saveSettingsBtn.addEventListener('click', updateLLMSettings);
    }

    // Refresh Plan
    const refreshPlanBtn = document.getElementById('refresh-plan-btn');
    if (refreshPlanBtn) {
        refreshPlanBtn.addEventListener('click', fetchPlan);
    }

    // Report Download
    const downloadBtn = document.getElementById('download-report-btn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', downloadReport);
    }

    const downloadPdfBtn = document.getElementById('download-pdf-btn');
    if (downloadPdfBtn) {
        downloadPdfBtn.addEventListener('click', downloadPDFReport);
    }

    // Login
    const loginForm = document.getElementById('login-form');
    if (loginForm) {
        loginForm.addEventListener('submit', handleLogin);
    }

    // Logout
    const logoutBtn = document.getElementById('logout-btn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', logout);
    }
}

// --- Authentication ---

async function digestMessage(message) {
    if (window.crypto && window.crypto.subtle && window.crypto.subtle.digest) {
        const msgUint8 = new TextEncoder().encode(message);                           // encode as (utf-8) Uint8Array
        const hashBuffer = await crypto.subtle.digest('SHA-256', msgUint8);           // hash the message
        const hashArray = Array.from(new Uint8Array(hashBuffer));                     // convert buffer to byte array
        const hashHex = hashArray.map((b) => b.toString(16).padStart(2, '0')).join(''); // convert bytes to hex string
        return hashHex;
    } else {
        console.warn("crypto.subtle.digest is not available. Please serve via HTTPS. Sending unhashed password.");
        return message;
    }
}


async function handleLogin(event) {
    event.preventDefault();
    const username = document.getElementById('login-username').value;
    const rawPassword = document.getElementById('login-password').value;
    const errorEl = document.getElementById('login-error');
    errorEl.style.display = 'none';

    try {
        // Hash the password on the client side before sending
        const hashedPassword = await digestMessage(rawPassword);

        // NOTE: The standard OAuth2 password flow uses form data, not JSON.
        const response = await fetch(`${API_BASE}/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: new URLSearchParams({
                username: username,
                password: hashedPassword // Send the hash instead of the raw password
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Login failed');
        }

        if (data.access_token) {
            appState.token = data.access_token;
            localStorage.setItem('astatine_token', data.access_token);
            showApp();
        } else {
            throw new Error('Invalid token received');
        }

    } catch (error) {
        errorEl.textContent = error.message;
        errorEl.style.display = 'block';
    }
}

function logout() {
    appState.token = null;
    localStorage.removeItem('astatine_token');
    if (appState.pollingInterval) {
        clearInterval(appState.pollingInterval);
        appState.pollingInterval = null;
    }
    showLogin();
}

// --- API Functions ---

async function apiCall(endpoint, method = 'GET', body = null, silent = false) {
    try {
        const options = {
            method,
            headers: { 'Content-Type': 'application/json' }
        };

        if (appState.token) {
            options.headers['Authorization'] = `Bearer ${appState.token}`;
        }

        if (body) options.body = JSON.stringify(body);
        const response = await fetch(`${API_BASE}${endpoint}`, options);

        if (response.status === 401) {
            logout();
            throw new Error('Session expired. Please log in again.');
        }

        let data;
        const contentType = response.headers.get("content-type");
        if (contentType && contentType.includes("application/json")) {
            data = await response.json();
        } else {
            const text = await response.text();
            data = { detail: text || `API Error: ${response.status}` };
        }
        if (!response.ok) throw new Error(data.detail || `API Error: ${response.status}`);
        return data;
    } catch (error) {
        if (!silent) showError(error.message);
        throw error;
    }
}

async function fetchInitialData() {
    try {
        await fetchStatus(true);
        await Promise.allSettled([fetchScope(), fetchChatHistory(), fetchLLMSettings()]);
    } catch (e) { console.warn('Initial data incomplete:', e); }
}

async function fetchStatus(silent = false) {
    try {
        const data = await apiCall('/status', 'GET', null, silent);
        const node = data.current_node || 'IDLE';
        updateNodeDisplay(node);
        document.getElementById('api-status-dot').classList.add('online');
        document.getElementById('api-status-text').textContent = 'API Connected';
    } catch (e) {
        document.getElementById('api-status-dot').classList.remove('online');
        document.getElementById('api-status-text').textContent = 'API Offline';
        updateNodeDisplay('OFFLINE');
    }
}

async function startWorkflow() {
    const btn = document.getElementById('start-btn');
    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Starting...';
    try {
        await apiCall('/start', 'POST');
        appState.workflowRunning = true;
        showError('Workflow initiated', false);
    } catch (e) {
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-play"></i> Start Workflow';
    }
}

async function fetchScope() {
    try {
        const data = await apiCall('/scope/', 'GET', null, true);
        if (data.raw_scope) document.getElementById('scope-raw-input').value = data.raw_scope;
        if (data.parsed_scope) {
            appState.currentScope = data.parsed_scope;
            renderScopeSummary(data.parsed_scope);
            renderScopeItems();
        }
    } catch (e) {}
}

async function submitScope() {
    const text = document.getElementById('scope-raw-input').value;
    if (!text) return showError('Scope cannot be empty');
    try {
        await apiCall('/scope/add', 'POST', { text });
        document.getElementById('scope-modal').style.display = 'none';
        fetchScope();
        showError('Scope uploaded and parsed!', false);
    } catch (e) {}
}

// --- HTML Escaping Helper ---
function escapeHtml(unsafe) {
    if (unsafe === null || unsafe === undefined) return '';
    return unsafe.toString()
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#039;");
}

/**
 * EXHAUSTIVE SCHEMA RENDERING
 */
function renderScopeItems() {
    const renderList = (items, containerId, listKey) => {
        const container = document.getElementById(containerId);
        if (!container) return;
        container.innerHTML = '';
        if (!items || items.length === 0) {
            container.innerHTML = '<div class="empty-state"><p class="muted">No items defined.</p></div>';
            return;
        }

        items.forEach((item, index) => {
            const card = document.createElement('div');
            card.className = 'scope-item-card';

            // 1. Identity Row
            const identityRow = document.createElement('div');
            identityRow.className = 'item-main-row';
            
            let valFields = '';
            if (item.type === 'ip_range') {
                valFields = `
                    <div class="field-group"><label class="label">Start IP</label><input type="text" value="${escapeHtml(item.start)}" onchange="updateItemField('${listKey}', ${index}, 'start', this.value)"></div>
                    <div class="field-group"><label class="label">End IP</label><input type="text" value="${escapeHtml(item.end)}" onchange="updateItemField('${listKey}', ${index}, 'end', this.value)"></div>
                `;
            } else {
                valFields = `
                    <div class="field-group" style="grid-column: span 2">
                        <label class="label">Target Value</label>
                        <input type="text" value="${escapeHtml(item.value)}" onchange="updateItemField('${listKey}', ${index}, 'value', this.value)">
                    </div>
                `;
            }

            identityRow.innerHTML = `
                <div class="field-group">
                    <label class="label">Type</label>
                    <select onchange="updateItemField('${listKey}', ${index}, 'type', this.value)">
                        <option value="domain" ${item.type === 'domain' ? 'selected' : ''}>Domain</option>
                        <option value="ip" ${item.type === 'ip' ? 'selected' : ''}>IP Address</option>
                        <option value="ip_range" ${item.type === 'ip_range' ? 'selected' : ''}>IP Range</option>
                        <option value="cidr" ${item.type === 'cidr' ? 'selected' : ''}>CIDR</option>
                        <option value="endpoint" ${item.type === 'endpoint' ? 'selected' : ''}>Endpoint</option>
                        <option value="hostname" ${item.type === 'hostname' ? 'selected' : ''}>Hostname</option>
                        <option value="cloud-tenant" ${item.type === 'cloud-tenant' ? 'selected' : ''}>Cloud Tenant</option>
                        <option value="cloud-storage" ${item.type === 'cloud-storage' ? 'selected' : ''}>Cloud Storage</option>
                    </select>
                </div>
                ${valFields}
                <button onclick="removeScopeItem('${listKey}', ${index})" class="icon-btn text-error" style="margin-top: auto; padding-bottom: 12px;"><i class="fas fa-trash"></i></button>
            `;

            // 2. Details Grid
            const details = document.createElement('div');
            details.className = 'item-details';

            // A. Network Section
            const netSec = document.createElement('div');
            netSec.className = 'section-group';
            netSec.innerHTML = `
                <div class="section-title"><i class="fas fa-network-wired"></i> Network</div>
                <div class="scope-item-grid">
                    <div class="field-group">
                        <label class="label">Port</label>
                        <input type="number" min="1" max="65535" value="${escapeHtml(item.network?.port)}" onchange="updateNested('${listKey}', ${index}, 'network', 'port', this.value, true)">
                    </div>
                    <div class="field-group"><label class="label">Service</label><input type="text" value="${escapeHtml(item.network?.service)}" onchange="updateNested('${listKey}', ${index}, 'network', 'service', this.value)"></div>
                    <div class="field-group"><label class="label">Proto</label><select onchange="updateNested('${listKey}', ${index}, 'network', 'transport', this.value)"><option value="tcp" ${item.network?.transport === 'tcp' ? 'selected' : ''}>TCP</option><option value="udp" ${item.network?.transport === 'udp' ? 'selected' : ''}>UDP</option></select></div>
                </div>
            `;

            // B. HTTP Section (Only if relevant)
            let httpSec = null;
            if (item.type === 'endpoint' || item.type === 'domain') {
                httpSec = document.createElement('div');
                httpSec.className = 'section-group';
                httpSec.innerHTML = `
                    <div class="section-title"><i class="fas fa-globe"></i> HTTP Context</div>
                    <div class="scope-item-grid" style="grid-template-columns: 1fr 100px 140px">
                        <div class="field-group"><label class="label">Resource Path</label><input type="text" value="${escapeHtml(item.http_context?.resource)}" onchange="updateNested('${listKey}', ${index}, 'http_context', 'resource', this.value)"></div>
                        <div class="field-group"><label class="label">Method</label><select onchange="updateNested('${listKey}', ${index}, 'http_context', 'method', this.value)"><option value="ANY" ${item.http_context?.method === 'ANY' ? 'selected' : ''}>ANY</option><option value="GET" ${item.http_context?.method === 'GET' ? 'selected' : ''}>GET</option><option value="POST" ${item.http_context?.method === 'POST' ? 'selected' : ''}>POST</option></select></div>
                        <div class="field-group"><label class="label">Content Type</label><select onchange="updateNested('${listKey}', ${index}, 'http_context', 'content_type', this.value)"><option value="unknown" ${item.http_context?.content_type === 'unknown' ? 'selected' : ''}>Unknown</option><option value="json" ${item.http_context?.content_type === 'json' ? 'selected' : ''}>JSON</option><option value="form" ${item.http_context?.content_type === 'form' ? 'selected' : ''}>Form</option></select></div>
                        <div class="checkbox-group"><input type="checkbox" ${item.http_context?.requires_auth ? 'checked' : ''} onchange="updateNested('${listKey}', ${index}, 'http_context', 'requires_auth', this.checked)"><label>Requires Auth</label></div>
                    </div>
                `;
            }

            // C. Specific Type Extras (Cloud Provider / Domain Wildcard)
            let extraSec = null;
            if (item.type.includes('cloud') || item.type === 'domain') {
                extraSec = document.createElement('div');
                extraSec.className = 'section-group';
                extraSec.innerHTML = `<div class="section-title"><i class="fas fa-cog"></i> Specific Params</div><div class="scope-item-grid">`;
                if (item.type.includes('cloud')) {
                    extraSec.innerHTML += `<div class="field-group"><label class="label">Provider</label><select onchange="updateItemField('${listKey}', ${index}, 'provider', this.value)"><option value="aws" ${item.provider === 'aws' ? 'selected' : ''}>AWS</option><option value="azure" ${item.provider === 'azure' ? 'selected' : ''}>Azure</option><option value="gcp" ${item.provider === 'gcp' ? 'selected' : ''}>GCP</option></select></div>`;
                }
                if (item.type === 'domain') {
                    extraSec.innerHTML += `<div class="field-group"><div class="checkbox-group"><input type="checkbox" ${item.is_wildcard ? 'checked' : ''} onchange="updateItemField('${listKey}', ${index}, 'is_wildcard', this.checked)"><label>Is Wildcard (*)</label></div></div>`;
                }
                extraSec.innerHTML += `</div>`;
            }

            // D. Execution Config (ONLY for Whitelist)
            let execSec = null;
            if (listKey === 'white_list') {
                execSec = document.createElement('div');
                execSec.className = 'section-group';
                execSec.innerHTML = `
                    <div class="section-title"><i class="fas fa-play-circle"></i> Execution Rules</div>
                    <div class="scope-item-grid">
                        <div class="field-group"><label class="label">Intensity</label><select onchange="updateNested('${listKey}', ${index}, 'execution_config', 'intensity', this.value)"><option value="balanced" ${item.execution_config?.intensity === 'balanced' ? 'selected' : ''}>Balanced</option><option value="aggressive" ${item.execution_config?.intensity === 'aggressive' ? 'selected' : ''}>Aggressive</option><option value="sneaky" ${item.execution_config?.intensity === 'sneaky' ? 'selected' : ''}>Sneaky</option></select></div>
                        <div class="field-group"><label class="label">Strategy</label><select onchange="updateNested('${listKey}', ${index}, 'execution_config', 'strategy', this.value)"><option value="exhaustive" ${item.execution_config?.strategy === 'exhaustive' ? 'selected' : ''}>Exhaustive</option><option value="surgical" ${item.execution_config?.strategy === 'surgical' ? 'selected' : ''}>Surgical</option><option value="evasive" ${item.execution_config?.strategy === 'evasive' ? 'selected' : ''}>Evasive</option></select></div>
                        <div class="field-group"><label class="label">Auth Profile</label><input type="text" placeholder="e.g. cred_01" value="${escapeHtml(item.auth_profile_id)}" onchange="updateItemField('${listKey}', ${index}, 'auth_profile_id', this.value)"></div>
                    </div>
                `;
            }

            card.appendChild(identityRow);
            
            // Container for sections side-by-side
            const sectionsRow = document.createElement('div');
            sectionsRow.style.display = 'flex';
            sectionsRow.style.flexWrap = 'wrap'; // Allow wrapping if too tight
            sectionsRow.style.gap = '20px';
            sectionsRow.style.padding = '0 20px 20px 20px';

            if (netSec) sectionsRow.appendChild(netSec);
            if (httpSec) sectionsRow.appendChild(httpSec);
            if (extraSec) sectionsRow.appendChild(extraSec);
            if (execSec) sectionsRow.appendChild(execSec);

            card.appendChild(sectionsRow);
            container.appendChild(card);
        });
    };

    renderList(appState.currentScope.white_list, 'whitelist-items', 'white_list');
    renderList(appState.currentScope.black_list, 'blacklist-items', 'black_list');
}

window.addScopeItem = (listKey) => {
    const newItem = { type: 'domain', value: '', network: { port: null, service: '', transport: 'tcp' } };
    if (listKey === 'white_list') newItem.execution_config = { intensity: 'balanced', strategy: 'exhaustive' };
    if (!appState.currentScope[listKey]) appState.currentScope[listKey] = [];
    appState.currentScope[listKey].unshift(newItem);
    renderScopeItems();
};

window.removeScopeItem = (listKey, index) => {
    appState.currentScope[listKey].splice(index, 1);
    renderScopeItems();
};

window.updateItemField = (listKey, index, field, value) => {
    appState.currentScope[listKey][index][field] = value;
    if (field === 'type') renderScopeItems();
};

window.updateNested = (listKey, index, objKey, field, value, isInt = false) => {
    const item = appState.currentScope[listKey][index];
    if (!item[objKey]) item[objKey] = {};
    
    let processedValue = value;
    if (isInt) {
        processedValue = parseInt(value);
        if (isNaN(processedValue)) processedValue = null;
        // Port Range Validation
        if (field === 'port' && processedValue !== null) {
            processedValue = Math.max(1, Math.min(65535, processedValue));
        }
    }
    
    item[objKey][field] = processedValue;
};

window.saveScopeEdits = async () => {
    try {
        await apiCall('/scope/edit', 'POST', appState.currentScope);
        showError('Scope Saved & Synchronized', false);
        fetchScope();
    } catch (e) {}
};

// --- Universal JSON to HTML Parser (From standard UI) ---
function createHtmlFromJson(data) {
    if (data === null || data === undefined) return '<span style="color: var(--text-muted); font-style: italic;">null</span>';
    
    if (Array.isArray(data)) {
        if (data.length === 0) return '<span style="color: var(--text-muted); font-style: italic;">Empty Array []</span>';
        
        let html = `<ul style="margin: 5px 0 5px 20px; padding-left: 0; list-style-type: none; color: var(--text-primary);">`;
        data.forEach(item => {
            html += `<li style="margin-bottom: 4px;">${createHtmlFromJson(item)}</li>`;
        });
        html += `</ul>`;
        return html;
    }
    
    if (typeof data === 'object') {
        const keys = Object.keys(data);
        if (keys.length === 0) return '<span style="color: var(--text-muted); font-style: italic;">Empty Object {}</span>';
        
        let html = `<div style="margin: 5px 0; padding: 10px; background: rgba(0,0,0,0.02); border: 1px solid var(--border-color); border-radius: 6px; overflow-x: auto;">
                        <table style="width: 100%; border-collapse: collapse; text-align: left; font-size: 0.9em;">
                            <tbody>`;
        
        keys.forEach((key, index) => {
            const isLast = index === keys.length - 1;
            const borderBottom = isLast ? '' : 'border-bottom: 1px solid var(--border-color);';
            const valueHtml = createHtmlFromJson(data[key]);
            
            html += `<tr style="${borderBottom}">
                        <td style="padding: 8px 12px; font-weight: 600; color: var(--primary-color); vertical-align: top; width: 25%; white-space: nowrap;">${escapeHtml(key)}</td>
                        <td style="padding: 8px 12px; vertical-align: top; color: var(--text-primary); word-break: break-word;">${valueHtml}</td>
                     </tr>`;
        });
        
        html += `       </tbody>
                    </table>
                </div>`;
        return html;
    }
    
    // Primitive values
    if (typeof data === 'string') {
        // Try to parse nested JSON strings gracefully
        if ((data.startsWith('{') && data.endsWith('}')) || (data.startsWith('[') && data.endsWith(']'))) {
             try {
                 const parsed = JSON.parse(data);
                 return createHtmlFromJson(parsed);
             } catch(e) {
                 // Not valid JSON, just return the string
             }
        }
        
        // Handle common error indicators
        if (data.toLowerCase().includes('error') || data.toLowerCase().includes('failed')) {
             return `<span style="color: var(--error-color); font-weight: bold;">${escapeHtml(data)}</span>`;
        }
        
        // Handle success indicators
        if (data.toLowerCase() === 'success' || data.toLowerCase() === 'ok') {
            return `<span style="color: var(--success-color); font-weight: bold;">${escapeHtml(data)}</span>`;
        }

        return `<span style="color: var(--text-primary); font-family: monospace;">${escapeHtml(data)}</span>`;
    }
    
    if (typeof data === 'number') return `<span style="color: #d19a66; font-family: monospace;">${data}</span>`;
    if (typeof data === 'boolean') return `<span style="color: #56b6c2; font-weight: bold; font-family: monospace;">${data}</span>`;
    
    return `<span style="color: var(--text-primary);">${escapeHtml(data)}</span>`;
}

function formatSpecificResult(resultContent, toolName) {
    if (!resultContent) return `<p style="color: var(--text-muted); font-style: italic;">No result data returned.</p>`;
    
    // Check if the payload is a structured object wrapped in {"data": ...}
    let payload = resultContent;
    if (resultContent.data !== undefined) {
        payload = resultContent.data;
    }
    
    return createHtmlFromJson(payload);
}

// --- Other Data ---
async function fetchPlan() { try { const data = await apiCall('/plan', 'GET', null, true); renderPlan(data); } catch (e) {} }
async function fetchChatHistory() { try { const data = await apiCall('/chat', 'GET', null, true); renderChat(data.messages); } catch (e) {} }
async function sendChat() {
    const input = document.getElementById('chat-input');
    const msg = input.value.trim(); if (!msg) return; input.value = '';
    try { const data = await apiCall('/chat', 'POST', { message: msg }); renderChat(data.messages); } catch (e) { input.value = msg; }
}
async function fetchMetrics() { try { const data = await apiCall('/metrics', 'GET', null, true); renderMetrics(data); } catch (e) {} }

async function fetchLLMSettings() {
    try {
        const data = await apiCall('/settings/llm', 'GET', null, true);
        
        document.getElementById('setting-provider').value = data.provider || 'gemini';
        if (data.model) document.getElementById('setting-model').value = data.model;
        if (data.api_key) document.getElementById('setting-api-key').value = data.api_key;
        if (data.temperature !== null) document.getElementById('setting-temperature').value = data.temperature;
        if (data.max_tokens !== null) document.getElementById('setting-max-tokens').value = data.max_tokens;
        if (data.top_p !== null) document.getElementById('setting-top-p').value = data.top_p;
        if (data.top_k !== null) document.getElementById('setting-top-k').value = data.top_k;
        if (data.base_url) document.getElementById('setting-base-url').value = data.base_url;
        if (data.project) document.getElementById('setting-project').value = data.project;
        if (data.location) document.getElementById('setting-location').value = data.location;
        
        document.getElementById('setting-token-cost').value = appState.tokenCost;
    } catch (e) {}
}

async function updateLLMSettings() {
    const payload = {
        provider: document.getElementById('setting-provider').value
    };
    
    const stringFields = {
        api_key: 'setting-api-key',
        model: 'setting-model',
        base_url: 'setting-base-url',
        project: 'setting-project',
        location: 'setting-location'
    };
    
    for (const [key, id] of Object.entries(stringFields)) {
        const val = document.getElementById(id)?.value.trim();
        if (val) payload[key] = val;
    }
    
    const numFields = {
        temperature: { id: 'setting-temperature', isFloat: true },
        max_tokens: { id: 'setting-max-tokens', isFloat: false },
        top_p: { id: 'setting-top-p', isFloat: true },
        top_k: { id: 'setting-top-k', isFloat: false }
    };
    
    for (const [key, info] of Object.entries(numFields)) {
        const val = document.getElementById(info.id)?.value.trim();
        if (val !== undefined && val !== null && val !== "") {
            const parsed = info.isFloat ? parseFloat(val) : parseInt(val, 10);
            if (!isNaN(parsed)) payload[key] = parsed;
        }
    }

    const tokenCostVal = document.getElementById('setting-token-cost')?.value.trim();
    if (tokenCostVal) {
        const cost = parseFloat(tokenCostVal);
        if (!isNaN(cost)) {
            appState.tokenCost = cost;
            localStorage.setItem('tokenCost', appState.tokenCost);
        }
    }

    try { 
        await apiCall('/settings/llm', 'POST', payload); 
        showError('Engine & Settings Updated', false); 
        fetchMetrics(); // Re-render metrics to reflect potential new cost
    } catch (e) {}
}

async function fetchReport() {
    try {
        const data = await apiCall('/report', 'GET', null, true);
        if (data.report) {
            // Configure marked for better formatting
            marked.setOptions({
                gfm: true,
                breaks: true,
                headerIds: true,
                mangle: false
            });
            
            const reportView = document.getElementById('report-view');
            reportView.innerHTML = marked.parse(data.report);
            
            const dlBtn = document.getElementById('download-report-btn');
            if (dlBtn) dlBtn.disabled = false;
            
            const pdfBtn = document.getElementById('download-pdf-btn');
            if (pdfBtn) pdfBtn.disabled = false;
            
            appState.currentReport = data.report;
            
            // Auto-scroll to top of report when loaded
            reportView.scrollTop = 0;
        }
    } catch (e) {}
}

function fillMockData() {
    document.getElementById('scope-raw-input').value = "davinsi.com\n192.168.100.0/24\nhttps://api.example.com/v1";
}

function updateNodeDisplay(node) {
    const el = document.getElementById('current-node-display'); if (!el) return;
    el.textContent = node.toUpperCase();
    const nodes = ['idle', 'scope_parser', 'scope_validator', 'waiting_for_human', 'input_node', 'planner_node', 'execution_node', 'reporter_node'];
    const index = nodes.indexOf(node.toLowerCase());
    const percent = index >= 0 ? Math.round((index / (nodes.length - 1)) * 100) : 0;
    
    const progressEl = document.getElementById('main-progress');
    if (progressEl) progressEl.style.width = `${percent}%`;
    
    const percentEl = document.getElementById('progress-percent');
    if (percentEl) percentEl.textContent = `${percent}% Complete`;
}

function renderScopeSummary(scope) {
    const container = document.getElementById('scope-summary');
    container.innerHTML = '';
    const wlCount = scope.white_list?.length || 0;
    const blCount = scope.black_list?.length || 0;
    if (wlCount === 0 && blCount === 0) {
        container.innerHTML = '<p class="muted">No scope defined.</p>';
        return;
    }
    container.innerHTML = `
        <div class="summary-item">
            <i class="fas fa-check-circle text-success"></i>
            <span>${wlCount} Whitelisted Asset(s)</span>
        </div>
        <div class="summary-item">
            <i class="fas fa-ban text-error"></i>
            <span>${blCount} Blacklisted Asset(s)</span>
        </div>
    `;
}

function renderPlan(plan) {
    const container = document.getElementById('plan-container');
    if (!plan || !plan.step || plan.step.length === 0) {
        container.innerHTML = '<div class="empty-state"><i class="fas fa-clipboard-list"></i><p>No plan generated yet.</p></div>';
        return;
    }
    container.innerHTML = '';
    plan.step.flat().forEach(step => {
        const el = document.createElement('div');
        el.className = 'plan-step';
        el.innerHTML = `
            <div class="step-header">
                <span class="step-title">${escapeHtml(step.name)}</span>
                <span class="step-phase">${escapeHtml(step.kill_chain_phase)}</span>
            </div>
            <p class="step-desc">${escapeHtml(step.description)}</p>
            <div class="step-details">
                <span>Target: <code class="muted">${escapeHtml(step.target.value)}</code></span>
                <span>Tool: <span class="step-tool">${escapeHtml(step.tool_name || 'N/A')}</span></span>
            </div>
        `;
        container.appendChild(el);
    });
}

function renderChat(messages) {
    const container = document.getElementById('chat-messages');
    if (!messages) return;
    container.innerHTML = '';
    messages.forEach(msg => {
        const el = document.createElement('div');
        el.className = `chat-message ${msg.role}`;
        el.innerHTML = `
            <div class="chat-avatar"><i class="fas fa-${msg.role === 'human' ? 'user' : 'robot'}"></i></div>
            <div class="chat-bubble">${marked.parse(msg.content)}</div>
        `;
        container.appendChild(el);
    });
    container.scrollTop = container.scrollHeight;
}

function renderMetrics(metrics) {
    if (!metrics) return;
    const totalTokens = metrics.reduce((acc, m) => acc + (m.total_tokens || 0), 0);
    const totalCost = totalTokens * appState.tokenCost;
    const totalSteps = metrics.length;

    document.getElementById('metric-tokens').textContent = totalTokens.toLocaleString();
    document.getElementById('metric-cost').textContent = `$${totalCost.toFixed(4)}`;
    document.getElementById('metric-steps').textContent = totalSteps;
}

function downloadReport() {
    if (!appState.currentReport) return;
    const blob = new Blob([appState.currentReport], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'astatine_report.md';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

async function downloadPDFReport() {
    if (!appState.currentInvestigationId) return;
    
    try {
        const response = await fetch(`${API_BASE}/workflow/${appState.currentInvestigationId}/report/pdf`, {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${appState.token}`
            }
        });
        
        if (!response.ok) throw new Error('Failed to generate PDF');
        
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `pentest_report_${appState.currentInvestigationId}.pdf`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    } catch (error) {
        showError('Error downloading PDF: ' + error.message);
    }
}

function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('theme', theme);
    const icon = document.querySelector('#theme-toggle i');
    if (icon) icon.className = `fas fa-${theme === 'dark' ? 'sun' : 'moon'}`;
}

function startPolling() {
    if (appState.pollingInterval) clearInterval(appState.pollingInterval);
    appState.pollingInterval = setInterval(() => {
        fetchStatus(true);
        fetchMetrics();
    }, 5000);
}

function showError(message, isError = true) {
    const toast = document.getElementById('error-toast');
    const msgEl = document.getElementById('error-message');
    
    msgEl.textContent = message;
    toast.classList.toggle('error', isError);
    toast.classList.add('show');
    
    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}