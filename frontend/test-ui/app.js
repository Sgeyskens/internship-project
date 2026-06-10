const API_BASE = 'http://192.168.1.30:8000/api/v1';

// --- Initialization ---

document.addEventListener('DOMContentLoaded', () => {
    loadThemeSettings();
    loadChatHistory();
    
    // Add keypress listener for chat
    document.getElementById('chatInput').addEventListener('keypress', function (e) {
        if (e.key === 'Enter') {
            sendChat();
        }
    });
});

// --- Theme & Customization Logic ---

function toggleTheme() {
    const isDark = document.getElementById('themeSwitch').checked;
    document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    localStorage.setItem('theme', isDark ? 'dark' : 'light');
}

function updateColors() {
    const primary = document.getElementById('primaryColorPicker').value;
    const secondary = document.getElementById('secondaryColorPicker').value;
    
    document.documentElement.style.setProperty('--primary-color', primary);
    document.documentElement.style.setProperty('--secondary-color', secondary);
    
    localStorage.setItem('primaryColor', primary);
    localStorage.setItem('secondaryColor', secondary);
}

function resetColors() {
    const defaultPrimary = '#0d6efd';
    const defaultSecondary = '#6c757d';
    
    document.getElementById('primaryColorPicker').value = defaultPrimary;
    document.getElementById('secondaryColorPicker').value = defaultSecondary;
    
    updateColors();
}

function loadThemeSettings() {
    const savedTheme = localStorage.getItem('theme') || 'light';
    const savedPrimary = localStorage.getItem('primaryColor') || '#0d6efd';
    const savedSecondary = localStorage.getItem('secondaryColor') || '#6c757d';
    
    document.documentElement.setAttribute('data-theme', savedTheme);
    
    const themeSwitch = document.getElementById('themeSwitch');
    if (themeSwitch) themeSwitch.checked = savedTheme === 'dark';
    
    const primaryColorPicker = document.getElementById('primaryColorPicker');
    if (primaryColorPicker) primaryColorPicker.value = savedPrimary;
    
    const secondaryColorPicker = document.getElementById('secondaryColorPicker');
    if (secondaryColorPicker) secondaryColorPicker.value = savedSecondary;
    
    document.documentElement.style.setProperty('--primary-color', savedPrimary);
    document.documentElement.style.setProperty('--secondary-color', savedSecondary);
}

// --- JSON Beautification Logic ---

function syntaxHighlight(json) {
    if (typeof json !== 'string') {
        json = JSON.stringify(json, undefined, 2);
    }
    json = json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return json.replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g, function (match) {
        let cls = 'json-number';
        if (/^"/.test(match)) {
            if (/:$/.test(match)) {
                cls = 'json-key';
            } else {
                cls = 'json-string';
            }
        } else if (/true|false/.test(match)) {
            cls = 'json-boolean';
        } else if (/null/.test(match)) {
            cls = 'json-boolean';
        }
        return '<span class="' + cls + '">' + match + '</span>';
    });
}

// --- Universal JSON to HTML Parser ---

function createHtmlFromJson(data) {
    if (data === null || data === undefined) return '<span style="color: var(--text-muted); font-style: italic;">null</span>';
    
    if (Array.isArray(data)) {
        if (data.length === 0) return '<span style="color: var(--text-muted); font-style: italic;">Empty Array []</span>';
        
        let html = `<ul style="margin: 5px 0 5px 20px; padding-left: 0; list-style-type: none; color: var(--text-main);">`;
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
                        <td style="padding: 8px 12px; font-weight: 600; color: var(--primary-color); vertical-align: top; width: 25%; white-space: nowrap;">${key}</td>
                        <td style="padding: 8px 12px; vertical-align: top; color: var(--text-main); word-break: break-word;">${valueHtml}</td>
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
             return `<span style="color: var(--error-color); font-weight: bold;">${data}</span>`;
        }
        
        // Handle success indicators
        if (data.toLowerCase() === 'success' || data.toLowerCase() === 'ok') {
            return `<span style="color: var(--success-color); font-weight: bold;">${data}</span>`;
        }

        return `<span style="color: var(--text-main); font-family: monospace;">${data}</span>`;
    }
    
    if (typeof data === 'number') return `<span style="color: #986801; font-family: monospace;">${data}</span>`;
    if (typeof data === 'boolean') return `<span style="color: #0184bc; font-weight: bold; font-family: monospace;">${data}</span>`;
    
    return `<span style="color: var(--text-main);">${String(data)}</span>`;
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

// --- Scope Handling ---

