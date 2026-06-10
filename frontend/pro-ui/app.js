// Global App State
const appState = {
    theme: localStorage.getItem('theme') || 'light',
    workflowRunning: false,
    currentScope: null,
    currentReport: null,
    tokenCost: parseFloat(localStorage.getItem('tokenCost')) || 0.0000002,
    token: localStorage.getItem('astatine_token') || null,
    pollingInterval: null,
    currentProjectId: localStorage.getItem('current_project_id') || null,
    currentInvestigationId: localStorage.getItem('current_investigation_id') || null,
    projects: [],
    investigations: [],
    lastNode: null,
    allUsers: []
};

// Detect API Base
const API_BASE = 'https://astatine.banaantje.be/api/v1';

// --- Initialization ---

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
    setDisplay('login-overlay', 'none');
    setDisplay('main-nav', 'block');
    setDisplay('main-content', 'block');

    fetchInitialData();
    startPolling();
}

function showLogin() {
    setDisplay('login-overlay', 'flex');
    setDisplay('main-nav', 'none');
    setDisplay('main-content', 'none');
}

function setupEventListeners() {
    console.log('[DEBUG] Setting up event listeners');

    // Tab Navigation
    document.querySelectorAll('.nav-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const tabId = link.getAttribute('data-tab');
            if (tabId) switchTab(tabId);
        });
    });

    // Theme Toggle
    onClick('theme-toggle', () => {
        appState.theme = appState.theme === 'light' ? 'dark' : 'light';
        applyTheme(appState.theme);
    });

    // Context Selectors
    onChange('project-selector', (e) => handleProjectChange(e.target.value));
    onChange('investigation-selector', (e) => handleInvestigationChange(e.target.value));

    // Modals
    onClick('add-project-btn', () => setDisplay('project-modal', 'flex'));
    onClick('add-investigation-btn', () => setDisplay('investigation-modal', 'flex'));

    document.querySelectorAll('.close-modal').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.modal').forEach(m => m.style.display = 'none');
        });
    });

    onClick('submit-project-btn', createProject);
    onClick('submit-investigation-btn', createInvestigation);

    // Actions
    onClick('start-btn', startWorkflow);
    onClick('send-chat-btn', sendChat);

    const chatInput = document.getElementById('chat-input');
    if (chatInput) {
        chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendChat();
        });
    }

    // Scope Modal
    onClick('edit-scope-btn', () => setDisplay('scope-modal', 'flex'));
    onClick('submit-scope-btn', submitScope);
    onClick('fill-mock-btn', fillMockData);

    // Settings & Refresh
    onClick('save-settings-btn', updateLLMSettings);
    onClick('refresh-plan-btn', fetchPlan);
    onClick('download-report-btn', downloadReport);
    onClick('download-pdf-btn', downloadPDFReport);

    // Auth
    const loginForm = document.getElementById('login-form');
    if (loginForm) loginForm.addEventListener('submit', handleLogin);
    onClick('logout-btn', logout);

    // User Search
    setupUserSearch();
}

function setupUserSearch() {
    const userSearchInput = document.getElementById('invite-user-search');
    const userDropdown = document.getElementById('invite-user-id');

    if (!userSearchInput || !userDropdown) return;

    userSearchInput.addEventListener('input', (e) => {
        const searchTerm = e.target.value.toLowerCase();
        const filteredUsers = appState.allUsers.filter(u =>
            (u.username || '').toLowerCase().includes(searchTerm) ||
            (u.email || '').toLowerCase().includes(searchTerm)
        );

        renderUserDropdown(filteredUsers);
        userDropdown.style.display = filteredUsers.length > 0 ? 'block' : 'none';
    });

    document.addEventListener('click', (e) => {
        if (e.target !== userSearchInput && e.target !== userDropdown) {
            userDropdown.style.display = 'none';
        }
    });

    userSearchInput.addEventListener('focus', () => {
         renderUserDropdown(appState.allUsers);
         userDropdown.style.display = 'block';
    });

    userDropdown.addEventListener('change', (e) => {
         const selectedOption = e.target.options[e.target.selectedIndex];
         if(selectedOption) {
             userSearchInput.value = selectedOption.text;
             userDropdown.style.display = 'none';
         }
    });
}

/**
 * Switch between application tabs.
 */
