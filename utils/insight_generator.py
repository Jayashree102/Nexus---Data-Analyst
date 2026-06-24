"""
insight_generator.py - Proactive Insight Discovery
=====================================================

Runs automatically after a dataset upload to find interesting
patterns without the user needing to ask questions.

Generates 3-5 insights by analyzing:
1. Correlation matrix for notable relationships
2. Trend detection across date columns
3. Category leaders (highest/lowest aggregates)
4. Outlier concentrations
"""

import pandas as pd
import numpy as np
from config import CORRELATION_THRESHOLD


def generate_insights(df):
    """
    Analyze the DataFrame and generate a list of notable insights.
    Called automatically after file upload.
    
    Args:
        df: pandas DataFrame
    
    Returns:
        list of insight dicts, each with:
            'title': str,
            'explanation': str,
            'chart_config': dict (Chart.js),
            'insight_type': str,
            'icon': str (Font Awesome class)
    """
    insights = []

    # 1. Find notable correlations (numeric columns only)
    insights.extend(_find_correlations(df))

    # 2. Detect trends if a date column exists
    insights.extend(_find_trends(df))

    # 3. Find category leaders
    insights.extend(_find_category_leaders(df))

    # 4. Report outlier concentrations
    insights.extend(_find_outlier_insights(df))

    # Limit to 5 most interesting insights
    return insights[:5]


def _find_correlations(df):
    """
    Compute correlation matrix and flag pairs with |r| > threshold.
    """
    insights = []
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    
    # Remove columns that look like IDs
    numeric_cols = [c for c in numeric_cols
                    if 'id' not in c.lower() and len(df[c].unique()) > 5]

    if len(numeric_cols) < 2:
        return insights

    corr_matrix = df[numeric_cols].corr()

    # Find pairs with high correlation (above threshold)
    checked = set()
    for i, col1 in enumerate(numeric_cols):
        for j, col2 in enumerate(numeric_cols):
            if i >= j:
                continue
            pair = tuple(sorted([col1, col2]))
            if pair in checked:
                continue
            checked.add(pair)

            r = corr_matrix.loc[col1, col2]
            if abs(r) > CORRELATION_THRESHOLD:
                direction = 'positive' if r > 0 else 'negative'
                strength = 'strong' if abs(r) > 0.85 else 'moderate'

                # Scatter plot data (sample)
                sample = df[[col1, col2]].dropna()
                if len(sample) > 150:
                    sample = sample.sample(150, random_state=42)

                insights.append({
                    'title': f'{strength.capitalize()} {direction} correlation found',
                    'explanation': (
                        f"'{col1}' and '{col2}' show a {strength} {direction} "
                        f"correlation (r = {r:.3f}). "
                        f"{'As one increases, the other tends to increase too.' if r > 0 else 'As one increases, the other tends to decrease.'}"
                    ),
                    'chart_config': {
                        'type': 'scatter',
                        'data': {
                            'datasets': [{
                                'label': f'{col1} vs {col2}',
                                'data': [
                                    {'x': round(float(x), 2), 'y': round(float(y), 2)}
                                    for x, y in zip(sample[col1], sample[col2])
                                ],
                                'backgroundColor': 'rgba(167, 139, 250, 0.5)',
                                'pointRadius': 4
                            }]
                        },
                        'options': {
                            'responsive': True,
                            'maintainAspectRatio': False,
                            'plugins': {
                                'title': {'display': True, 'text': f'{col1} vs {col2} (r={r:.3f})',
                                         'font': {'family': 'Nunito'}},
                                'legend': {'display': False}
                            },
                            'scales': {
                                'x': {'title': {'display': True, 'text': col1, 'font': {'family': 'Nunito'}},
                                       'grid': {'color': 'rgba(0,0,0,0.05)'}},
                                'y': {'title': {'display': True, 'text': col2, 'font': {'family': 'Nunito'}},
                                       'grid': {'color': 'rgba(0,0,0,0.05)'}}
                            }
                        }
                    },
                    'insight_type': 'correlation',
                    'icon': 'fa-solid fa-arrows-left-right'
                })

    return insights


