"""
sanity_checks.py - Statistical Sanity Checks
===============================================

Runs validation checks on query results before showing them to the user.
Implements the "Socratic correction" feature:

1. Sample size check: warns if the subset being analyzed has fewer than 30 rows
2. Simpson's paradox check: detects if an overall trend reverses within subgroups

These checks help prevent misleading conclusions from small or stratified data.
"""

import pandas as pd
import numpy as np
from config import MIN_SAMPLE_SIZE


def run_sanity_checks(df, parsed_query, result_data):
    """
    Run all sanity checks and return a list of warnings.
    
    Args:
        df: The DataFrame being analyzed
        parsed_query: The parsed query dict
        result_data: The computed result dict
    
    Returns:
        list of warning dicts:
        [{
            'type': 'sample_size' | 'simpsons_paradox',
            'severity': 'warning' | 'caution',
            'message': str,
            'suggestion': str,
            'subgroup_data': dict or None (for Simpson's paradox breakdown)
        }]
    """
    warnings = []

    # Check 1: Sample size
    sample_warning = check_sample_size(df, parsed_query)
    if sample_warning:
        warnings.append(sample_warning)

    # Check 2: Simpson's paradox
    simpsons_warning = check_simpsons_paradox(df, parsed_query)
    if simpsons_warning:
        warnings.append(simpsons_warning)

    return warnings


def check_sample_size(df, parsed_query):
    """
    Check if the analyzed subset is too small for reliable results.
    
    If a filter is applied and the resulting subset has fewer than
    MIN_SAMPLE_SIZE (default: 30) rows, generate a warning.
    
    Args:
        df: DataFrame
        parsed_query: Parsed query dict
    
    Returns:
        Warning dict or None
    """
    # Determine the effective dataset size
    filter_cond = parsed_query.get('filter_condition')
    group_col = parsed_query.get('group_by_column')

    if filter_cond:
        col = filter_cond['column']
        val = filter_cond['value']
        subset = df[df[col] == val]
        if len(subset) < MIN_SAMPLE_SIZE:
            return {
                'type': 'sample_size',
                'severity': 'warning',
                'message': (
                    f"Small sample size: Only {len(subset)} rows match "
                    f"the filter '{col} = {val}'. Results based on fewer "
                    f"than {MIN_SAMPLE_SIZE} data points may not be reliable."
                ),
                'suggestion': (
                    'Consider analyzing the full dataset or a larger subset '
                    'for more statistically reliable results.'
                ),
                'subgroup_data': None
            }

    if group_col and group_col in df.columns:
        # Check each group's size
        group_sizes = df.groupby(group_col).size()
        small_groups = group_sizes[group_sizes < MIN_SAMPLE_SIZE]
        
        if len(small_groups) > 0:
            group_list = ', '.join([f"'{g}' ({s} rows)"
                                    for g, s in small_groups.items()])
            return {
                'type': 'sample_size',
                'severity': 'warning',
                'message': (
                    f"Some groups have small sample sizes: {group_list}. "
                    f"Groups with fewer than {MIN_SAMPLE_SIZE} rows may "
                    f"produce unreliable averages or aggregations."
                ),
                'suggestion': (
                    'Consider grouping at a higher level or filtering '
                    'to focus on groups with sufficient data.'
                ),
                'subgroup_data': None
            }

    return None


def check_simpsons_paradox(df, parsed_query):
    """
    Check for Simpson's paradox: when an overall trend or relationship
    reverses within individual subgroups.
    
    This is a simplified check: for aggregation/comparison queries,
    we see if the ranking of the top group changes when we control
    for a major confounding variable.
    
    Example: If Product A has higher overall sales than Product B,
    but Product B outsells Product A in every individual region,
    that is Simpson's paradox.
    
    Args:
        df: DataFrame
        parsed_query: Parsed query dict
    
    Returns:
        Warning dict or None
    """
    target = parsed_query.get('target_column')
    group = parsed_query.get('group_by_column')
    intent = parsed_query.get('intent')
    agg_func = parsed_query.get('agg_func', 'mean')

    if not target or not group or intent not in ['aggregation', 'comparison', 'top_n']:
        return None

    if target not in df.columns or group not in df.columns:
        return None

    # Find a potential confounding (subgroup) variable:
    # another categorical column with 2-8 unique values
    cat_cols = df.select_dtypes(include=['object']).columns.tolist()
    confounders = [
        c for c in cat_cols
        if c != group and 2 <= df[c].nunique() <= 8
        and 'id' not in c.lower() and 'name' not in c.lower()
    ]

    if not confounders:
        return None

    # Use the first suitable confounder
    subgroup_col = confounders[0]

    # Overall ranking
    try:
        overall = df.groupby(group)[target].agg(agg_func).sort_values(ascending=False)
        if len(overall) < 2:
            return None
        overall_leader = overall.index[0]
    except (KeyError, TypeError):
        return None

    # Check ranking within each subgroup
    reversals = 0
    subgroup_data = {}
    
    for sub_val in df[subgroup_col].unique():
        sub_df = df[df[subgroup_col] == sub_val]
        if len(sub_df) < 5:
            continue
        
        sub_grouped = sub_df.groupby(group)[target].agg(agg_func).sort_values(ascending=False)
        if len(sub_grouped) < 2:
            continue
        
        sub_leader = sub_grouped.index[0]
        subgroup_data[str(sub_val)] = {
            'leader': str(sub_leader),
            'value': round(float(sub_grouped.iloc[0]), 2)
        }
        
        if sub_leader != overall_leader:
            reversals += 1

    # If a majority of subgroups show a different leader, flag it
    total_subgroups = len(subgroup_data)
    if total_subgroups >= 2 and reversals >= total_subgroups * 0.5:
        return {
            'type': 'simpsons_paradox',
            'severity': 'caution',
            'message': (
                f"Potential Simpson's Paradox detected: While '{overall_leader}' "
                f"leads overall in {agg_func} of '{target}' grouped by '{group}', "
                f"this ranking reverses in {reversals} out of {total_subgroups} "
                f"subgroups when controlled for '{subgroup_col}'. "
                f"The overall trend may be misleading."
            ),
            'suggestion': (
                f"Try breaking down the analysis by '{subgroup_col}' "
                f"to see the full picture. Click 'Show subgroup breakdown' "
                f"to see the details."
            ),
            'subgroup_data': subgroup_data
        }

    return None
