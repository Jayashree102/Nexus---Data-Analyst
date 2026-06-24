"""
app.py - Main Flask Application Entry Point
=============================================

AI Data Analyst: A tool that lets users upload datasets and ask
questions in plain English, getting back real computed answers,
charts, and explanations.

Routes:
  Page routes (serve HTML via Jinja2):
    /          - Landing page
    /upload    - Upload & preview page
    /analyze   - Analysis workspace (chat + charts)
    /insights  - Auto-generated insights dashboard
    /history   - Audit trail timeline
    /settings  - User preferences

  API routes (JSON, called by frontend JS):
    POST /api/upload         - Handle file upload
    POST /api/load-sample    - Load bundled sample CSV
    POST /api/ask            - Process a natural-language question
    GET  /api/insights       - Get auto-generated insights
    GET  /api/history        - Get query history
    POST /api/settings       - Update settings
    GET  /api/dataset-info   - Get current dataset metadata
"""

import os
import uuid
import json
import pandas as pd
from flask import (Flask, render_template, request, jsonify,
                   session, redirect, url_for)
from config import (SECRET_KEY, UPLOAD_FOLDER, SAMPLE_DATA_FOLDER,
                    MAX_CONTENT_LENGTH, ALLOWED_EXTENSIONS)
from database import (init_db, insert_history, get_history,
                      get_setting, update_setting)
from utils.nlu_parser import parse_question
from utils.query_executor import execute_query
from utils.data_quality import assess_quality
from utils.insight_generator import generate_insights
from utils.sanity_checks import run_sanity_checks


# -----------------------------------------------------------------------
# Flask app initialization
# -----------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Ensure required directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'instance'), exist_ok=True)

# Initialize the SQLite database
init_db()

# In-memory storage for the current session's DataFrame and metadata
# (In a production app you'd use a more robust approach, but for a
#  single-user academic project this is sufficient.)
_session_data = {}


def _get_session_id():
    """Get or create a unique session ID for the current user."""
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    return session['session_id']


def _get_df():
    """Get the current session's DataFrame, or None if no data is loaded."""
    sid = _get_session_id()
    data = _session_data.get(sid)
    if data and 'df' in data:
        return data['df']
    return None


def _set_df(df, filename='unknown'):
    """Store a DataFrame for the current session."""
    sid = _get_session_id()
    _session_data[sid] = {
        'df': df,
        'filename': filename,
        'quality': None,
        'insights': None
    }


def _allowed_file(filename):
    """Check if the uploaded file has an allowed extension."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# -----------------------------------------------------------------------
# Page routes (HTML pages served via Jinja2 templates)
# -----------------------------------------------------------------------

@app.route('/')
def index():
    """Landing page with pitch and upload CTA."""
    _get_session_id()
    has_data = _get_df() is not None
    return render_template('index.html', has_data=has_data)


@app.route('/upload')
def upload_page():
    """Upload & preview page."""
    _get_session_id()
    return render_template('upload.html')


@app.route('/analyze')
def analyze_page():
    """Analysis workspace with chat and results panels."""
    sid = _get_session_id()
    has_data = _get_df() is not None
    show_code = get_setting(sid, 'show_code')
    return render_template('analyze.html', has_data=has_data,
                           show_code=show_code)


@app.route('/insights')
def insights_page():
    """Auto-generated insights dashboard."""
    _get_session_id()
    has_data = _get_df() is not None
    return render_template('insights.html', has_data=has_data)


@app.route('/history')
def history_page():
    """History / audit trail page."""
    _get_session_id()
    return render_template('history.html')


@app.route('/settings')
def settings_page():
    """Settings page."""
    sid = _get_session_id()
    show_code = get_setting(sid, 'show_code')
    return render_template('settings.html', show_code=show_code)


# -----------------------------------------------------------------------
# API routes (JSON endpoints called by frontend JavaScript)
# -----------------------------------------------------------------------

@app.route('/api/upload', methods=['POST'])
def api_upload():
    """
    Handle file upload. Accepts CSV or Excel files.
    After loading, runs data quality assessment and insight generation.
    
    Returns JSON with dataset info and quality report.
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not _allowed_file(file.filename):
        return jsonify({'error': 'File type not supported. Please upload a CSV or Excel file.'}), 400

    try:
        # Read the file into a DataFrame
        filename = file.filename
        ext = filename.rsplit('.', 1)[1].lower()

        if ext == 'csv':
            df = pd.read_csv(file)
        else:  # xlsx or xls
            df = pd.read_excel(file)

        # Save a copy to the uploads folder
        save_path = os.path.join(UPLOAD_FOLDER, filename)
        df.to_csv(save_path, index=False)

        # Store in session
        _set_df(df, filename)
        sid = _get_session_id()

        # Run data quality assessment
        quality = assess_quality(df)
        _session_data[sid]['quality'] = quality

        # Run insight generation
        insights = generate_insights(df)
        _session_data[sid]['insights'] = insights

        return jsonify({
            'success': True,
            'filename': filename,
            'rows': len(df),
            'columns': len(df.columns),
            'quality': quality
        })

    except Exception as e:
        return jsonify({'error': f'Error reading file: {str(e)}'}), 400