def _find_trends(df):
    """
    Detect overall trends in numeric columns if a date column exists.
    """
    insights = []

    # Find date columns
    date_cols = []
    for col in df.columns:
        if df[col].dtype == 'datetime64[ns]':
            date_cols.append(col)
        elif df[col].dtype == 'object':
            try:
                pd.to_datetime(df[col].dropna().head(20), infer_datetime_format=True)
                date_cols.append(col)
            except (ValueError, TypeError):
                pass

    if not date_cols:
        return insights

    date_col = date_cols[0]
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_cols = [c for c in numeric_cols
                    if 'id' not in c.lower() and len(df[c].unique()) > 5]

    if not numeric_cols:
        return insights

    # Analyze trend for the most "interesting" numeric column (highest variance)
    target = max(numeric_cols, key=lambda c: df[c].std() if df[c].std() > 0 else 0)

    df_copy = df.copy()
    df_copy[date_col] = pd.to_datetime(df_copy[date_col])
    df_copy = df_copy.set_index(date_col)
    monthly = df_copy[target].resample('ME').mean().dropna()

    if len(monthly) < 3:
        return insights

    labels = [d.strftime('%Y-%m') for d in monthly.index]
    values = monthly.tolist()

    # Simple trend: compare first third to last third
    third = len(values) // 3
    if third > 0:
        first_avg = np.mean(values[:third])
        last_avg = np.mean(values[-third:])
        
        if first_avg > 0:
            change_pct = ((last_avg - first_avg) / first_avg) * 100
        else:
            change_pct = 0

        if abs(change_pct) > 5:
            direction = 'upward' if change_pct > 0 else 'downward'
            insights.append({
                'title': f'{direction.capitalize()} trend detected in {target}',
                'explanation': (
                    f"The monthly average of '{target}' shows an {direction} trend "
                    f"with a {abs(change_pct):.1f}% change from the first period "
                    f"to the most recent period."
                ),
                'chart_config': {
                    'type': 'line',
                    'data': {
                        'labels': labels,
                        'datasets': [{
                            'label': f'Monthly avg {target}',
                            'data': [round(v, 2) for v in values],
                            'borderColor': '#81B29A',
                            'backgroundColor': 'rgba(129, 178, 154, 0.12)',
                            'borderWidth': 3,
                            'tension': 0.4,
                            'fill': True,
                            'pointBackgroundColor': '#81B29A',
                            'pointRadius': 4
                        }]
                    },
                    'options': {
                        'responsive': True,
                        'maintainAspectRatio': False,
                        'plugins': {
                            'title': {'display': True,
                                     'text': f'{target} trend over time',
                                     'font': {'family': 'Nunito'}},
                            'legend': {'display': False}
                        },
                        'scales': {
                            'x': {'grid': {'color': 'rgba(0,0,0,0.05)'},
                                   'ticks': {'font': {'family': 'Nunito'}}},
                            'y': {'grid': {'color': 'rgba(0,0,0,0.05)'},
                                   'ticks': {'font': {'family': 'Nunito'}}}
                        }
                    }
                },
                'insight_type': 'trend',
                'icon': 'fa-solid fa-chart-line'
            })

    return insights


