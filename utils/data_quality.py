"""
data_quality.py - Data Quality Assessment Module
==================================================

Analyzes the uploaded dataset for quality issues:
- Completeness (missing values)
- Duplicate rows
- Outliers (using IQR method)
- Class imbalance in categorical columns

Returns a structured quality report with an overall score (0-100).
"""

import pandas as pd
import numpy as np
from config import OUTLIER_IQR_MULTIPLIER, IMBALANCE_UPPER, IMBALANCE_LOWER


def assess_quality(df):
    """
    Run a full data quality assessment on the DataFrame.
    
    Args:
        df: pandas DataFrame to assess
    
    Returns:
        dict with keys:
            'overall_score': float (0-100),
            'row_count': int,
            'column_count': int,
            'completeness': dict (per-column and overall),
            'duplicates': dict,
            'outliers': dict (per numeric column),
            'imbalance': list of warnings,
            'column_info': list of dicts with column metadata
    """
    report = {
        'overall_score': 100.0,
        'row_count': len(df),
        'column_count': len(df.columns),
        'completeness': _check_completeness(df),
        'duplicates': _check_duplicates(df),
        'outliers': _detect_outliers(df),
        'imbalance': _check_imbalance(df),
        'column_info': _get_column_info(df)
    }

    # Calculate overall score as weighted average of sub-scores
    scores = []
    
    # Completeness contributes 40% of the score
    completeness_score = report['completeness']['overall_pct']
    scores.append(completeness_score * 0.4)

    # Duplicate-free contributes 20%
    dup_pct = report['duplicates']['duplicate_pct']
    dup_score = max(0, 100 - dup_pct * 5)  # Penalize heavily for duplicates
    scores.append(dup_score * 0.2)

    # Low outlier ratio contributes 20%
    if report['outliers']['total_outlier_count'] > 0:
        outlier_ratio = report['outliers']['total_outlier_count'] / (len(df) * len(df.select_dtypes(include=[np.number]).columns) + 1)
        outlier_score = max(0, 100 - outlier_ratio * 200)
    else:
        outlier_score = 100
    scores.append(outlier_score * 0.2)

    # No imbalance contributes 20%
    imbalance_count = len(report['imbalance'])
    imbalance_score = max(0, 100 - imbalance_count * 20)
    scores.append(imbalance_score * 0.2)

    report['overall_score'] = round(sum(scores), 1)

    return report


def _check_completeness(df):
    """
    Check for missing values across all columns.
    
    Returns:
        dict with 'overall_pct' (float) and 'per_column' (list of dicts)
    """
    total_cells = df.size
    non_null_cells = df.count().sum()
    overall_pct = round((non_null_cells / total_cells) * 100, 1) if total_cells > 0 else 0

    per_column = []
    for col in df.columns:
        col_total = len(df)
        col_non_null = df[col].count()
        col_pct = round((col_non_null / col_total) * 100, 1) if col_total > 0 else 0
        missing_count = col_total - col_non_null
        per_column.append({
            'column': col,
            'completeness_pct': col_pct,
            'missing_count': int(missing_count)
        })

    return {
        'overall_pct': overall_pct,
        'per_column': per_column
    }


def _check_duplicates(df):
    """
    Count exact duplicate rows.
    
    Returns:
        dict with 'duplicate_count' (int) and 'duplicate_pct' (float)
    """
    dup_count = int(df.duplicated().sum())
    dup_pct = round((dup_count / len(df)) * 100, 1) if len(df) > 0 else 0

    return {
        'duplicate_count': dup_count,
        'duplicate_pct': dup_pct
    }


def _detect_outliers(df):
    """
    Detect outliers in numeric columns using the IQR method.
    
    A value is considered an outlier if it falls below Q1 - 1.5*IQR
    or above Q3 + 1.5*IQR.
    
    Returns:
        dict with 'per_column' (list of dicts) and 'total_outlier_count' (int)
    """
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    per_column = []
    total = 0

    for col in numeric_cols:
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        lower = q1 - OUTLIER_IQR_MULTIPLIER * iqr
        upper = q3 + OUTLIER_IQR_MULTIPLIER * iqr
        
        outlier_mask = (df[col] < lower) | (df[col] > upper)
        count = int(outlier_mask.sum())
        total += count

        if count > 0:
            per_column.append({
                'column': col,
                'outlier_count': count,
                'outlier_pct': round((count / len(df)) * 100, 1),
                'lower_bound': round(float(lower), 2),
                'upper_bound': round(float(upper), 2)
            })

    return {
        'per_column': per_column,
        'total_outlier_count': total
    }


def _check_imbalance(df):
    """
    Check for class imbalance in categorical columns.
    
    A column is flagged if any single value represents more than 80%
    or less than 5% of all rows (configurable via config.py).
    
    Returns:
        list of warning dicts with 'column', 'value', 'frequency_pct', 'type'
    """
    warnings = []
    cat_cols = df.select_dtypes(include=['object']).columns

    for col in cat_cols:
        value_counts = df[col].value_counts(normalize=True)
        
        # Only check columns with reasonable cardinality
        if len(value_counts) > 20 or len(value_counts) < 2:
            continue

        for value, freq in value_counts.items():
            if freq > IMBALANCE_UPPER:
                warnings.append({
                    'column': col,
                    'value': str(value),
                    'frequency_pct': round(freq * 100, 1),
                    'type': 'dominant'
                })
            elif freq < IMBALANCE_LOWER:
                warnings.append({
                    'column': col,
                    'value': str(value),
                    'frequency_pct': round(freq * 100, 1),
                    'type': 'rare'
                })

    return warnings


def _get_column_info(df):
    """
    Get metadata about each column: name, inferred type, sample values.
    
    Returns:
        list of dicts with 'name', 'dtype', 'type_label', 'non_null',
        'unique_count', 'sample_values'
    """
    info = []
    for col in df.columns:
        dtype = str(df[col].dtype)
        
        # Human-readable type labels
        if 'int' in dtype or 'float' in dtype:
            type_label = 'Numeric'
        elif 'datetime' in dtype:
            type_label = 'Date/Time'
        elif 'bool' in dtype:
            type_label = 'Boolean'
        else:
            # Check if it looks like a date
            try:
                pd.to_datetime(df[col].dropna().head(5), infer_datetime_format=True)
                type_label = 'Date (text)'
            except (ValueError, TypeError):
                if df[col].nunique() < 20:
                    type_label = 'Categorical'
                else:
                    type_label = 'Text'

        sample_vals = df[col].dropna().head(3).tolist()
        sample_vals = [str(v) for v in sample_vals]

        info.append({
            'name': col,
            'dtype': dtype,
            'type_label': type_label,
            'non_null': int(df[col].count()),
            'unique_count': int(df[col].nunique()),
            'sample_values': sample_vals
        })

    return info