window.switchTab = function(tabId) {
    document.querySelectorAll('.nav-link').forEach(link => {
        link.classList.toggle('active', link.getAttribute('data-tab') === tabId);
    });

    document.querySelectorAll('.tab-pane').forEach(pane => {
        pane.classList.toggle('active', pane.id === `tab-${tabId}`);
    });

    if (!appState.currentInvestigationId) return;

    const tabActions = {
        'scope': fetchScope,
        'report': fetchReport,
        'plan': fetchPlan,
        'settings': () => {
            fetchProjectUsers();
            fetchAllUsers();
        }
    };

    if (tabActions[tabId]) {
        tabActions[tabId]();
    }
};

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

        let data = {};
        const text = await response.text(); // Read text first to prevent JSON parse errors on empty bodies
        const contentType = response.headers.get("content-type");

        if (text) {
            if (contentType && contentType.includes("application/json")) {
                try {
                    data = JSON.parse(text);
                } catch (err) {
                    data = { detail: "Invalid JSON response from server." };
                }
            } else {
                data = { detail: text };
            }
        }

        if (!response.ok) throw new Error(data.detail || `API Error: ${response.status}`);
        return data;
    } catch (error) {
        if (!silent) showError(error.message);
        throw error;
    }
}

// --- Auth & Initial Data ---

async function handleLogin(event) {
    event.preventDefault();
    const username = getVal('login-username');
    const rawPassword = getVal('login-password');
    const errorEl = document.getElementById('login-error');
    if(errorEl) errorEl.style.display = 'none';

    try {
        const response = await fetch(`${API_BASE}/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: new URLSearchParams({ username, password: rawPassword })
        });

        let data = {};
        const text = await response.text();
        if (text) data = JSON.parse(text);

        if (!response.ok) throw new Error(data.detail || 'Login failed');
        if (!data.access_token) throw new Error('Invalid token received');

        appState.token = data.access_token;
        localStorage.setItem('astatine_token', data.access_token);
        showApp();

    } catch (error) {
        if(errorEl) {
            errorEl.textContent = error.message;
            errorEl.style.display = 'block';
        }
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

async function fetchInitialData() {
    try {
        await fetchProjects();
        if (appState.currentProjectId) {
            await fetchInvestigations(appState.currentProjectId);
        }
        if (appState.currentInvestigationId) {
            await Promise.allSettled([
                fetchStatus(true),
                fetchScope(),
                fetchChatHistory(),
                fetchLLMSettings(),
                fetchProjectUsers()
            ]);
        }
    } catch (e) {
        console.warn('Initial data incomplete:', e);
    }
}

// --- Multi-Investigation & Access Control ---

async function fetchProjects() {
    try {
        const projects = await apiCall('/projects');
        appState.projects = Array.isArray(projects) ? projects : [];
        renderSelector('project-selector', appState.projects, appState.currentProjectId, 'Select Project...');

        if (!appState.currentProjectId && appState.projects.length > 0) {
            handleProjectChange(appState.projects[0].id);
        }
    } catch (e) { console.error(e); }
}

async function fetchInvestigations(projectId) {
    if (!projectId) return;
    try {
        const investigations = await apiCall(`/investigations/${projectId}`);
        appState.investigations = Array.isArray(investigations) ? investigations : [];
        renderSelector('investigation-selector', appState.investigations, appState.currentInvestigationId, 'Select Investigation...');

        if (!appState.currentInvestigationId && appState.investigations.length > 0) {
            handleInvestigationChange(appState.investigations[0].id);
        }
    } catch (e) { console.error(e); }
}

function renderSelector(selectorId, items, selectedId, defaultText) {
    const selector = document.getElementById(selectorId);
    if (!selector) return;

    selector.innerHTML = `<option value="">${defaultText}</option>`;
    if (Array.isArray(items)) {
        items.forEach(item => {
            const opt = document.createElement('option');
            opt.value = item.id;
            opt.textContent = item.name;
            opt.selected = item.id === selectedId;
            selector.appendChild(opt);
        });
    }
}

async function handleProjectChange(projectId) {
    if (!projectId) return;
    appState.currentProjectId = projectId;
    localStorage.setItem('current_project_id', projectId);
    appState.currentInvestigationId = null;
    localStorage.removeItem('current_investigation_id');

    await fetchInvestigations(projectId);
}

async function handleInvestigationChange(investigationId) {
    if (!investigationId) return;
    appState.currentInvestigationId = investigationId;
    localStorage.setItem('current_investigation_id', investigationId);

    fetchInitialData();
}

async function createProject() {
    const name = getVal('project-name-input');
    const desc = getVal('project-desc-input');

    if (!name) return showError('Project name is required');

    try {
        const project = await apiCall('/projects', 'POST', { name, description: desc });
        setDisplay('project-modal', 'none');
        setVal('project-name-input', '');
        setVal('project-desc-input', '');

        await fetchProjects();
        if (project && project.id) handleProjectChange(project.id);
        showError('Project created successfully', false);
    } catch (e) {}
}

async function createInvestigation() {
    if (!appState.currentProjectId) return showError('Select a project first');

    const name = getVal('investigation-name-input');
    if (!name) return showError('Investigation name is required');

    try {
        const investigation = await apiCall(`/investigations/${appState.currentProjectId}`, 'POST', { name });
        setDisplay('investigation-modal', 'none');
        setVal('investigation-name-input', '');

        await fetchInvestigations(appState.currentProjectId);
        if (investigation && investigation.id) handleInvestigationChange(investigation.id);
        showError('Investigation started', false);
    } catch (e) {}
}

async function fetchProjectUsers() {
    if (!appState.currentProjectId) return;
    try {
        const users = await apiCall(`/projects/${appState.currentProjectId}/users`);
        renderTeamList(users);
    } catch (e) {}
}

function renderTeamList(users) {
    const list = document.getElementById('team-list');
    if (!list || !Array.isArray(users)) return; // Prevents crash if users is an error object
    list.innerHTML = '';
    users.forEach(u => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${escapeHtml(u.username)}</td>
            <td>${escapeHtml(u.email)}</td>
            <td><span class="badge">${escapeHtml(u.user_role)}</span></td>
            <td>
                <button onclick="revokeAccess('${u.id}')" class="icon-btn text-error small" title="Revoke Access">
                    <i class="fas fa-user-minus"></i>
                </button>
            </td>
        `;
        list.appendChild(row);
    });
}

