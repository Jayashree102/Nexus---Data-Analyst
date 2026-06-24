"""
nlu_parser.py - Rule-Based Natural Language Understanding Engine
================================================================

This is the core NLU module of the AI Data Analyst application.
Since no external LLM API is used, all natural language understanding
is done through keyword matching and fuzzy string matching.

How it works (for project report / viva explanation):
-----------------------------------------------------
1. TOKENIZATION: The user's question is lowercased, stripped of punctuation,
   and split into individual words (tokens).

2. INTENT DETECTION: Each token (and some bigrams/trigrams) is compared
   against a predefined keyword-to-intent mapping table. The intent with
   the most keyword matches wins. Supported intents:
     - aggregation (sum, average, count, total)
     - trend (over time, monthly, yearly)
     - comparison (compare, vs, between categories)
     - correlation (relationship between two numeric columns)
     - top_n (top, best, highest, ranking)
     - filter_lookup (where, filter, show specific rows)
     - distribution (spread, histogram, breakdown)

3. COLUMN RESOLUTION: Words from the question are fuzzy-matched against the
   dataset's actual column names using Python's difflib.get_close_matches().
   - If exactly 1 column matches a term -> resolved
   - If 2+ columns match a single term -> ambiguous (user must clarify)
   - If 0 matches -> "column not found" error

4. OUTPUT: A ParsedQuery dictionary containing the detected intent,
   resolved columns, aggregation function, filters, and any ambiguity info.
"""

import re
import difflib
from config import FUZZY_MATCH_CUTOFF, FUZZY_MATCH_MAX


# ---------------------------------------------------------------------------
# Intent keyword mapping
# Keys are intent names, values are lists of trigger words/phrases
# ---------------------------------------------------------------------------
INTENT_KEYWORDS = {
    'aggregation': [
        'sum', 'total', 'average', 'mean', 'avg', 'count',
        'how many', 'how much', 'aggregate', 'add up',
        'minimum', 'min', 'maximum', 'max', 'median'
    ],
    'trend': [
        'trend', 'over time', 'monthly', 'yearly', 'weekly', 'daily',
        'by month', 'by year', 'by week', 'by date', 'by day',
        'time series', 'growth', 'change over', 'progression',
        'over the months', 'over the years', 'over months'
    ],
    'comparison': [
        'compare', 'comparison', 'vs', 'versus', 'against',
        'difference between', 'between', 'per category',
        'by category', 'each category', 'per region', 'by region',
        'across', 'broken down by', 'breakdown by', 'group by',
        'by group', 'grouped by', 'for each', 'per'
    ],
    'correlation': [
        'correlation', 'correlate', 'correlated', 'relationship between',
        'relationship', 'related to', 'related', 'association',
        'r squared', 'r-squared', 'scatter'
    ],
    'top_n': [
        'top', 'best', 'highest', 'lowest', 'worst', 'bottom',
        'ranking', 'rank', 'most', 'least', 'leading', 'largest',
        'smallest', 'biggest', 'greatest', 'fewest'
    ],
    'filter_lookup': [
        'where', 'filter', 'only', 'specific', 'show me',
        'find', 'look up', 'lookup', 'search', 'which',
        'list all', 'get all', 'display'
    ],
    'distribution': [
        'distribution', 'spread', 'histogram', 'frequency',
        'breakdown', 'how is.*distributed', 'proportions',
        'percentages', 'share'
    ]
}

# Aggregation function keyword mapping
AGG_FUNC_KEYWORDS = {
    'sum': ['sum', 'total', 'add up', 'combined', 'altogether'],
    'mean': ['average', 'mean', 'avg', 'typical'],
    'count': ['count', 'how many', 'number of'],
    'median': ['median', 'middle'],
    'min': ['minimum', 'min', 'lowest', 'smallest', 'least'],
    'max': ['maximum', 'max', 'highest', 'largest', 'biggest', 'greatest', 'most']
}