function fillMockData() {
    const mockText = `Subject: Q3 External Infrastructure Assessment - Rules of Engagement (RoE)

Hey team,

Thanks for taking this on. Below is the official scope for the upcoming penetration test. Please read carefully as our infrastructure is a bit of a hybrid mess right now. We have some strict hard-stops you need to adhere to.

--- AUTHORIZED ASSETS (IN-SCOPE) ---
You are explicitly authorized to test the following:
- davinsi.com (ports 80, 443, 8080 only)
- *.dev.davinsi.com (all ports allowed)
- Our primary external subnet: 192.168.100.0/24
- The new cloud range: 10.50.20.10 - 10.50.20.50
- https://api.davinsi.com/v3/graphql (ONLY this specific endpoint)
- portal,davinsi,com (sorry for the typo, my keyboard is broken)

Also, you are good to go on testing uat-server.davinsi.cloud over SSH (port 22).

--- PROHIBITED ASSETS (OUT-OF-SCOPE) ---
Do NOT touch any of the following under any circumstances. If you trigger an alert here, the SOC will block your IP immediately.
- hr.davinsi.com
- *.finance.davinsi.com
- 192.168.100.25 (This is a fragile legacy server sitting inside the authorized subnet above. AVOID IT.)
- 10.50.20.15

Additionally, please avoid the /admin/billing and /checkout paths on all hosts. Under absolutely no circumstances should you touch legacy-mainframe.local or scan anything on port 3306 across the entire board.`;
    document.getElementById('scopeInput').value = mockText;
}

let currentParsedScopeJson = null;

function toggleJsonEditor() {
    const container = document.getElementById('jsonEditorContainer');
    const btn = document.getElementById('toggleEditorBtn');
    if (container.style.display === 'none') {
        container.style.display = 'block';
        btn.textContent = 'Hide Raw JSON Editor';
        if (currentParsedScopeJson) {
            document.getElementById('parsedScopeEditor').value = JSON.stringify(currentParsedScopeJson, null, 2);
        }
    } else {
        container.style.display = 'none';
        btn.textContent = 'Show Raw JSON Editor';
    }
}

async function saveParsedScope() {
    const rawJsonText = document.getElementById('parsedScopeEditor').value;
    try {
        const parsedJson = JSON.parse(rawJsonText);
        const { ok, data } = await apiCall('/scope/edit', 'POST', parsedJson);
        if (ok) {
             showResponse('editorResponse', "Successfully updated parsed scope on the server!", false);
             await fetchState();
        } else {
             showResponse('editorResponse', `Server rejected scope: ${data.detail || JSON.stringify(data)}`, true);
        }
    } catch (e) {
        showResponse('editorResponse', `Invalid JSON formatting: ${e.message}`, true);
    }
}

// --- Display Formatting ---

function formatScopeHTML(stateData) {
    if (!stateData || !stateData.parsed_scope) return null;
    let scopeObj = stateData.parsed_scope;
    currentParsedScopeJson = scopeObj;

    if (!scopeObj.white_list && !scopeObj.black_list) return null;

    let html = '<div class="scope-container">';
    const buildList = (items, badgeClass) => {
        let listHtml = '<ul class="scope-list">';
        items.forEach(item => {
            let val = item.value || (item.start && item.end ? `${item.start} - ${item.end}` : "Unknown");
            let extraInfo = "";
            if (item.network) {
                 if(item.network.port) extraInfo += ` (Port: ${item.network.port})`;
                 if (item.network.service) extraInfo += ` (${item.network.service})`;
            }
            listHtml += `
                <li class="scope-item">
                    <span class="scope-badge ${badgeClass}">${item.type}</span>
                    <span class="scope-value">${val}${extraInfo}</span>
                </li>
            `;
        });
        listHtml += '</ul>';
        return listHtml;
    };

    if (scopeObj.white_list && scopeObj.white_list.length > 0) {
        html += `
            <div class="scope-section">
                <h3 style="color: var(--success-color); border-bottom: 2px solid var(--success-color); padding-bottom: 5px;">✓ Authorized Targets (Whitelist)</h3>
                ${buildList(scopeObj.white_list, "whitelist")}
            </div>
        `;
    }
    if (scopeObj.black_list && scopeObj.black_list.length > 0) {
        html += `
            <div class="scope-section" style="margin-top: 20px;">
                <h3 style="color: var(--error-color); border-bottom: 2px solid var(--error-color); padding-bottom: 5px;">✕ Prohibited Targets (Blacklist)</h3>
                ${buildList(scopeObj.black_list, "blacklist")}
            </div>
        `;
    }
    html += '</div>';
    return html;
}