// User Management

async function fetchAllUsers() {
    try {
        const users = await apiCall('/users', 'GET', null, true);
        appState.allUsers = Array.isArray(users) ? users : [];
        renderUserDropdown(appState.allUsers);
    } catch (e) {
        // Likely not an admin, ignore silently
    }
}

function renderUserDropdown(users) {
    const dropdown = document.getElementById('invite-user-id');
    if (!dropdown || !Array.isArray(users)) return;

    dropdown.innerHTML = '';
    users.forEach(u => {
        const opt = document.createElement('option');
        opt.value = u.id;
        opt.textContent = `${u.username} (${u.email})`;
        dropdown.appendChild(opt);
    });
}

window.inviteUser = async () => {
    if (!appState.currentProjectId) return showError('Select a project first');

    const userId = getVal('invite-user-id');
    const role = getVal('invite-role');

    if (!userId) return showError('Please select a user');

    try {
        await apiCall(`/projects/${appState.currentProjectId}/users`, 'POST', { user_id: userId, role });
        setVal('invite-user-search', '');
        setDisplay('invite-user-id', 'none');
        fetchProjectUsers();
        showError('User invited', false);
    } catch (e) {}
};

window.createUser = async () => {
    const username = getVal('create-user-username');
    const email = getVal('create-user-email');
    const password = getVal('create-user-password');
    const role = getVal('create-user-role');

    if (!username || !email || !password) return showError("Please fill all fields");

    try {
        await apiCall('/users', 'POST', { username, email, password, role });

        setVal('create-user-username', '');
        setVal('create-user-email', '');
        setVal('create-user-password', '');

        showError('User created successfully', false);
        fetchAllUsers();
    } catch (e) {}
};

window.revokeAccess = async (userId) => {
    if (!appState.currentProjectId) return;
    if (!confirm('Are you sure you want to revoke this user\'s access to the project?')) return;
    try {
        await apiCall(`/projects/${appState.currentProjectId}/users/${userId}`, 'DELETE');
        fetchProjectUsers();
        showError('Access revoked', false);
    } catch (e) {}
};

// --- Core Data Fetching & Display ---

