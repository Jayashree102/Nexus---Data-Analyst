"""
query_executor.py - Pandas Code Generator and Executor
========================================================

Takes a ParsedQuery dict from nlu_parser.py and builds the corresponding
pandas code, executes it safely, and returns structured results.

Security note:
  This module NEVER uses eval() or exec() on raw user input.
  Instead, it programmatically constructs pandas method calls based on
  the parsed and validated query structure. The only data it operates on
  is the user's uploaded DataFrame.
"""

import pandas as pd
import numpy as np
from utils.nlu_parser import _is_date_column


def execute_query(parsed_query, df):
    """
    Main entry point: execute a parsed query against the DataFrame.
    
    Routes to the appropriate handler based on the detected intent,
    then returns a standardized result dict.
    
    Args:
        parsed_query: Dict from nlu_parser.parse_question()
        df: The user's uploaded pandas DataFrame
    
    Returns:
        dict:
        {
            'success': bool,
            'result_data': dict (table data with 'columns' and 'rows'),
            'chart_config': dict (Chart.js config),
            'explanation': str (template-generated explanation),
            'generated_code': str (the pandas code that was executed),
            'warnings': list of str,
            'error': str or None
        }
    """
    intent = parsed_query['intent']
    
    # Map intents to handler functions
    handlers = {
        'aggregation': _handle_aggregation,
        'trend': _handle_trend,
        'comparison': _handle_comparison,
        'correlation': _handle_correlation,
        'top_n': _handle_top_n,
        'filter_lookup': _handle_filter,
        'distribution': _handle_distribution,
    }

    handler = handlers.get(intent, _handle_aggregation)
    
    try:
        return handler(parsed_query, df)
    except Exception as e:
        return {
            'success': False,
            'result_data': None,
            'chart_config': None,
            'explanation': f'An error occurred while processing your query: {str(e)}',
            'generated_code': '# Error during execution',
            'warnings': [],
            'error': str(e)
        }


def _apply_filter(df, filter_condition, code_lines):
    """
    Apply a filter condition to the DataFrame if one exists.
    
    Args:
        df: DataFrame to filter
        filter_condition: Dict with 'column' and 'value' keys, or None
        code_lines: List to append generated code to
    
    Returns:
        Filtered DataFrame (or original if no filter)
    """
    if filter_condition:
        col = filter_condition['column']
        val = filter_condition['value']
        code_lines.append(f"df = df[df['{col}'] == '{val}']")
        df = df[df[col] == val].copy()
    return df


def _handle_aggregation(parsed, df):
    """
    Handle aggregation queries: sum, average, count, etc.
    Optionally grouped by a categorical column.
    """
    target = parsed['target_column']
    group = parsed['group_by_column']
    agg_func = parsed['agg_func']
    filter_cond = parsed['filter_condition']

    if target is None:
        return _error_result('Could not determine which column to aggregate.')

    code_lines = []
    
    # Apply filter
    df = _apply_filter(df, filter_cond, code_lines)

    if group:
        # Grouped aggregation
        code_lines.append(f"result = df.groupby('{group}')['{target}'].{agg_func}()")
        code_lines.append("result = result.sort_values(ascending=False)")
        
        grouped = df.groupby(group)[target].agg(agg_func)
        grouped = grouped.sort_values(ascending=False)
        
        labels = [str(x) for x in grouped.index.tolist()]
        values = grouped.tolist()
        
        # Template-based explanation
        func_name = _agg_func_name(agg_func)
        top_label = labels[0] if labels else 'N/A'
        top_value = values[0] if values else 0
        explanation = (
            f"The {func_name} of '{target}' grouped by '{group}' "
            f"shows that '{top_label}' has the highest value at {top_value:,.2f}."
        )
        if len(labels) > 1:
            bottom_label = labels[-1]
            bottom_value = values[-1]
            explanation += (
                f" The lowest is '{bottom_label}' at {bottom_value:,.2f}."
            )

        result_data = {
            'columns': [group, f'{func_name}({target})'],
            'rows': [[l, round(v, 2)] for l, v in zip(labels, values)]
        }

        chart_config = {
            'type': 'bar',
            'data': {
                'labels': labels,
                'datasets': [{
                    'label': f'{func_name} of {target}',
                    'data': [round(v, 2) for v in values],
                    'backgroundColor': _get_pastel_colors(len(labels)),
                    'borderRadius': 12,
                    'borderWidth': 0
                }]
            },
            'options': _default_chart_options(f'{func_name} of {target} by {group}')
        }

    else:
        # Simple aggregation (no grouping)
        code_lines.append(f"result = df['{target}'].{agg_func}()")
        
        value = getattr(df[target], agg_func)()
        func_name = _agg_func_name(agg_func)
        
        explanation = f"The {func_name} of '{target}' across the entire dataset is {value:,.2f}."
        
        result_data = {
            'columns': [f'{func_name}({target})'],
            'rows': [[round(float(value), 2)]]
        }
        
        chart_config = None  # Single value doesn't need a chart

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