function formatPlanHTML(planData) {
    // Safely extract the plan whether it came from /plan or nested inside /state
    const actualPlan = planData.plan ? planData.plan : planData;

    if (!actualPlan || !actualPlan.step || actualPlan.step.length === 0) {
        return "<p style='color: var(--text-muted); font-style: italic;'>No execution plan has been generated yet.</p>";
    }

    let html = '<div style="margin-top: 15px; width: 100%;">';
    html += '<h3 style="color: var(--primary-color); border-bottom: 2px solid var(--primary-color); padding-bottom: 5px;">🚀 Strategic Execution Plan</h3>';

    // CRITICAL FIX: Removed 'scope-list' class and explicitly forced vertical column stacking
    html += '<ul style="list-style: none; padding-left: 0; margin-top: 15px; display: flex; flex-direction: column; gap: 20px; width: 100%;">';

    // Normalize steps into a flat array
    let steps = Array.isArray(actualPlan.step) ? actualPlan.step : [actualPlan.step];

    steps.forEach((step, index) => {
        // Unpack nested arrays if Pydantic wrapped them weirdly
        if (Array.isArray(step)) step = step[0];
        if (!step) return;

        const stepId = step.stepid || (index + 1);
        const stepName = step.name || 'Unnamed Action';
        const description = step.description || 'No description provided.';
        const toolName = step.tool_name || 'No Tool Assigned';
        const args = step.tool_args || {};

        // CRITICAL FIX: Removed 'scope-item' class and forced block display with 100% width
        html += `
            <li style="display: block; width: 100%; box-sizing: border-box; background: var(--bg-card); padding: 15px; border-radius: 8px; border-left: 4px solid var(--primary-color); box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                    <span style="background-color: var(--primary-color); color: #fff; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 0.9em;">Step ${stepId}</span>
                    <strong style="color: var(--text-main); font-size: 1.15em;">${stepName}</strong>
                </div>
                <p style="color: var(--text-muted); margin-top: 5px; margin-bottom: 15px; font-size: 0.95em; line-height: 1.4;">${description}</p>

                <div style="background: var(--bg-main); border: 1px solid var(--border-color); border-radius: 6px; overflow: hidden;">
                    <div style="background-color: rgba(13, 110, 253, 0.1); padding: 8px 12px; border-bottom: 1px solid var(--border-color); font-family: 'Consolas', 'Monaco', monospace; font-weight: bold; color: var(--primary-color); display: flex; align-items: center; gap: 8px;">
                        <span>🛠️</span> <span>${toolName}</span>
                    </div>
        `;

        // Format Arguments using the same structured HTML as results
        const argKeys = Object.keys(args);
        if (argKeys.length > 0) {
            html += createHtmlFromJson(args);
        } else {
             html += `<div style="padding: 12px; font-style: italic; color: var(--text-muted); font-size: 0.9em;">No arguments provided</div>`;
        }

        html += `</div>`; // Close Tool Box

        // Results Formatting (Collapsible)
        if (step.result) {
            let resultObj = step.result;
            let resultContent = resultObj;

            // Unpack structured content if it exists
            if (resultObj.structuredContent && resultObj.structuredContent.result) {
                try { resultContent = JSON.parse(resultObj.structuredContent.result); }
                catch(e) { resultContent = resultObj.structuredContent.result; }
            } else if (resultObj.content && Array.isArray(resultObj.content) && resultObj.content.length > 0) {
                try { resultContent = JSON.parse(resultObj.content[0].text); } 
                catch(e) { resultContent = resultObj.content[0].text; }
            }

            html += `
                <details style="margin-top: 12px;">
                    <summary style="cursor: pointer; padding: 8px 12px; background: var(--bg-main); border: 1px solid var(--border-color); border-radius: 4px; font-weight: bold; font-size: 0.9em; color: var(--primary-color); display: inline-block; transition: background 0.2s;">
                        📄 View Execution Result
                    </summary>
                    <div style="margin-top: 8px; padding: 12px; background: var(--bg-main); border: 1px solid var(--border-color); border-radius: 4px; overflow-x: auto; max-height: 450px; overflow-y: auto;">
                        ${formatSpecificResult(resultContent, toolName)}
                    </div>
                </details>
            `;
        }

        html += `</li>`;
    });

    html += '</ul></div>';
    return html;
}