async function fetchStatus(silent = false) {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/workflow/${appState.currentInvestigationId}/status`, 'GET', null, silent);
        const node = data.current_node || 'IDLE';

        if (appState.lastNode && appState.lastNode !== node && node !== 'IDLE') {
            addSystemMessageToChat(`Workflow transitioned to: **${node}**`);
        }
        appState.lastNode = node;

        updateNodeDisplay(node);
        updateApiStatus(true);

    } catch (e) {
        updateApiStatus(false);
        updateNodeDisplay('OFFLINE');
    }
}

function updateApiStatus(isOnline) {
    const dotEl = document.getElementById('api-status-dot');
    const textEl = document.getElementById('api-status-text');

    if (dotEl) {
        if (isOnline) dotEl.classList.add('online');
        else dotEl.classList.remove('online');
    }
    if (textEl) {
        textEl.textContent = isOnline ? 'API Connected' : 'API Offline';
    }
}

function updateNodeDisplay(node) {
    const el = document.getElementById('current-node-display');
    if (el) el.textContent = node ? node.toUpperCase() : 'UNKNOWN';

    // Progress Calculation
    const progressEl = document.getElementById('main-progress');
    const percentEl = document.getElementById('progress-percent');

    if (progressEl || percentEl) {
        const nodes = ['idle', 'scope_parser', 'scope_validator', 'waiting_for_human', 'input_node', 'planner_node', 'execution_node', 'reporter_node'];
        const index = nodes.indexOf(node ? node.toLowerCase() : 'idle');
        const percent = index >= 0 ? Math.round((index / (nodes.length - 1)) * 100) : 0;

        if (progressEl) progressEl.style.width = `${percent}%`;
        if (percentEl) percentEl.textContent = `${percent}% Complete`;
    }
}

async function startWorkflow() {
    if (!appState.currentInvestigationId) return showError('Select an investigation');
    const btn = document.getElementById('start-btn');
    if(!btn) return;

    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Starting...';
    try {
        await apiCall(`/workflow/${appState.currentInvestigationId}/start`, 'POST');
        appState.workflowRunning = true;
        showError('Workflow initiated', false);
    } catch (e) {
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-play"></i> Start Workflow';
    }
}

async function fetchScope() {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/scope/${appState.currentInvestigationId}`, 'GET', null, true);
        if (data.raw_scope !== undefined) {
            setVal('scope-raw-input', data.raw_scope);
        }
        if (data.parsed_scope) {
            appState.currentScope = data.parsed_scope;
            renderScopeSummary(data.parsed_scope);
            renderScopeItems();
        }
    } catch (e) {}
}

async function submitScope() {
    if (!appState.currentInvestigationId) return showError('Select an investigation');
    const text = getVal('scope-raw-input');

    if (!text) return showError('Scope cannot be empty');

    try {
        await apiCall(`/scope/${appState.currentInvestigationId}/add`, 'POST', { text });
        setDisplay('scope-modal', 'none');
        fetchScope();
        showError('Scope uploaded and parsed!', false);
    } catch (e) {}
}

window.saveScopeEdits = async () => {
    if (!appState.currentInvestigationId) return;
    try {
        await apiCall(`/scope/${appState.currentInvestigationId}/edit`, 'POST', appState.currentScope || {});
        showError('Scope Saved & Synchronized', false);
        fetchScope();
    } catch (e) {}
};

async function fetchPlan() {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/workflow/${appState.currentInvestigationId}/plan`, 'GET', null, true);
        renderPlan(data);
    } catch (e) {}
}

async function fetchChatHistory() {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/chat/${appState.currentInvestigationId}`, 'GET', null, true);
        if(data && data.messages) renderChat(data.messages);
    } catch (e) {}
}

async function sendChat() {
    if (!appState.currentInvestigationId) return showError('Select an investigation');
    const input = document.getElementById('chat-input');
    if(!input) return;

    const msg = input.value.trim();
    if (!msg) return;
    input.value = '';

    try {
        const data = await apiCall(`/chat/${appState.currentInvestigationId}`, 'POST', { message: msg });
        if(data && data.messages) renderChat(data.messages);
    } catch (e) {
        input.value = msg;
    }
}

