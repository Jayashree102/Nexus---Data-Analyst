/**
 * insights.js - Renders auto-generated insights on the dashboard
 */

document.addEventListener('DOMContentLoaded', async () => {
    const grid = document.getElementById('insights-grid');
    if (!grid) return;

    try {
        const response = await fetch('/api/insights');
        const data = await response.json();
        
        grid.innerHTML = '';

        if (!data.insights || data.insights.length === 0) {
            grid.innerHTML = `
                <div class="insights-loading">
                    <p>No insights found for this dataset. Try uploading a more varied dataset.</p>
                </div>
            `;
            return;
        }

        data.insights.forEach((insight, index) => {
            const cardId = `insight-chart-${index}`;
            const card = document.createElement('div');
            card.className = 'clay-card insight-card';
            
            card.innerHTML = `
                <div class="insight-card-header">
                    <div class="insight-icon-wrap ${insight.insight_type}">
                        <i class="${insight.icon}"></i>
                    </div>
                    <h3>${insight.title}</h3>
                </div>
                <div class="insight-explanation">${insight.explanation}</div>
                <div class="insight-chart-container">
                    <canvas id="${cardId}"></canvas>
                </div>
            `;
            
            grid.appendChild(card);
            
            const ctx = document.getElementById(cardId).getContext('2d');
            new Chart(ctx, insight.chart_config);
        });

    } catch (error) {
        console.error('Error fetching insights:', error);
        grid.innerHTML = `
            <div class="insights-loading">
                <p>An error occurred while loading insights.</p>
            </div>
        `;
    }
});