# Directional words for top-N
TOP_DIRECTION_KEYWORDS = {
    'top': ['top', 'best', 'highest', 'most', 'leading', 'largest',
            'biggest', 'greatest'],
    'bottom': ['bottom', 'worst', 'lowest', 'least', 'fewest',
               'smallest']
}


def tokenize(question):
    """
    Tokenize a natural-language question into lowercase words.
    Also generates bigrams and trigrams for multi-word matching.
    
    Args:
        question: Raw question string from the user
    
    Returns:
        tuple: (tokens, bigrams, trigrams) where each is a list of strings
    """
    # Lowercase and remove punctuation (keep alphanumeric and spaces)
    cleaned = re.sub(r'[^\w\s]', ' ', question.lower())
    tokens = cleaned.split()

    # Generate bigrams (two consecutive words)
    bigrams = [f'{tokens[i]} {tokens[i+1]}' for i in range(len(tokens) - 1)]

    # Generate trigrams (three consecutive words)
    trigrams = [f'{tokens[i]} {tokens[i+1]} {tokens[i+2]}'
                for i in range(len(tokens) - 2)]

    return tokens, bigrams, trigrams


def detect_intent(question):
    """
    Detect the user's intent from their question using keyword matching.
    
    Checks tokens, bigrams, and trigrams against the INTENT_KEYWORDS table.
    The intent with the highest number of keyword hits wins.
    If no intent is detected, defaults to 'aggregation' as the safest fallback.
    
    Args:
        question: Raw question string
    
    Returns:
        str: One of 'aggregation', 'trend', 'comparison', 'correlation',
             'top_n', 'filter_lookup', 'distribution'
    """
    tokens, bigrams, trigrams = tokenize(question)
    all_phrases = tokens + bigrams + trigrams

    # Score each intent by how many of its keywords appear in the question
    scores = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if keyword in all_phrases or keyword in question.lower():
                score += 1
        scores[intent] = score

    # Return the highest-scoring intent, or 'aggregation' as default
    if max(scores.values()) == 0:
        return 'aggregation'

    return max(scores, key=scores.get)


def detect_agg_function(question, column_names=[]):
    """
    Detect which aggregation function the user wants.
    Uses word boundaries to avoid matching keywords inside column names.
    
    Args:
        question: Raw question string
        column_names: List of column names to potentially ignore
    
    Returns:
        str: One of 'sum', 'mean', 'count', 'median', 'min', 'max'
    """
    q_lower = question.lower()
    
    # Remove column names from the question before checking agg functions
    # This prevents 'total_sales' from triggering 'sum'
    temp_q = q_lower
    for col in column_names:
        temp_q = temp_q.replace(col.lower().replace('_', ' '), '')
        temp_q = temp_q.replace(col.lower(), '')

    for func, keywords in AGG_FUNC_KEYWORDS.items():
        for kw in keywords:
            # Match with word boundaries
            if re.search(rf'\b{re.escape(kw)}\b', temp_q):
                return func
    
    # Fallback to checking the whole question if nothing found in temp_q
    for func, keywords in AGG_FUNC_KEYWORDS.items():
        for kw in keywords:
            if re.search(rf'\b{re.escape(kw)}\b', q_lower):
                return func

    return 'mean'  # Default aggregation


def detect_top_n(question):
    """
    Extract the N value and direction from a top-N question.
    E.g., "top 5 products" -> (5, 'top')
          "bottom 3 regions" -> (3, 'bottom')
    
    Args:
        question: Raw question string
    
    Returns:
        tuple: (n, direction) where n is an int and direction is 'top' or 'bottom'
    """
    q_lower = question.lower()
    
    # Determine direction
    direction = 'top'
    for kw in TOP_DIRECTION_KEYWORDS['bottom']:
        if kw in q_lower:
            direction = 'bottom'
            break

    # Extract the number N using regex
    # Matches patterns like "top 5", "5 best", "top five"
    number_words = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
        'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
    }

    # Try numeric pattern first
    match = re.search(r'(?:top|bottom|best|worst|highest|lowest)\s+(\d+)', q_lower)
    if match:
        return int(match.group(1)), direction

    # Try number-first pattern: "5 top", "5 best"
    match = re.search(r'(\d+)\s+(?:top|bottom|best|worst|highest|lowest)', q_lower)
    if match:
        return int(match.group(1)), direction

    # Try word-based numbers
    for word, num in number_words.items():
        if word in q_lower:
            return num, direction

    # Default to 5
    return 5, direction