function addSystemMessageToChat(message) {
    const container = document.getElementById('chat-messages');
    if (!container || typeof marked === 'undefined') return;

    const el = document.createElement('div');
    el.className = `chat-message system`;
    el.innerHTML = `
        <div class="chat-avatar"><i class="fas fa-cog"></i></div>
        <div class="chat-bubble" style="background-color: var(--bg-hover); font-style: italic; color: var(--text-muted);">${marked.parse(message)}</div>
    `;
    container.appendChild(el);
    container.scrollTop = container.scrollHeight;
}

async function fetchMetrics() {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/workflow/${appState.currentInvestigationId}/metrics`, 'GET', null, true);
        renderMetrics(data);
    } catch (e) {}
}

async function fetchReport() {
    if (!appState.currentInvestigationId) return;
    try {
        const data = await apiCall(`/workflow/${appState.currentInvestigationId}/report`, 'GET', null, true);
        if (data && data.report && typeof marked !== 'undefined') {

            // Handle cross-version compatibility for marked.js
            if (typeof marked.use === 'function') {
                marked.use({ gfm: true, breaks: true });
            } else if (typeof marked.setOptions === 'function') {
                marked.setOptions({ gfm: true, breaks: true });
            }

            const reportView = document.getElementById('report-view');
            if(reportView) {
                reportView.innerHTML = marked.parse(data.report);
                reportView.scrollTop = 0;
            }

            const dlBtn = document.getElementById('download-report-btn');
            if(dlBtn) dlBtn.disabled = false;

            const pdfBtn = document.getElementById('download-pdf-btn');
            if(pdfBtn) pdfBtn.disabled = false;

            appState.currentReport = data.report;
        }
    } catch (e) {}
}

// --- Scope Rendering & Manipulation ---

function renderScopeSummary(scope) {
    const container = document.getElementById('scope-summary');
    if (!container) return;

    const wlCount = scope?.white_list?.length || 0;
    const blCount = scope?.black_list?.length || 0;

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

function renderScopeItems() {
    if(!appState.currentScope) return;

    const renderList = (items, containerId, listKey) => {
        const container = document.getElementById(containerId);
        if (!container) return;

        container.innerHTML = '';
        if (!Array.isArray(items) || items.length === 0) {
            container.innerHTML = '<div class="empty-state"><p class="muted">No items defined.</p></div>';
            return;
        }

        items.forEach((item, index) => {
            const card = document.createElement('div');
            card.className = 'scope-item-card';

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
                        ${['domain', 'ip', 'ip_range', 'cidr', 'endpoint', 'hostname', 'cloud-tenant', 'cloud-storage'].map(type => 
                            `<option value="${type}" ${item.type === type ? 'selected' : ''}>${type.replace('-', ' ').replace(/\b\w/g, l => l.toUpperCase())}</option>`
                        ).join('')}
                    </select>
                </div>
                ${valFields}
                <button onclick="removeScopeItem('${listKey}', ${index})" class="icon-btn text-error" style="margin-top: auto; padding-bottom: 12px;"><i class="fas fa-trash"></i></button>
            `;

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

            let httpSec = null;
            if (['endpoint', 'domain'].includes(item.type)) {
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

            const sectionsRow = document.createElement('div');
            sectionsRow.style.display = 'flex';
            sectionsRow.style.flexWrap = 'wrap';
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

    if (!appState.currentScope) appState.currentScope = {}; // Prevents null crash
    if (!appState.currentScope[listKey]) appState.currentScope[listKey] = [];
    appState.currentScope[listKey].unshift(newItem);
    renderScopeItems();
};

window.removeScopeItem = (listKey, index) => {
    if(appState.currentScope && appState.currentScope[listKey]) {
        appState.currentScope[listKey].splice(index, 1);
        renderScopeItems();
    }
};

window.updateItemField = (listKey, index, field, value) => {
    if(appState.currentScope && appState.currentScope[listKey] && appState.currentScope[listKey][index]) {
        appState.currentScope[listKey][index][field] = value;
        if (field === 'type') renderScopeItems();
    }
};

window.updateNested = (listKey, index, objKey, field, value, isInt = false) => {
    if(!appState.currentScope || !appState.currentScope[listKey] || !appState.currentScope[listKey][index]) return;

    const item = appState.currentScope[listKey][index];
    if (!item[objKey]) item[objKey] = {};

    let processedValue = value;
    if (isInt) {
        processedValue = parseInt(value, 10);
        if (isNaN(processedValue)) processedValue = null;
        if (field === 'port' && processedValue !== null) {
            processedValue = Math.max(1, Math.min(65535, processedValue));
        }
    }

    item[objKey][field] = processedValue;
};

// Updated renderPlan function with single flat table result display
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

        // Build the result HTML if available
        let resultHtml = '';
        if (step.result) {
            let resultContent = step.result;

            // Unpack structured content if needed
            if (step.result.structuredContent && step.result.structuredContent.result) {
                try {
                    resultContent = JSON.parse(step.result.structuredContent.result);
                } catch(e) {
                    resultContent = step.result.structuredContent.result;
                }
            } else if (step.result.content && Array.isArray(step.result.content)) {
                try {
                    resultContent = JSON.parse(step.result.content[0].text);
                } catch(e) {
                    resultContent = step.result.content[0].text;
                }
            }

            resultHtml = `
                <details style="margin-top: 12px;">
                    <summary style="cursor: pointer; padding: 8px 12px; background: var(--section-bg); border: 1px solid var(--border-color); border-radius: 4px; font-weight: bold; font-size: 0.95em; color: var(--primary-color); display: block; transition: background 0.2s; user-select: none;">
                        View Execution Result
                    </summary>
                    <div style="margin-top: 8px; padding: 0; background: transparent; border-radius: 4px; overflow: auto; max-height: 600px;">
                        ${flattenToSingleTable(resultContent)}
                    </div>
                </details>
            `;
        }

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
            ${resultHtml}
        `;
        container.appendChild(el);
    });
}

// New function: Flatten all hierarchical data into a single flat table with last key only
function flattenToSingleTable(data, prefix = '') {
    if (data === null || data === undefined) {
        return '<span style="color: var(--text-muted); font-style: italic;">null</span>';
    }

    let rows = [];

    // Recursively flatten the data structure
    function flatten(obj, parentKey = '') {
        if (obj === null || obj === undefined) {
            return;
        }

        if (Array.isArray(obj)) {
            obj.forEach((item, index) => {
                const keyPath = parentKey ? `${parentKey}[${index}]` : `[${index}]`;
                if (typeof item === 'object' && item !== null) {
                    flatten(item, keyPath);
                } else {
                    rows.push({ fullPath: keyPath, key: `[${index}]`, value: item });
                }
            });
        } else if (typeof obj === 'object') {
            Object.keys(obj).forEach(key => {
                const value = obj[key];
                const keyPath = parentKey ? `${parentKey}.${key}` : key;

                if (value === null || value === undefined) {
                    rows.push({ fullPath: keyPath, key: key, value: value });
                } else if (Array.isArray(value)) {
                    if (value.length === 0) {
                        rows.push({ fullPath: keyPath, key: key, value: '[]' });
                    } else if (typeof value[0] === 'object') {
                        // Flatten array of objects
                        flatten(value, keyPath);
                    } else {
                        // Simple array values
                        rows.push({ fullPath: keyPath, key: key, value: value.join(', ') });
                    }
                } else if (typeof value === 'object') {
                    // Recursively flatten nested objects
                    flatten(value, keyPath);
                } else {
                    rows.push({ fullPath: keyPath, key: key, value: value });
                }
            });
        }
    }

    flatten(data);

    if (rows.length === 0) {
        return '<span style="color: var(--text-muted); font-style: italic;">No data available</span>';
    }

    // Generate single table with all flattened rows
    let html = `
        <table style="width: 100%; border-collapse: collapse; font-size: 0.94em; margin: 0; table-layout: fixed; background: var(--card-bg);">
            <tbody>
    `;

    rows.forEach((row, index) => {
        const isLast = index === rows.length - 1;
        const borderBottom = isLast ? '' : 'border-bottom: 1px solid var(--border-color);';
        const valueHtml = formatFlatValue(row.value);
        const nestingLevel = (row.fullPath.match(/\./g) || []).length;
        const keyIndent = nestingLevel * 12;

        html += `
            <tr style="${borderBottom}">
                <td style="padding: 8px 12px; font-weight: 600; color: var(--primary-color); vertical-align: top; width: 35%; word-wrap: break-word; background: rgba(100, 150, 200, 0.04); font-size: 0.92em; padding-left: ${12 + keyIndent}px; font-family: monospace;" title="${escapeHtml(row.fullPath)}">
                    ${escapeHtml(row.key)}
                </td>
                <td style="padding: 8px 12px; vertical-align: top; color: var(--text-primary); word-wrap: break-word; font-size: 0.92em;">
                    ${valueHtml}
                </td>
            </tr>
        `;
    });

    html += `
            </tbody>
        </table>
    `;

    return html;
}

// Helper function: Format flat values with styling
function formatFlatValue(value) {
    if (value === null || value === undefined) {
        return '<span style="color: var(--text-muted); font-style: italic;">null</span>';
    }

    if (typeof value === 'string') {
        // Try to parse JSON strings
        if ((value.startsWith('{') && value.endsWith('}')) || (value.startsWith('[') && value.endsWith(']'))) {
            try {
                JSON.parse(value);
                return `<span style="color: var(--secondary-color); font-family: monospace; font-size: 0.9em;">[JSON Object]</span>`;
            } catch(e) {
                // Not valid JSON
            }
        }

        // Color code error/success strings
        if (value.toLowerCase().includes('error') || value.toLowerCase().includes('failed')) {
            return `<span style="color: var(--error-color); font-weight: bold;">${escapeHtml(value)}</span>`;
        }
        if (value.toLowerCase() === 'success' || value.toLowerCase() === 'ok') {
            return `<span style="color: var(--success-color); font-weight: bold;">${escapeHtml(value)}</span>`;
        }

        return `<span style="color: var(--text-primary); font-family: monospace;">${escapeHtml(value)}</span>`;
    }

    if (typeof value === 'number') {
        return `<span style="color: #d19a66; font-family: monospace;">${value}</span>`;
    }

    if (typeof value === 'boolean') {
        return `<span style="color: #56b6c2; font-weight: bold; font-family: monospace;">${value}</span>`;
    }

    return `<span style="color: var(--text-primary);">${escapeHtml(value)}</span>`;
}
// 3. Format the result data for display (already in your code)
function formatSpecificResult(resultContent, toolName) {
    if (!resultContent) return `<p style="color: var(--text-muted); font-style: italic;">No result data returned.</p>`;

    let payload = resultContent;
    if (resultContent.data !== undefined) {
        payload = resultContent.data;
    }

    return createHtmlFromJson(payload);
}

function renderChat(messages) {
    const container = document.getElementById('chat-messages');
    if (!container || !Array.isArray(messages) || typeof marked === 'undefined') return;

    // Preserve system messages
    const systemMessagesHtml = Array.from(container.children)
        .filter(child => child.classList.contains('system'))
        .map(child => child.outerHTML);

    container.innerHTML = systemMessagesHtml.join('');

    messages.forEach(msg => {
        if(!msg) return;

        let parsedContent = msg.content || '';
        let role = msg.role || 'unknown';

        // Handle string representation of objects
        if (typeof msg === 'string') {
           const contentMatch = msg.match(/content=['"]([^'"]+)['"]/s) || msg.match(/content=(.*?)(?:, tool_calls|$)/s);

           if (contentMatch) {
               parsedContent = contentMatch[1].trim();
               // Clean up any trailing/leading quotes from the greedy match
               if (parsedContent.startsWith("'") && parsedContent.endsWith("'")) {
                   parsedContent = parsedContent.slice(1, -1);
               } else if (parsedContent.startsWith('"') && parsedContent.endsWith('"')) {
                   parsedContent = parsedContent.slice(1, -1);
               }
           } else {
               parsedContent = msg; // Fallback
           }
        } else if (typeof parsedContent === 'string') {
             // msg is an object, but parsedContent might still be the weird string format if the backend sent it that way inside the content property
             const contentMatch = parsedContent.match(/content=['"]([^'"]+)['"]/s) || parsedContent.match(/content=(.*?)(?:, tool_calls|$)/s);
             if (contentMatch) {
                 parsedContent = contentMatch[1].trim();
                 if (parsedContent.startsWith("'") && parsedContent.endsWith("'")) {
                     parsedContent = parsedContent.slice(1, -1);
                 } else if (parsedContent.startsWith('"') && parsedContent.endsWith('"')) {
                     parsedContent = parsedContent.slice(1, -1);
                 }
             }
        }

        const content = marked.parse(parsedContent);
        const roleClass = (role === 'ai' || role === 'assistant') ? 'ai' : role;

        // Avoid adding exact duplicates
        const exists = Array.from(container.children).some(child => {
            const bubble = child.querySelector('.chat-bubble');
            return bubble && bubble.innerHTML === content && child.classList.contains(roleClass);
        });

        if (!exists) {
            const el = document.createElement('div');
            el.className = `chat-message ${escapeHtml(roleClass)}`;
            const icon = roleClass === 'human' ? 'user' : 'robot';
            el.innerHTML = `
                <div class="chat-avatar"><i class="fas fa-${icon}"></i></div>
                <div class="chat-bubble">${content}</div>
            `;
            container.appendChild(el);
        }
    });

    container.scrollTop = container.scrollHeight;
}

function renderMetrics(metrics) {
    const tokensEl = document.getElementById('metric-tokens');
    const costEl = document.getElementById('metric-cost');
    const stepsEl = document.getElementById('metric-steps');

    if (!tokensEl || !costEl || !stepsEl) return;

    if (!Array.isArray(metrics)) {
        tokensEl.textContent = '0';
        costEl.textContent = '$0.0000';
        stepsEl.textContent = '0';
        return;
    }

    const totalTokens = metrics.reduce((acc, m) => acc + (m.total_tokens || 0), 0);
    const totalCost = totalTokens * appState.tokenCost;
    const totalSteps = metrics.length;

    tokensEl.textContent = totalTokens.toLocaleString();
    costEl.textContent = `$${totalCost.toFixed(4)}`;
    stepsEl.textContent = totalSteps;
}

// --- Universal JSON to HTML Parser ---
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

// --- LLM Settings ---

async function fetchLLMSettings() {
    try {
        const data = await apiCall('/settings/llm', 'GET', null, true);
        if(!data) return;

        setVal('setting-provider', data.provider || 'gemini');
        setVal('setting-model', data.model);
        setVal('setting-api-key', data.api_key);
        setVal('setting-temperature', data.temperature);
        setVal('setting-max-tokens', data.max_tokens);
        setVal('setting-top-p', data.top_p);
        setVal('setting-top-k', data.top_k);
        setVal('setting-base-url', data.base_url);
        setVal('setting-project', data.project);
        setVal('setting-location', data.location);
        setVal('setting-token-cost', appState.tokenCost);

    } catch (e) {}
}

async function updateLLMSettings() {
    const payload = {
        provider: getVal('setting-provider') || 'gemini'
    };

    const stringFields = ['api_key', 'model', 'base_url', 'project', 'location'];
    stringFields.forEach(field => {
        const val = getVal(`setting-${field.replace('_', '-')}`);
        if(val) payload[field] = val;
    });

    const numFields = {
        temperature: { isFloat: true },
        max_tokens: { isFloat: false },
        top_p: { isFloat: true },
        top_k: { isFloat: false }
    };

    for (const [key, info] of Object.entries(numFields)) {
        const val = getVal(`setting-${key.replace('_', '-')}`);
        if (val) {
            const parsed = info.isFloat ? parseFloat(val) : parseInt(val, 10);
            if (!isNaN(parsed)) payload[key] = parsed;
        }
    }

    const tokenCostVal = getVal('setting-token-cost');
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
        fetchMetrics();
    } catch (e) {}
}

// --- Utilities ---

function getVal(id) {
    const el = document.getElementById(id);
    return el ? el.value : null;
}

function setVal(id, val) {
    const el = document.getElementById(id);
    if(el && val !== undefined && val !== null) el.value = val;
}

function setDisplay(id, display) {
    const el = document.getElementById(id);
    if(el) el.style.display = display;
}

function onClick(id, handler) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', handler);
}

function onChange(id, handler) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('change', handler);
}

function fillMockData() {
    setVal('scope-raw-input', "davinsi.com\n192.168.100.0/24\nhttps://api.example.com/v1");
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
        if (appState.currentInvestigationId) {
            fetchStatus(true);
            fetchMetrics();
            fetchChatHistory();
        }
    }, 5000);
}

function showError(message, isError = true) {
    const toast = document.getElementById('error-toast');
    const msgEl = document.getElementById('error-message');
    if (!toast || !msgEl) return;

    msgEl.textContent = message;
    toast.classList.toggle('error', isError);
    toast.classList.add('show');

    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}

function escapeHtml(unsafe) {
    if (unsafe === null || unsafe === undefined) return '';
    return unsafe.toString()
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#039;");
}