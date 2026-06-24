/**
 * upload.js - Handles file upload and dataset preview logic
 */

document.addEventListener('DOMContentLoaded', () => {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const previewSection = document.getElementById('preview-section');
    const dropZoneCard = document.getElementById('drop-zone-card');
    const loadingCard = document.getElementById('upload-loading');

    // Drag and drop handlers
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        dropZone.addEventListener(eventName, preventDefaults, false);
    });

    function preventDefaults(e) {
        e.preventDefault();
        e.stopPropagation();
    }

    ['dragenter', 'dragover'].forEach(eventName => {
        dropZone.addEventListener(eventName, () => dropZone.classList.add('drag-over'), false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropZone.addEventListener(eventName, () => dropZone.classList.remove('drag-over'), false);
    });

    dropZone.addEventListener('drop', handleDrop, false);

    function handleDrop(e) {
        const dt = e.dataTransfer;
        const files = dt.files;
        handleFiles(files);
    }

    fileInput.addEventListener('change', function() {
        handleFiles(this.files);
    });

    async function handleFiles(files) {
        if (files.length === 0) return;
        
        const file = files[0];
        const formData = new FormData();
        formData.append('file', file);

        // UI state: loading
        dropZoneCard.style.display = 'none';
        loadingCard.style.display = 'block';
        previewSection.style.display = 'none';

        try {
            const response = await fetch('/api/upload', {
                method: 'POST',
                body: formData
            });
            const data = await response.json();

            if (data.success) {
                showPreview(data);
            } else {
                alert(data.error || 'Upload failed');
                resetUI();
            }
        } catch (error) {
            console.error('Error:', error);
            alert('An error occurred during upload.');
            resetUI();
        }
    }

    function resetUI() {
        dropZoneCard.style.display = 'block';
        loadingCard.style.display = 'none';
        previewSection.style.display = 'none';
    }

    window.showPreview = function(data) {
        dropZoneCard.style.display = 'none';
        loadingCard.style.display = 'none';
        previewSection.style.display = 'block';

        // Update file info
        document.getElementById('file-name').textContent = data.filename;
        document.getElementById('file-meta').textContent = `${data.rows.toLocaleString()} rows × ${data.columns} columns`;

        // Update quality cards
        const q = data.quality;
        const score = q.overall_score;
        document.getElementById('quality-score').textContent = score;
        document.getElementById('quality-bar-fill').style.width = score + '%';
        
        document.getElementById('completeness-value').textContent = q.completeness.overall_pct + '%';
        document.getElementById('duplicates-value').textContent = q.duplicates.duplicate_count.toLocaleString();
        document.getElementById('outliers-value').textContent = q.outliers.total_outlier_count.toLocaleString();

        // Render column table
        const tbody = document.getElementById('columns-tbody');
        tbody.innerHTML = '';
        q.column_info.forEach(col => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${col.name}</strong></td>
                <td><span class="tech-badge">${col.type_label}</span></td>
                <td>${col.non_null.toLocaleString()}</td>
                <td>${col.unique_count.toLocaleString()}</td>
                <td><small>${col.sample_values.join(', ')}</small></td>
            `;
            tbody.appendChild(tr);
        });

        // Render warnings
        const warningsList = document.getElementById('warnings-list');
        const warningsCard = document.getElementById('imbalance-warnings');
        warningsList.innerHTML = '';
        
        if (q.imbalance && q.imbalance.length > 0) {
            warningsCard.style.display = 'block';
            q.imbalance.forEach(w => {
                const item = document.createElement('div');
                item.className = 'warning-item';
                item.innerHTML = `
                    <i class="fa-solid fa-circle-exclamation"></i>
                    <span>Column <strong>${w.column}</strong> has a ${w.type} value: <strong>${w.value}</strong> (${w.frequency_pct}% of data)</span>
                `;
                warningsList.appendChild(item);
            });
        } else {
            warningsCard.style.display = 'none';
        }
    };
});