def resolve_columns(question, column_names):
    """
    Fuzzy-match words from the question against actual dataset column names.
    This is the key column resolution step.
    
    Uses difflib.get_close_matches for fuzzy string matching.
    Column names are cleaned (underscores replaced with spaces) before matching.
    
    Args:
        question: Raw question string
        column_names: List of actual column names from the DataFrame
    
    Returns:
        dict with keys:
            'resolved': list of (term, matched_column) tuples
            'ambiguous': list of (term, [possible_columns]) tuples
            'unresolved': list of terms that matched nothing
    """
    tokens, bigrams, _ = tokenize(question)
    
    # Create a mapping from cleaned column name to original column name
    # e.g., "total sales" -> "total_sales"
    clean_to_original = {}
    clean_names = []
    for col in column_names:
        cleaned = col.lower().replace('_', ' ')
        clean_to_original[cleaned] = col
        clean_names.append(cleaned)

    resolved = []
    ambiguous = []
    unresolved = []
    already_matched = set()
    
    # Stopwords to skip during matching (common English words that are
    # not likely to be column names)
    stopwords = {
        'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
        'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
        'would', 'could', 'should', 'may', 'might', 'shall', 'can',
        'of', 'in', 'to', 'for', 'with', 'on', 'at', 'from', 'by',
        'as', 'into', 'about', 'between', 'through', 'during', 'before',
        'after', 'above', 'below', 'up', 'down', 'out', 'off', 'over',
        'under', 'again', 'further', 'then', 'once', 'what', 'which',
        'who', 'whom', 'this', 'that', 'these', 'those', 'am', 'it',
        'its', 'my', 'your', 'his', 'her', 'our', 'their',
        'and', 'but', 'or', 'nor', 'not', 'so', 'yet', 'both',
        'each', 'every', 'all', 'any', 'few', 'more', 'most',
        'other', 'some', 'such', 'no', 'only', 'own', 'same',
        'than', 'too', 'very', 'just', 'because', 'how', 'when',
        'where', 'why', 'show', 'me', 'give', 'tell', 'find',
        'get', 'display', 'list', 'calculate', 'compute',
        'trend', 'time', 'over', 'monthly', 'yearly', 'daily'
    }

    # Also skip intent keywords to avoid spurious matches
    intent_words = set()
    for keywords in INTENT_KEYWORDS.values():
        for kw in keywords:
            intent_words.update(kw.split())
    for keywords in AGG_FUNC_KEYWORDS.values():
        for kw in keywords:
            intent_words.update(kw.split())

    skip_words = stopwords | intent_words

    # Try bigrams first (higher priority, more specific)
    candidates = bigrams + tokens

    for term in candidates:
        if term in skip_words or len(term) <= 2:
            continue
        if term in already_matched:
            continue

        # Check for exact match first
        if term in clean_to_original:
            col = clean_to_original[term]
            if col not in already_matched:
                resolved.append((term, col))
                already_matched.add(col)
                # Also mark the individual tokens of this bigram
                for t in term.split():
                    already_matched.add(t)
                continue

        # Fuzzy match against cleaned column names
        matches = difflib.get_close_matches(
            term, clean_names,
            n=FUZZY_MATCH_MAX, cutoff=FUZZY_MATCH_CUTOFF
        )

        if len(matches) == 0:
            # No match found - could be unresolved
            # But only flag it if it looks like it could be a column reference
            # (skip very common words)
            if term not in skip_words and len(term) > 3:
                # Don't add bigrams that partially matched
                if ' ' not in term:
                    pass  # Single token with no match - might just be a regular word
        elif len(matches) == 1:
            col = clean_to_original[matches[0]]
            if col not in already_matched:
                resolved.append((term, col))
                already_matched.add(col)
                for t in term.split():
                    already_matched.add(t)
        else:
            # Multiple matches - potential ambiguity
            matched_cols = [clean_to_original[m] for m in matches]
            # Filter out already-matched columns
            matched_cols = [c for c in matched_cols if c not in already_matched]
            if len(matched_cols) > 1:
                ambiguous.append((term, matched_cols))
            elif len(matched_cols) == 1:
                resolved.append((term, matched_cols[0]))
                already_matched.add(matched_cols[0])

    return {
        'resolved': resolved,
        'ambiguous': ambiguous,
        'unresolved': unresolved
    }