def _handle_trend(parsed, df):
    """
    Handle trend-over-time queries.
    Groups by the date column (resampled monthly) and aggregates the target.
    """
    target = parsed['target_column']
    date_col = parsed['group_by_column']
    agg_func = parsed['agg_func']
    filter_cond = parsed['filter_condition']

    if target is None:
        return _error_result('Could not determine which column to analyze for trends.')
    if date_col is None:
        return _error_result('No date column found for trend analysis.')

    code_lines = []
    
    df = _apply_filter(df, filter_cond, code_lines)

    # Convert date column
    code_lines.append(f"df['{date_col}'] = pd.to_datetime(df['{date_col}'])")
    code_lines.append(f"df = df.set_index('{date_col}')")
    code_lines.append(f"result = df['{target}'].resample('ME').{agg_func}()")

    df_copy = df.copy()
    df_copy[date_col] = pd.to_datetime(df_copy[date_col])
    df_copy = df_copy.set_index(date_col)
    trend = df_copy[target].resample('ME').agg(agg_func)
    trend = trend.dropna()

    labels = [d.strftime('%Y-%m') for d in trend.index]
    values = trend.tolist()

    func_name = _agg_func_name(agg_func)

    # Compute trend direction
    if len(values) >= 2:
        first_half = np.mean(values[:len(values)//2])
        second_half = np.mean(values[len(values)//2:])
        if second_half > first_half * 1.05:
            direction = 'an upward'
        elif second_half < first_half * 0.95:
            direction = 'a downward'
        else:
            direction = 'a relatively stable'
    else:
        direction = 'an insufficient data'

    explanation = (
        f"The monthly {func_name} of '{target}' shows {direction} trend "
        f"over the period from {labels[0] if labels else 'N/A'} to {labels[-1] if labels else 'N/A'}."
    )
    if values:
        explanation += f" Peak value: {max(values):,.2f}, lowest: {min(values):,.2f}."

    result_data = {
        'columns': ['Month', f'{func_name}({target})'],
        'rows': [[l, round(v, 2)] for l, v in zip(labels, values)]
    }

    chart_config = {
        'type': 'line',
        'data': {
            'labels': labels,
            'datasets': [{
                'label': f'Monthly {func_name} of {target}',
                'data': [round(v, 2) for v in values],
                'borderColor': '#A78BFA',
                'backgroundColor': 'rgba(167, 139, 250, 0.15)',
                'borderWidth': 3,
                'tension': 0.4,
                'fill': 'origin',
                'pointBackgroundColor': '#A78BFA',
                'pointRadius': 5,
                'pointHoverRadius': 7
            }]
        },
        'options': _default_chart_options(f'{func_name} of {target} over time')
    }
    # Ensure line type is strictly enforced
    chart_config['type'] = 'line'

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


def _handle_comparison(parsed, df):
    """
    Handle comparison queries: compare aggregates across categories.
    Similar to grouped aggregation but framed as a comparison.
    """
    # Comparison is handled the same as grouped aggregation
    return _handle_aggregation(parsed, df)


def _handle_correlation(parsed, df):
    """
    Handle correlation queries between two numeric columns.
    Computes Pearson correlation and generates a scatter plot.
    """
    col1 = parsed['target_column']
    col2 = parsed['second_column']

    if col1 is None or col2 is None:
        return _error_result(
            'Need two numeric columns for correlation analysis. '
            'Please specify two numeric column names in your question.'
        )

    code_lines = [
        f"correlation = df['{col1}'].corr(df['{col2}'])",
        f"# Scatter plot data",
        f"x = df['{col1}'].tolist()",
        f"y = df['{col2}'].tolist()"
    ]

    corr_value = df[col1].corr(df[col2])
    
    # Interpret correlation strength
    abs_corr = abs(corr_value)
    if abs_corr >= 0.8:
        strength = 'strong'
    elif abs_corr >= 0.5:
        strength = 'moderate'
    elif abs_corr >= 0.3:
        strength = 'weak'
    else:
        strength = 'very weak'
    
    direction = 'positive' if corr_value > 0 else 'negative'

    explanation = (
        f"The Pearson correlation between '{col1}' and '{col2}' is "
        f"{corr_value:.4f}, indicating a {strength} {direction} relationship."
    )

    # Sample data for scatter plot (limit to 200 points for rendering)
    sample_df = df[[col1, col2]].dropna()
    if len(sample_df) > 200:
        sample_df = sample_df.sample(200, random_state=42)

    result_data = {
        'columns': [col1, col2, 'Correlation'],
        'rows': [[col1, col2, round(corr_value, 4)]]
    }

    chart_config = {
        'type': 'scatter',
        'data': {
            'datasets': [{
                'label': f'{col1} vs {col2}',
                'data': [
                    {'x': round(float(x), 2), 'y': round(float(y), 2)}
                    for x, y in zip(sample_df[col1], sample_df[col2])
                ],
                'backgroundColor': 'rgba(244, 162, 97, 0.6)',
                'borderColor': '#F4A261',
                'pointRadius': 5,
                'pointHoverRadius': 7
            }]
        },
        'options': _default_chart_options(
            f'Correlation: {col1} vs {col2} (r={corr_value:.3f})',
            x_label=col1, y_label=col2
        )
    }

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


def _handle_top_n(parsed, df):
    """
    Handle top-N ranking queries.
    Groups by a categorical column, aggregates, and returns top/bottom N.
    """
    target = parsed['target_column']
    group = parsed['group_by_column']
    n = parsed['top_n'] or 5
    direction = parsed['top_direction']
    agg_func = parsed['agg_func']
    filter_cond = parsed['filter_condition']

    if target is None:
        return _error_result('Could not determine which column to rank.')

    code_lines = []
    df = _apply_filter(df, filter_cond, code_lines)

    ascending = direction == 'bottom'
    func_name = _agg_func_name(agg_func)

    if group:
        code_lines.append(
            f"result = df.groupby('{group}')['{target}'].{agg_func}()"
        )
        code_lines.append(
            f"result = result.sort_values(ascending={ascending}).head({n})"
        )
        
        grouped = df.groupby(group)[target].agg(agg_func)
        ranked = grouped.sort_values(ascending=ascending).head(n)
    else:
        # If no group column, group by the first categorical column
        cat_cols = [c for c in df.columns if df[c].dtype == 'object' and 'id' not in c.lower() and 'name' not in c.lower()]
        if cat_cols:
            group = cat_cols[0]
            code_lines.append(
                f"result = df.groupby('{group}')['{target}'].{agg_func}()"
            )
            code_lines.append(
                f"result = result.sort_values(ascending={ascending}).head({n})"
            )
            grouped = df.groupby(group)[target].agg(agg_func)
            ranked = grouped.sort_values(ascending=ascending).head(n)
        else:
            return _error_result(
                'Could not determine how to rank the data. '
                'Please specify a category to rank by.'
            )

    labels = [str(x) for x in ranked.index.tolist()]
    values = ranked.tolist()

    dir_word = 'highest' if direction == 'top' else 'lowest'
    explanation = (
        f"The {direction} {n} by {func_name} of '{target}' grouped by '{group}': "
    )
    for i, (l, v) in enumerate(zip(labels, values)):
        explanation += f"{i+1}. {l} ({v:,.2f})"
        if i < len(labels) - 1:
            explanation += ', '
    explanation += '.'

    result_data = {
        'columns': [group, f'{func_name}({target})'],
        'rows': [[l, round(v, 2)] for l, v in zip(labels, values)]
    }

    chart_config = {
        'type': 'bar',
        'data': {
            'labels': labels,
            'datasets': [{
                'label': f'{direction.capitalize()} {n} - {func_name} of {target}',
                'data': [round(v, 2) for v in values],
                'backgroundColor': _get_pastel_colors(len(labels)),
                'borderRadius': 12,
                'borderWidth': 0
            }]
        },
        'options': _default_chart_options(
            f'{direction.capitalize()} {n} {group} by {func_name} of {target}',
            horizontal=True
        )
    }

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


def _handle_filter(parsed, df):
    """
    Handle filter/lookup queries: show rows matching a condition.
    """
    filter_cond = parsed['filter_condition']
    target = parsed['target_column']
    
    code_lines = []

    if filter_cond:
        col = filter_cond['column']
        val = filter_cond['value']
        code_lines.append(f"result = df[df['{col}'] == '{val}']")
        filtered = df[df[col] == val]
    else:
        code_lines.append("result = df")
        filtered = df.copy()

    # Limit to 50 rows for display
    display_df = filtered.head(50)
    
    columns = display_df.columns.tolist()
    rows = display_df.values.tolist()
    # Convert to serializable types
    rows = [[str(v) if not isinstance(v, (int, float)) else v for v in row]
            for row in rows]

    row_count = len(filtered)
    explanation = f"Found {row_count} matching rows."
    if filter_cond:
        explanation = (
            f"Found {row_count} rows where '{filter_cond['column']}' "
            f"is '{filter_cond['value']}'."
        )
    if row_count > 50:
        explanation += f" Showing the first 50 rows."

    result_data = {
        'columns': columns,
        'rows': rows[:50]
    }

    # Optionally create a summary chart
    chart_config = None
    if target and target in filtered.columns and filtered[target].dtype in ['int64', 'float64']:
        stats = {
            'Mean': round(float(filtered[target].mean()), 2),
            'Median': round(float(filtered[target].median()), 2),
            'Min': round(float(filtered[target].min()), 2),
            'Max': round(float(filtered[target].max()), 2)
        }
        chart_config = {
            'type': 'bar',
            'data': {
                'labels': list(stats.keys()),
                'datasets': [{
                    'label': f'Statistics for {target}',
                    'data': list(stats.values()),
                    'backgroundColor': _get_pastel_colors(4),
                    'borderRadius': 12,
                    'borderWidth': 0
                }]
            },
            'options': _default_chart_options(f'Statistics for {target}')
        }

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


def _handle_distribution(parsed, df):
    """
    Handle distribution queries: show distribution/frequency of values.
    """
    target = parsed['target_column']
    filter_cond = parsed['filter_condition']

    if target is None:
        return _error_result('Could not determine which column to analyze.')

    code_lines = []
    df = _apply_filter(df, filter_cond, code_lines)

    if df[target].dtype in ['int64', 'float64']:
        # Numeric column: create histogram bins
        code_lines.append(f"result = df['{target}'].describe()")
        code_lines.append(f"bins = pd.cut(df['{target}'], bins=10).value_counts().sort_index()")

        stats = df[target].describe()
        bins = pd.cut(df[target], bins=10).value_counts().sort_index()
        
        labels = [str(interval) for interval in bins.index]
        values = bins.tolist()

        explanation = (
            f"Distribution of '{target}': "
            f"Mean = {stats['mean']:,.2f}, Std Dev = {stats['std']:,.2f}, "
            f"Min = {stats['min']:,.2f}, Max = {stats['max']:,.2f}."
        )

        chart_config = {
            'type': 'bar',
            'data': {
                'labels': labels,
                'datasets': [{
                    'label': f'Distribution of {target}',
                    'data': values,
                    'backgroundColor': 'rgba(129, 178, 154, 0.7)',
                    'borderRadius': 8,
                    'borderWidth': 0
                }]
            },
            'options': _default_chart_options(f'Distribution of {target}')
        }

        result_data = {
            'columns': ['Bin', 'Count'],
            'rows': [[l, v] for l, v in zip(labels, values)]
        }
    else:
        # Categorical column: value counts
        code_lines.append(f"result = df['{target}'].value_counts()")
        
        counts = df[target].value_counts()
        labels = [str(x) for x in counts.index.tolist()]
        values = counts.tolist()

        explanation = (
            f"Value distribution for '{target}': "
            f"Most common is '{labels[0]}' with {values[0]} occurrences "
            f"({values[0]/sum(values)*100:.1f}% of total)."
        )

        chart_config = {
            'type': 'doughnut',
            'data': {
                'labels': labels,
                'datasets': [{
                    'data': values,
                    'backgroundColor': _get_pastel_colors(len(labels)),
                    'borderWidth': 2,
                    'borderColor': '#F5F0EB'
                }]
            },
            'options': {
                'responsive': True,
                'maintainAspectRatio': False,
                'plugins': {
                    'title': {
                        'display': True,
                        'text': f'Distribution of {target}',
                        'font': {'size': 16, 'family': 'Nunito'}
                    },
                    'legend': {
                        'position': 'bottom',
                        'labels': {'font': {'family': 'Nunito'}}
                    }
                }
            }
        }

        result_data = {
            'columns': [target, 'Count'],
            'rows': [[l, v] for l, v in zip(labels, values)]
        }

    return {
        'success': True,
        'result_data': result_data,
        'chart_config': chart_config,
        'explanation': explanation,
        'generated_code': '\n'.join(code_lines),
        'warnings': [],
        'error': None
    }


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _error_result(message):
    """Create a standardized error result dict."""
    return {
        'success': False,
        'result_data': None,
        'chart_config': None,
        'explanation': message,
        'generated_code': '# Query could not be processed',
        'warnings': [],
        'error': message
    }


def _agg_func_name(func):
    """Convert pandas aggregation function name to human-readable form."""
    names = {
        'sum': 'Total',
        'mean': 'Average',
        'count': 'Count',
        'median': 'Median',
        'min': 'Minimum',
        'max': 'Maximum'
    }
    return names.get(func, func.capitalize())


def _get_pastel_colors(n):
    """
    Return a list of n pastel colors for chart fills.
    Colors match the claymorphism design palette.
    """
    palette = [
        '#F4A261',  # Muted coral/orange
        '#A78BFA',  # Dusty purple
        '#81B29A',  # Sage green
        '#F2CC8F',  # Warm sand
        '#E07A5F',  # Terracotta
        '#8ECAE6',  # Soft blue
        '#DDB892',  # Tan
        '#B5838D',  # Mauve
        '#94D2BD',  # Mint
        '#FFAFCC',  # Pink
        '#BDE0FE',  # Light blue
        '#CDB4DB',  # Lavender
    ]
    # Cycle through palette if n > len(palette)
    return [palette[i % len(palette)] for i in range(n)]


def _default_chart_options(title, horizontal=False, x_label=None, y_label=None):
    """
    Generate default Chart.js options with consistent styling.
    """
    options = {
        'responsive': True,
        'maintainAspectRatio': False,
        'plugins': {
            'title': {
                'display': True,
                'text': title,
                'font': {'size': 16, 'family': 'Nunito', 'weight': '600'},
                'color': '#5A5A5A'
            },
            'legend': {
                'display': True,
                'labels': {
                    'font': {'family': 'Nunito'},
                    'color': '#6B7280'
                }
            }
        },
        'scales': {
            'x': {
                'ticks': {'font': {'family': 'Nunito'}, 'color': '#888'},
                'grid': {'color': 'rgba(0,0,0,0.05)'}
            },
            'y': {
                'ticks': {'font': {'family': 'Nunito'}, 'color': '#888'},
                'grid': {'color': 'rgba(0,0,0,0.05)'}
            }
        }
    }

    if horizontal:
        options['indexAxis'] = 'y'

    if x_label:
        options['scales']['x']['title'] = {
            'display': True, 'text': x_label,
            'font': {'family': 'Nunito'}
        }
    if y_label:
        options['scales']['y']['title'] = {
            'display': True, 'text': y_label,
            'font': {'family': 'Nunito'}
        }

    return options
