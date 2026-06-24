/**
 * analyze.js - Handles the chat interface and results rendering
 */

const chatMessages = document.getElementById('chat-messages');
const chatInput = document.getElementById('chat-input');
const resultsContent = document.getElementById('results-content');
let charts = {}; // Store chart instances

document.addEventListener('DOMContentLoaded', () => {
    if (chatInput) {
        chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendQuestion();
        });
        
        // Fetch current dataset info for the badge
        fetch('/api/dataset-info')
            .then(r => r.json())
            .then(data => {
                if (data.loaded) {
                    document.getElementById('chat-dataset-name').textContent = data.filename;
                }
            });
    }
});

async function sendQuestion(explicitOptions = {}) {
    const question = explicitOptions.question || chatInput.value.trim();
    if (!question && !explicitOptions.explicit_column) return;

    if (!explicitOptions.question) {
        appendMessage('user', question);
        chatInput.value = '';
    }

    // UI State: thinking
    const loadingId = appendLoadingMessage();
    
    try {
        const response = await fetch('/api/ask', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                question: question,
                ...explicitOptions
            })
        });
        const data = await response.json();
        
        removeLoadingMessage(loadingId);

        if (data.ambiguous) {
            appendAmbiguityMessage(data);
        } else if (data.success) {
            appendMessage('assistant', data.explanation, data);
            renderResult(data);
        } else {
            appendMessage('assistant', data.error || 'Sorry, I encountered an error processing that question.');
        }

    } catch (error) {
        removeLoadingMessage(loadingId);
        console.error('Error:', error);
        appendMessage('assistant', 'An error occurred while connecting to the server.');
    }
}

function appendMessage(role, text, data = null) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `chat-message ${role}-message`;
    
    const icon = role === 'assistant' ? 'fa-robot' : 'fa-user';
    
    let html = `
        <div class="message-avatar">
            <div class="avatar-icon-wrap"><i class="fa-solid ${icon}"></i></div>
        </div>
        <div class="message-bubble clay-card">
            <p>${text}</p>
    `;

    // Process warnings
    if (data && data.warnings && data.warnings.length > 0) {
        data.warnings.forEach(w => {
            html += `
                <div class="sanity-warning">
                    <div class="sanity-warning-icon"><i class="fa-solid fa-triangle-exclamation"></i></div>
                    <div class="sanity-warning-text">
                        <strong>Statistical Caveat</strong>
                        ${w}
                    </div>
                </div>
            `;
        });
    }

    // Process "Show Your Work"
    if (data && data.generated_code && SHOW_CODE) {
        const codeId = 'code-' + Math.random().toString(36).substr(2, 9);
        html += `
            <button class="code-toggle-btn" onclick="toggleCode('${codeId}')">
                <i class="fa-solid fa-code"></i> View Pandas Code
            </button>
            <div id="${codeId}" class="code-panel">
${data.generated_code}</div>
        `;
    }

    html += `</div>`;
    msgDiv.innerHTML = html;
    chatMessages.appendChild(msgDiv);
    scrollChat();
}

function appendAmbiguityMessage(data) {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'chat-message assistant-message';
    
    let html = `
        <div class="message-avatar">
            <div class="avatar-icon-wrap"><i class="fa-solid fa-robot"></i></div>
        </div>
        <div class="message-bubble clay-card">
            <p>${data.message}</p>
            <div class="ambiguity-options">
    `;
    
    data.options.forEach(opt => {
        html += `<button class="ambiguity-btn" onclick="resolveAmbiguity('${opt}', '${data.ambiguity_term}')">${opt}</button>`;
    });
    
    html += `</div></div>`;
    msgDiv.innerHTML = html;
    chatMessages.appendChild(msgDiv);
    scrollChat();
}

function resolveAmbiguity(column, term) {
    // Find the last user message to get the original question
    const userMessages = document.querySelectorAll('.user-message .message-bubble p');
    const originalQuestion = userMessages[userMessages.length - 1].textContent;
    
    sendQuestion({
        question: originalQuestion,
        explicit_column: column,
        explicit_column_for: term
    });
}

function appendLoadingMessage() {
    const id = 'loading-' + Date.now();
    const msgDiv = document.createElement('div');
    msgDiv.className = 'chat-message assistant-message';
    msgDiv.id = id;
    msgDiv.innerHTML = `
        <div class="message-avatar">
            <div class="avatar-icon-wrap"><i class="fa-solid fa-robot"></i></div>
        </div>
        <div class="message-bubble clay-card">
            <div class="loading-spinner" style="width:20px; height:20px; margin:0;"></div>
        </div>
    `;
    chatMessages.appendChild(msgDiv);
    scrollChat();
    return id;
}

function removeLoadingMessage(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
}

function scrollChat() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function toggleCode(id) {
    const el = document.getElementById(id);
    el.classList.toggle('visible');
}

function askSuggestion(el) {
    chatInput.value = el.textContent;
    sendQuestion();
}

function renderResult(data) {
    resultsContent.innerHTML = '';
    
    // 1. Render Chart if exists
    if (data.chart_config) {
        const chartWrapper = document.createElement('div');
        chartWrapper.className = 'clay-card';
        chartWrapper.innerHTML = `
            <div class="chart-container">
                <canvas id="result-chart"></canvas>
            </div>
        `;
        resultsContent.appendChild(chartWrapper);
        
        const ctx = document.getElementById('result-chart').getContext('2d');
        // Destroy existing chart if any
        if (charts['result']) charts['result'].destroy();
        charts['result'] = new Chart(ctx, data.chart_config);
    }

    // 2. Render Table if exists
    if (data.result_data) {
        const tableCard = document.createElement('div');
        tableCard.className = 'clay-card result-table-card';
        
        let tableHtml = `
            <h3><i class="fa-solid fa-table"></i> Raw Results</h3>
            <div class="table-wrap">
                <table class="clay-table">
                    <thead><tr>
        `;
        
        data.result_data.columns.forEach(col => {
            tableHtml += `<th>${col}</th>`;
        });
        
        tableHtml += `</tr></thead><tbody>`;
        
        data.result_data.rows.forEach(row => {
            tableHtml += `<tr>`;
            row.forEach(val => {
                tableHtml += `<td>${val}</td>`;
            });
            tableHtml += `</tr>`;
        });
        
        tableHtml += `</tbody></table></div>`;
        tableCard.innerHTML = tableHtml;
        resultsContent.appendChild(tableCard);
    }
}