def detect_filter_value(question, column_names, df=None):
    """
    Detect any filter conditions mentioned in the question.
    E.g., "sales in the North region" -> filter region == 'North'
    
    Args:
        question: Raw question string
        column_names: List of column names
        df: Optional DataFrame to check actual values
    
    Returns:
        dict or None: {'column': col, 'value': val} if a filter is detected
    """
    if df is None:
        return None

    q_lower = question.lower()
    
    # Check categorical columns for value mentions
    for col in column_names:
        if df[col].dtype == 'object':
            unique_vals = df[col].unique()
            for val in unique_vals:
                if str(val).lower() in q_lower:
                    return {'column': col, 'value': val}
    return None


def parse_question(question, column_names, df=None):
    """
    Main entry point: parse a natural-language question into a structured query.
    
    This is the primary function called by the query executor. It orchestrates:
    1. Intent detection
    2. Column resolution (with ambiguity detection)
    3. Aggregation function detection
    4. Top-N extraction
    5. Filter condition detection
    
    Args:
        question: The user's natural-language question
        column_names: List of actual column names from the uploaded DataFrame
        df: Optional DataFrame for value-based filter detection
    
    Returns:
        dict (ParsedQuery):
        {
            "intent": str,
            "agg_func": str,
            "target_column": str or None,
            "group_by_column": str or None,
            "second_column": str or None,  (for correlation)
            "filter_condition": dict or None,
            "top_n": int or None,
            "top_direction": str,  ('top' or 'bottom')
            "ambiguous": bool,
            "ambiguity_options": list,
            "ambiguity_term": str or None,
            "error": str or None,
            "original_question": str
        }
    """
    result = {
        'intent': None,
        'agg_func': 'mean',
        'target_column': None,
        'group_by_column': None,
        'second_column': None,
        'filter_condition': None,
        'top_n': None,
        'top_direction': 'top',
        'ambiguous': False,
        'ambiguity_options': [],
        'ambiguity_term': None,
        'error': None,
        'original_question': question
    }

    # Step 1: Detect intent
    result['intent'] = detect_intent(question)

    # Step 2: Detect aggregation function
    result['agg_func'] = detect_agg_function(question, column_names)

    # Step 3: Resolve columns
    col_resolution = resolve_columns(question, column_names)

    # Step 4: Check for ambiguity
    if col_resolution['ambiguous']:
        term, options = col_resolution['ambiguous'][0]
        result['ambiguous'] = True
        result['ambiguity_options'] = options
        result['ambiguity_term'] = term
        return result

    # Step 5: Assign resolved columns to roles based on intent
    resolved_cols = [col for _, col in col_resolution['resolved']]

    if result['intent'] == 'correlation':
        # Correlation needs exactly 2 numeric columns
        numeric_cols = [c for c in resolved_cols
                        if df is not None and df[c].dtype in ['int64', 'float64']]
        if len(numeric_cols) >= 2:
            result['target_column'] = numeric_cols[0]
            result['second_column'] = numeric_cols[1]
        elif len(numeric_cols) == 1:
            result['target_column'] = numeric_cols[0]
            # Try to find a second numeric column from remaining
            remaining = [c for c in column_names
                         if c != numeric_cols[0] and df[c].dtype in ['int64', 'float64']]
            if remaining:
                result['second_column'] = remaining[0]
        else:
            result['error'] = 'Could not identify two numeric columns for correlation analysis.'
            return result

    elif result['intent'] == 'top_n':
        n, direction = detect_top_n(question)
        result['top_n'] = n
        result['top_direction'] = direction

        # Assign target (numeric) and group (categorical) columns
        _assign_target_and_group(result, resolved_cols, column_names, df)

    elif result['intent'] == 'trend':
        # Need a date column and a numeric column
        date_cols = [c for c in column_names
                     if df is not None and _is_date_column(df, c)]
        
        if not date_cols:
            result['error'] = 'No date/datetime column found in the dataset for trend analysis.'
            return result
        
        result['group_by_column'] = date_cols[0]  # Use first date column

        # Target should be a numeric column
        numeric_resolved = [c for c in resolved_cols
                            if df is not None and df[c].dtype in ['int64', 'float64']]
        if numeric_resolved:
            result['target_column'] = numeric_resolved[0]
        else:
            # Pick the first numeric column
            all_numeric = [c for c in column_names
                           if df is not None and df[c].dtype in ['int64', 'float64']]
            if all_numeric:
                result['target_column'] = all_numeric[0]

    else:
        # aggregation, comparison, filter_lookup, distribution
        _assign_target_and_group(result, resolved_cols, column_names, df)

    # Step 6: Detect filter conditions
    result['filter_condition'] = detect_filter_value(question, column_names, df)

    # Step 7: Validate that we have enough information
    if result['target_column'] is None and result['intent'] != 'filter_lookup':
        # Try to infer a reasonable target column
        if df is not None:
            numeric_cols = [c for c in column_names
                            if df[c].dtype in ['int64', 'float64']]
            if numeric_cols:
                # Pick the first "interesting" numeric column (not IDs)
                for c in numeric_cols:
                    if 'id' not in c.lower():
                        result['target_column'] = c
                        break
                if result['target_column'] is None:
                    result['target_column'] = numeric_cols[0]

    return result