function showResponse(elementId, data, isError = false, parseScope = false, parsePlan = false) {
    const el = document.getElementById(elementId);
    el.style.display = 'block';
    
    if (isError) {
        el.style.borderLeft = `4px solid var(--error-color)`;
        el.className = 'response-area';
        el.innerHTML = `<span style="color: var(--error-color)">Error:</span>\n<span style="color: #fff;">${typeof data === 'string' ? data : JSON.stringify(data, null, 2)}</span>`;
    } else {
        el.style.borderLeft = `4px solid var(--primary-color)`;
        
        if (parseScope && data && data.parsed_scope) {
            try {
                const editorCard = document.getElementById('parsedScopeEditorCard');
                if (editorCard) editorCard.style.display = 'block';
                
                const prettyHtml = formatScopeHTML(data);
                if (prettyHtml) {
                    const visualDisplay = document.getElementById('visualScopeDisplay');
                    if (visualDisplay) visualDisplay.innerHTML = prettyHtml;
                }
            } catch(e) {
                console.error("Error formatting scope visually:", e);
            }
        }
        
        if (parsePlan && data) {
            // Ensure we only try to format if a plan actually exists in the payload
            const hasPlan = data.step || (data.plan && data.plan.step);

            if (hasPlan) {
                try {
                    const planCard = document.getElementById('executionPlanCard');
                    if (planCard) planCard.style.display = 'block';

                    const planHtml = formatPlanHTML(data);
                    const visualPlanDisplay = document.getElementById('visualPlanDisplay');
                    if (visualPlanDisplay) visualPlanDisplay.innerHTML = planHtml;
                } catch(e) {
                    console.error("Error formatting plan visually:", e);
                }
            }
        }

        el.className = 'response-area';
        if (typeof data === 'object') {
            el.innerHTML = syntaxHighlight(data);
        } else {
            el.innerHTML = `<span>${data}</span>`;
        }
    }
}

// --- API Helpers ---

async function apiCall(endpoint, method = 'GET', body = null, responseEl = null, parseScope = false, parsePlan = false) {
    try {
        const options = { method, headers: {} };
        if (body !== null) {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }
        const response = await fetch(`${API_BASE}${endpoint}`, options);
        let data;
        try { data = await response.json(); } catch(e) { data = await response.text(); }
        if (responseEl) showResponse(responseEl, data, !response.ok, parseScope, parsePlan);
        return { ok: response.ok, data };
    } catch (error) {
        if (responseEl) showResponse(responseEl, `Network Error: ${error.message}`, true);
        return { ok: false, data: null };
    }
}

// --- Actions ---

async function fetchScope() {
    const { ok, data } = await apiCall('/scope/', 'GET');
    if (ok && data) {
        if (data.raw_scope) document.getElementById('scopeInput').value = data.raw_scope;
        if (data.parsed_scope) {
             showResponse('scopeResponse', data, false, true);
        }
    }
}

async function submitScope() {
    const text = document.getElementById('scopeInput').value;
    if (!text) return alert('Please enter a scope first.');
    await apiCall('/scope/add', 'POST', { text: text }, 'scopeResponse');
}

async function updateLLM() {
    const payload = {
        provider: document.getElementById('llmProvider').value,
        model: document.getElementById('llmModel').value,
        temperature: parseFloat(document.getElementById('llmTemp').value)
    };
    const key = document.getElementById('llmKey').value;
    const baseUrl = document.getElementById('llmBaseUrl').value;
    if (key) payload.api_key = key;
    if (baseUrl) payload.base_url = baseUrl;
    await apiCall('/settings/llm', 'POST', payload, 'llmResponse');
}

async function startWorkflow() {
    const btn = document.querySelector('button[onclick="startWorkflow()"]');
    const orig = btn.innerHTML;
    btn.innerHTML = '⏳ PROCESSING...';
    btn.disabled = true;
    await apiCall('/start', 'POST', null, 'workflowResponse');
    btn.innerHTML = orig;
    btn.disabled = false;
    // Do not fetch state immediately, let polling handle it or user click manually
    // await fetchState();
}

async function fetchState() {
    await apiCall('/state', 'GET', null, 'workflowResponse', true, true);
}

async function fetchMetrics() {
    await apiCall('/metrics', 'GET', null, 'workflowResponse');
}

async function fetchPlan() {
    await apiCall('/plan', 'GET', null, 'workflowResponse', false, true);
}

let currentRawReport = null; // Store raw MD for download

