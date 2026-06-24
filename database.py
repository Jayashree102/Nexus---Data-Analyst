"""
Database module for the AI Data Analyst application.
Handles SQLite setup and provides helper functions for
the history/audit-trail table.
"""

import sqlite3
import os
import json
from datetime import datetime
from config import DATABASE


def get_db_connection():
    """
    Create and return a new SQLite connection.
    Uses Row factory so results are accessible by column name.
    """
    # Ensure the instance directory exists
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Initialize the database schema.
    Creates the history table if it does not already exist.
    
    Schema:
      - id: auto-incrementing primary key
      - session_id: Flask session identifier to group queries by user session
      - question: the user's original natural-language question
      - generated_code: the pandas code that was generated and executed
      - result_json: JSON-serialized result data (table rows, summary stats)
      - chart_config: JSON-serialized Chart.js configuration object
      - explanation: template-generated plain-language explanation
      - warnings: JSON array of any sanity-check warnings
      - timestamp: ISO-format timestamp of when the query was processed
    """
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question TEXT NOT NULL,
            generated_code TEXT,
            result_json TEXT,
            chart_config TEXT,
            explanation TEXT,
            warnings TEXT,
            timestamp TEXT NOT NULL
        )
    ''')
    # Settings table for user preferences
    conn.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL UNIQUE,
            show_code INTEGER DEFAULT 1
        )
    ''')
    conn.commit()
    conn.close()


def insert_history(session_id, question, generated_code, result_json,
                   chart_config, explanation, warnings=None):
    """
    Insert a new entry into the history/audit-trail table.
    
    Args:
        session_id: Current Flask session ID
        question: User's natural-language question
        generated_code: Generated pandas code string
        result_json: Dict/list of result data (will be JSON-serialized)
        chart_config: Dict of Chart.js config (will be JSON-serialized)
        explanation: Template-generated explanation text
        warnings: Optional list of warning strings
    
    Returns:
        The ID of the newly inserted row
    """
    conn = get_db_connection()
    cursor = conn.execute(
        '''INSERT INTO history 
           (session_id, question, generated_code, result_json, 
            chart_config, explanation, warnings, timestamp)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            session_id,
            question,
            generated_code,
            json.dumps(result_json) if result_json else None,
            json.dumps(chart_config) if chart_config else None,
            explanation,
            json.dumps(warnings) if warnings else None,
            datetime.now().isoformat()
        )
    )
    conn.commit()
    row_id = cursor.lastrowid
    conn.close()
    return row_id


def get_history(session_id):
    """
    Retrieve all history entries for a given session, ordered by timestamp.
    
    Args:
        session_id: The Flask session ID to filter by
    
    Returns:
        List of dicts, each representing one history entry
    """
    conn = get_db_connection()
    rows = conn.execute(
        '''SELECT id, question, generated_code, result_json, 
                  chart_config, explanation, warnings, timestamp
           FROM history 
           WHERE session_id = ?
           ORDER BY timestamp DESC''',
        (session_id,)
    ).fetchall()
    conn.close()

    history = []
    for row in rows:
        entry = {
            'id': row['id'],
            'question': row['question'],
            'generated_code': row['generated_code'],
            'result_json': json.loads(row['result_json']) if row['result_json'] else None,
            'chart_config': json.loads(row['chart_config']) if row['chart_config'] else None,
            'explanation': row['explanation'],
            'warnings': json.loads(row['warnings']) if row['warnings'] else None,
            'timestamp': row['timestamp']
        }
        history.append(entry)
    return history


def get_setting(session_id, key):
    """
    Retrieve a setting value for the given session.
    
    Args:
        session_id: Flask session ID
        key: Setting column name (e.g., 'show_code')
    
    Returns:
        The setting value, or the default if not set
    """
    conn = get_db_connection()
    row = conn.execute(
        'SELECT * FROM settings WHERE session_id = ?',
        (session_id,)
    ).fetchone()
    conn.close()

    if row is None:
        # Return defaults
        defaults = {'show_code': 1}
        return defaults.get(key, None)
    return row[key]


def update_setting(session_id, key, value):
    """
    Update (or insert) a setting for the given session.
    Uses INSERT OR REPLACE (upsert) pattern.
    
    Args:
        session_id: Flask session ID
        key: Setting column name
        value: New value for the setting
    """
    conn = get_db_connection()
    # Check if a row exists
    existing = conn.execute(
        'SELECT id FROM settings WHERE session_id = ?',
        (session_id,)
    ).fetchone()

    if existing:
        conn.execute(
            f'UPDATE settings SET {key} = ? WHERE session_id = ?',
            (value, session_id)
        )
    else:
        conn.execute(
            f'INSERT INTO settings (session_id, {key}) VALUES (?, ?)',
            (session_id, value)
        )
    conn.commit()
    conn.close()
