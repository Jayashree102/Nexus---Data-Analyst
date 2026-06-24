"""
Configuration module for the AI Data Analyst application.
Defines paths, upload limits, and Flask settings.
"""

import os

# Base directory of the project
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Flask secret key for session management
SECRET_KEY = 'ai-data-analyst-secret-key-2024'

# Upload configuration
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
SAMPLE_DATA_FOLDER = os.path.join(BASE_DIR, 'sample_data')
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB max upload size

# Allowed file extensions for dataset upload
ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls'}

# SQLite database path
DATABASE = os.path.join(BASE_DIR, 'instance', 'analyst.db')

# NLU configuration
FUZZY_MATCH_CUTOFF = 0.55  # Minimum similarity score for column name matching
FUZZY_MATCH_MAX = 3        # Maximum number of fuzzy match results to return

# Data quality thresholds
MIN_SAMPLE_SIZE = 30            # Minimum rows before warning
OUTLIER_IQR_MULTIPLIER = 1.5   # IQR multiplier for outlier detection
IMBALANCE_UPPER = 0.80         # Class frequency above this is "dominant"
IMBALANCE_LOWER = 0.05         # Class frequency below this is "rare"
CORRELATION_THRESHOLD = 0.7    # |r| above this is flagged as notable