def _assign_target_and_group(result, resolved_cols, column_names, df):
    """
    Helper to assign target_column (numeric) and group_by_column (categorical)
    from the list of resolved columns.
    
    Heuristic:
      - Numeric columns become the target (what to aggregate)
      - Categorical/string columns become the group-by (how to split)
    """
    if df is None:
        if len(resolved_cols) >= 2:
            result['target_column'] = resolved_cols[0]
            result['group_by_column'] = resolved_cols[1]
        elif len(resolved_cols) == 1:
            result['target_column'] = resolved_cols[0]
        return

    numeric_resolved = []
    categorical_resolved = []
    
    for col in resolved_cols:
        if col in df.columns:
            if df[col].dtype in ['int64', 'float64']:
                numeric_resolved.append(col)
            else:
                categorical_resolved.append(col)

    # Assign target (numeric) column
    if numeric_resolved:
        result['target_column'] = numeric_resolved[0]
    
    # Assign group-by (categorical) column
    if categorical_resolved:
        result['group_by_column'] = categorical_resolved[0]
    elif len(numeric_resolved) >= 2:
        result['group_by_column'] = numeric_resolved[1]

    # If we have a group-by but no target, pick the first numeric column
    if result['group_by_column'] and not result['target_column']:
        all_numeric = [c for c in column_names
                       if df[c].dtype in ['int64', 'float64'] and 'id' not in c.lower()]
        if all_numeric:
            result['target_column'] = all_numeric[0]


def _is_date_column(df, col):
    """
    Check whether a column contains date/datetime values.
    Tries to parse the column as datetime if it's not already.
    
    Args:
        df: DataFrame
        col: Column name to check
    
    Returns:
        bool: True if the column contains date values
    """
    if df[col].dtype == 'datetime64[ns]':
        return True
    
    # Try to parse a sample of values as dates
    if df[col].dtype == 'object':
        try:
            sample = df[col].dropna().head(20)
            pd_dates = pd.to_datetime(sample, infer_datetime_format=True)
            if pd_dates is not None and len(pd_dates) > 0:
                return True
        except (ValueError, TypeError):
            pass
    
    return False


# Import pandas here to avoid circular imports at module level
import pandas as pd