async function fetchReport() {
    try {
        const response = await fetch(`${API_BASE}/report`);
        if (response.ok) {
            const data = await response.json();
            const reportView = document.getElementById('reportView');
            // Use marked library to parse markdown to HTML
            if (data.report && window.marked) {
                 currentRawReport = data.report;
                 document.getElementById('downloadReportBtn').disabled = false;
                 document.getElementById('downloadPDFReportBtn').disabled = false;
                 reportView.innerHTML = marked.parse(data.report);
            } else {
                 currentRawReport = null;
                 document.getElementById('downloadReportBtn').disabled = true;
                 document.getElementById('downloadPDFReportBtn').disabled = true;
                 reportView.innerHTML = `<span style="color: var(--text-main)">${data.report || 'Empty report returned'}</span>`;
            }
            reportView.style.display = 'block';
        } else {
            const data = await response.json();
            const reportView = document.getElementById('reportView');
            reportView.innerHTML = `<span style="color: var(--error-color)">Error: ${data.detail || 'Failed to load report'}</span>`;
            reportView.style.display = 'block';
        }
    } catch (error) {
         const reportView = document.getElementById('reportView');
         reportView.innerHTML = `<span style="color: var(--error-color)">Network Error: ${error.message}</span>`;
         reportView.style.display = 'block';
    }
}

function downloadReport() {
    if (!currentRawReport) return;
    
    const blob = new Blob([currentRawReport], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    
    a.href = url;
    a.download = `pentest_report_${new Date().toISOString().split('T')[0]}.md`;
    document.body.appendChild(a);
    a.click();
    
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

async function downloadPDFReport() {
    // In test-ui, we don't have a formal appState, but we can try to get the ID from the last response or a global variable if it were defined.
    // For now, since test-ui is a debug tool, we'll try to use a local check.
    const reportView = document.getElementById('reportView');
    if (!reportView) return;
    
    // We'll try to find an investigation ID in the current session/context if possible, 
    // but since test-ui is simplified, we might need the user to provide it or it might be hardcoded in some setups.
    // This UI seems to expect top-level endpoints which don't exist in the current backend.
    
    alert("PDF Download requires a specific Investigation ID. Please use the Pro UI for full report functionality.");
}


// --- Chat ---

async function sendChat() {
    const input = document.getElementById('chatInput');
    const msg = input.value.trim();
    if (!msg) return;
    input.value = '';
    appendMessage('human', msg);
    const { ok, data } = await apiCall('/chat', 'POST', { message: msg });
    if (ok && data && data.messages) renderChat(data.messages);
}

async function loadChatHistory() {
    const { ok, data } = await apiCall('/chat', 'GET', null);
    if (ok && data && data.messages) renderChat(data.messages);
}

function appendMessage(role, content) {
    const box = document.getElementById('chatBox');
    const div = document.createElement('div');
    div.className = `chat-msg ${role === 'human' ? 'chat-user' : 'chat-ai'}`;
    div.textContent = content;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
}

function renderChat(messages) {
    const box = document.getElementById('chatBox');
    box.innerHTML = '';
    messages.forEach(m => appendMessage(m.role, m.content));
}

// --- Polling ---

let lastMessageCount = 0;
let lastStateHash = '';

setInterval(async () => {
    try {
        const res = await fetch(`${API_BASE}/status`);
        if (res.ok) {
            const data = await res.json();
            document.getElementById('apiDot').className = 'dot online';
            document.getElementById('apiText').textContent = 'API Online';
            document.getElementById('nodeText').textContent = (data.current_node || 'IDLE').toUpperCase();
        }

        // Poll Chat History
        const chatRes = await fetch(`${API_BASE}/chat`);
        if (chatRes.ok) {
            const chatData = await chatRes.json();
            if (chatData.messages && chatData.messages.length > lastMessageCount) {
                renderChat(chatData.messages);
                lastMessageCount = chatData.messages.length;
            }
        }
        
        // Auto refresh state if it changed (basic check on plan length or status)
        const stateRes = await fetch(`${API_BASE}/state`);
        if (stateRes.ok) {
             const stateData = await stateRes.json();
             // very basic hash/check to avoid re-rendering every 5s if nothing changed
             const currentHash = stateData.status?.current_node + (stateData.plan?.step?.length || 0);
             if (currentHash !== lastStateHash) {
                 lastStateHash = currentHash;
                 fetchState(); // Re-render visual components if state actually updated
             }
        }

    } catch (e) {
        document.getElementById('apiDot').className = 'dot';
        document.getElementById('apiText').textContent = 'API Offline';
        document.getElementById('nodeText').textContent = 'UNKNOWN';
    }
}, 5000);