@app.route('/api/load-sample', methods=['POST'])
def api_load_sample():
    """
    Load the bundled sample e-commerce CSV.
    Equivalent to uploading the sample file manually.
    """
    sample_path = os.path.join(SAMPLE_DATA_FOLDER, 'ecommerce_sample.csv')

    if not os.path.exists(sample_path):
        return jsonify({'error': 'Sample data file not found.'}), 404

    try:
        df = pd.read_csv(sample_path)
        _set_df(df, 'ecommerce_sample.csv')
        sid = _get_session_id()

        # Run quality assessment
        quality = assess_quality(df)
        _session_data[sid]['quality'] = quality

        # Run insight generation
        insights = generate_insights(df)
        _session_data[sid]['insights'] = insights

        return jsonify({
            'success': True,
            'filename': 'ecommerce_sample.csv',
            'rows': len(df),
            'columns': len(df.columns),
            'quality': quality
        })

    except Exception as e:
        return jsonify({'error': f'Error loading sample data: {str(e)}'}), 500


@app.route('/api/ask', methods=['POST'])
def api_ask():
    """
    Process a natural-language question about the loaded dataset.
    
    Pipeline:
    1. Parse the question using the rule-based NLU (nlu_parser.py)
    2. If ambiguous, return clarification options
    3. Execute the parsed query using pandas (query_executor.py)
    4. Run sanity checks (sanity_checks.py)
    5. Store in history (database.py)
    6. Return results with explanation, chart config, and warnings
    """
    df = _get_df()
    if df is None:
        return jsonify({
            'error': 'No dataset loaded. Please upload a file first.'
        }), 400

    data = request.get_json()
    if not data or 'question' not in data:
        return jsonify({'error': 'No question provided.'}), 400

    question = data['question'].strip()
    if not question:
        return jsonify({'error': 'Question cannot be empty.'}), 400

    # Optional: explicit column override (from ambiguity resolution)
    explicit_column = data.get('explicit_column')
    explicit_column_for = data.get('explicit_column_for')

    sid = _get_session_id()

    try:
        # Step 1: Parse the question
        column_names = df.columns.tolist()
        parsed = parse_question(question, column_names, df)

        # Handle explicit column resolution (user clicked an ambiguity button)
        if explicit_column:
            parsed['ambiguous'] = False
            parsed['ambiguity_options'] = []
            # Assign the explicit column to the appropriate role
            if df[explicit_column].dtype in ['int64', 'float64']:
                parsed['target_column'] = explicit_column
            else:
                parsed['group_by_column'] = explicit_column

        # Step 2: Check for ambiguity
        if parsed['ambiguous']:
            return jsonify({
                'success': True,
                'ambiguous': True,
                'ambiguity_term': parsed['ambiguity_term'],
                'options': parsed['ambiguity_options'],
                'message': (
                    f"The term '{parsed['ambiguity_term']}' could match "
                    f"multiple columns. Which one did you mean?"
                )
            })

        # Step 3: Check for errors
        if parsed.get('error'):
            return jsonify({
                'success': False,
                'error': parsed['error']
            })

        # Step 4: Execute the query
        result = execute_query(parsed, df)

        if not result['success']:
            # Store failed query in history too
            insert_history(sid, question, result['generated_code'],
                           None, None, result['explanation'])
            return jsonify(result)

        # Step 5: Run sanity checks
        warnings = run_sanity_checks(df, parsed, result['result_data'])
        result['warnings'] = [w for w in warnings]

        # Step 6: Store in history
        insert_history(
            sid, question, result['generated_code'],
            result['result_data'], result['chart_config'],
            result['explanation'],
            [w['message'] for w in warnings] if warnings else None
        )

        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'An unexpected error occurred: {str(e)}'
        }), 500


@app.route('/api/insights', methods=['GET'])
def api_insights():
    """Return the auto-generated insights for the current dataset."""
    sid = _get_session_id()
    data = _session_data.get(sid)

    if not data or not data.get('insights'):
        return jsonify({'insights': [], 'message': 'No insights available. Upload a dataset first.'})

    return jsonify({
        'insights': data['insights'],
        'filename': data.get('filename', 'Unknown')
    })


@app.route('/api/history', methods=['GET'])
def api_history():
    """Return the query history for the current session."""
    sid = _get_session_id()
    history = get_history(sid)
    return jsonify({'history': history})


@app.route('/api/settings', methods=['POST'])
def api_settings():
    """Update a user setting."""
    sid = _get_session_id()
    data = request.get_json()

    if not data:
        return jsonify({'error': 'No data provided'}), 400

    if 'show_code' in data:
        value = 1 if data['show_code'] else 0
        update_setting(sid, 'show_code', value)

    return jsonify({'success': True})


@app.route('/api/dataset-info', methods=['GET'])
def api_dataset_info():
    """Return metadata about the currently loaded dataset."""
    sid = _get_session_id()
    df = _get_df()

    if df is None:
        return jsonify({'loaded': False})

    data = _session_data.get(sid, {})
    quality = data.get('quality')

    return jsonify({
        'loaded': True,
        'filename': data.get('filename', 'Unknown'),
        'rows': len(df),
        'columns': len(df.columns),
        'column_names': df.columns.tolist(),
        'quality': quality
    })


# -----------------------------------------------------------------------
# Run the app
# -----------------------------------------------------------------------
import os

if __name__ == '__main__':
    # Use the port assigned by Render, default to 5000 locally
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