def _find_category_leaders(df):
    """
    Find which category has the highest aggregate for key numeric columns.
    """
    insights = []
    cat_cols = df.select_dtypes(include=['object']).columns.tolist()
    cat_cols = [c for c in cat_cols
                if 2 < df[c].nunique() <= 15 and 'id' not in c.lower()
                and 'name' not in c.lower()]

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_cols = [c for c in numeric_cols if 'id' not in c.lower()]

    if not cat_cols or not numeric_cols:
        return insights

    # Use first interesting categorical and numeric columns
    cat = cat_cols[0]
    # Pick the numeric column most likely to be revenue/sales
    target = None
    for buzz in ['sales', 'revenue', 'amount', 'total', 'profit', 'price']:
        for nc in numeric_cols:
            if buzz in nc.lower():
                target = nc
                break
        if target:
            break
    if target is None:
        target = numeric_cols[0]

    grouped = df.groupby(cat)[target].sum().sort_values(ascending=False)
    labels = [str(x) for x in grouped.index.tolist()]
    values = grouped.tolist()

    top_label = labels[0]
    top_value = values[0]
    total = sum(values)
    top_pct = (top_value / total * 100) if total > 0 else 0

    insights.append({
        'title': f'{top_label} leads in {target}',
        'explanation': (
            f"Among all {cat} categories, '{top_label}' has the highest total "
            f"'{target}' at {top_value:,.2f} ({top_pct:.1f}% of total). "
            f"The lowest is '{labels[-1]}' at {values[-1]:,.2f}."
        ),
        'chart_config': {
            'type': 'bar',
            'data': {
                'labels': labels,
                'datasets': [{
                    'label': f'Total {target}',
                    'data': [round(v, 2) for v in values],
                    'backgroundColor': [
                        '#F4A261', '#A78BFA', '#81B29A', '#F2CC8F',
                        '#E07A5F', '#8ECAE6', '#DDB892', '#B5838D'
                    ][:len(labels)],
                    'borderRadius': 12,
                    'borderWidth': 0
                }]
            },
            'options': {
                'responsive': True,
                'maintainAspectRatio': False,
                'plugins': {
                    'title': {'display': True,
                             'text': f'Total {target} by {cat}',
                             'font': {'family': 'Nunito'}},
                    'legend': {'display': False}
                },
                'scales': {
                    'x': {'grid': {'color': 'rgba(0,0,0,0.05)'},
                           'ticks': {'font': {'family': 'Nunito'}}},
                    'y': {'grid': {'color': 'rgba(0,0,0,0.05)'},
                           'ticks': {'font': {'family': 'Nunito'}}}
                }
            }
        },
        'insight_type': 'category',
        'icon': 'fa-solid fa-ranking-star'
    })

    return insights


def _find_outlier_insights(df):
    """
    Report which columns have the most outliers.
    """
    insights = []
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_cols = [c for c in numeric_cols if 'id' not in c.lower()]

    outlier_info = []
    for col in numeric_cols:
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        count = int(((df[col] < lower) | (df[col] > upper)).sum())
        if count > 0:
            outlier_info.append({
                'column': col,
                'count': count,
                'pct': round(count / len(df) * 100, 1)
            })

    if outlier_info:
        outlier_info.sort(key=lambda x: x['count'], reverse=True)
        top_outlier = outlier_info[0]

        labels = [o['column'] for o in outlier_info[:6]]
        values = [o['count'] for o in outlier_info[:6]]

        insights.append({
            'title': f"Outliers detected in {len(outlier_info)} columns",
            'explanation': (
                f"'{top_outlier['column']}' has the most outliers with "
                f"{top_outlier['count']} values ({top_outlier['pct']}%) "
                f"falling outside the normal range (IQR method)."
            ),
            'chart_config': {
                'type': 'bar',
                'data': {
                    'labels': labels,
                    'datasets': [{
                        'label': 'Outlier count',
                        'data': values,
                        'backgroundColor': '#E07A5F',
                        'borderRadius': 12,
                        'borderWidth': 0
                    }]
                },
                'options': {
                    'indexAxis': 'y',
                    'responsive': True,
                    'maintainAspectRatio': False,
                    'plugins': {
                        'title': {'display': True,
                                 'text': 'Outlier counts by column',
                                 'font': {'family': 'Nunito'}},
                        'legend': {'display': False}
                    },
                    'scales': {
                        'x': {'grid': {'color': 'rgba(0,0,0,0.05)'},
                               'ticks': {'font': {'family': 'Nunito'}}},
                        'y': {'grid': {'display': False},
                               'ticks': {'font': {'family': 'Nunito'}}}
                    }
                }
            },
            'insight_type': 'outlier',
            'icon': 'fa-solid fa-triangle-exclamation'
        })

    return insights
