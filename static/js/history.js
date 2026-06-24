/**
 * history.js - Renders the audit trail on the history page
 */

document.addEventListener('DOMContentLoaded', async () => {
    const timeline = document.getElementById('history-timeline');
    const emptyState = document.getElementById('history-empty');
    if (!timeline) return;

    try {
        const response = await fetch('/api/history');
        const data = await response.json();
        
        timeline.innerHTML = '';

        if (!data.history || data.history.length === 0) {
            timeline.style.display = 'none';
            emptyState.style.display = 'block';
            return;
        }

        data.history.forEach(entry => {
            const card = document.createElement('div');
            card.className = 'history-entry';
            
            const date = new Date(entry.timestamp);
            const dateStr = date.toLocaleString();

            card.innerHTML = `
                <div class="history-dot"><i class="fa-solid fa-clock"></i></div>
                <div class="clay-card history-card">
                    <div class="history-timestamp">
                        <i class="fa-solid fa-calendar-day"></i> ${dateStr}
                    </div>
                    <div class="history-question">${entry.question}</div>
                    <div class="history-explanation">${entry.explanation}</div>
                    ${entry.generated_code ? `
                        <div class="history-code">${entry.generated_code}</div>
                    ` : ''}
                </div>
            `;
            
            timeline.appendChild(card);
        });

    } catch (error) {
        console.error('Error fetching history:', error);
        timeline.innerHTML = '<p>Error loading history.</p>';
    }
});
