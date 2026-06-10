# ai_engine/trend_engine.py
from collections import defaultdict

# Tests where a higher value = better health outcome
_GOOD_WHEN_HIGH = frozenset([
    'Hemoglobin', 'HDL Cholesterol', 'Vitamin D', 'Vitamin B12',
    'eGFR', 'Albumin', 'Iron', 'Ferritin', 'Folate',
    'Transferrin Saturation', 'RBC Count', 'Platelet Count',
])

# Tests where a lower value = better health outcome
_GOOD_WHEN_LOW = frozenset([
    'Fasting Glucose', 'PP Glucose', 'Random Glucose', 'HbA1c',
    'Creatinine', 'ALT', 'AST', 'ALP', 'GGT',
    'Total Cholesterol', 'LDL Cholesterol', 'Triglycerides', 'VLDL',
    'Urea', 'BUN', 'Uric Acid', 'TSH', 'CRP', 'hs-CRP',
    'Bilirubin Total', 'ESR',
])

# Key tests to track for trend analysis
KEY_TESTS = [
    'Hemoglobin', 'RBC Count', 'WBC Count', 'Platelet Count',
    'Fasting Glucose', 'HbA1c', 'PP Glucose',
    'ALT', 'AST', 'ALP', 'Bilirubin Total', 'Albumin',
    'Creatinine', 'eGFR', 'Urea', 'Uric Acid',
    'Total Cholesterol', 'LDL Cholesterol', 'HDL Cholesterol', 'Triglycerides',
    'TSH', 'Free T3', 'Free T4',
    'Vitamin D', 'Vitamin B12', 'Iron', 'Ferritin',
    'Sodium', 'Potassium', 'Calcium',
    'CRP', 'ESR',
]


def analyze_trends(current_values_dict, historical_trends):
    """
    Compare current values with historical data to identify trends.

    Args:
        current_values_dict (dict): {test_name: {'value': float, 'status': str, ...}}
            — typically built from normalize_values() output
        historical_trends (list[dict]): Records from the Trend DB table
            Each item: {'test_name': str, 'value': float, 'report_date': date/str}

    Returns:
        dict: {test_name: {current, previous_avg, change_pct, label, direction, status}}
    """
    # Group historical values by test name
    history_by_test = defaultdict(list)
    for item in historical_trends:
        name  = item.get('test_name')
        value = item.get('value')
        if name and value is not None:
            try:
                history_by_test[name].append(float(value))
            except (ValueError, TypeError):
                pass

    trends = {}

    for test in KEY_TESTS:
        current_entry = current_values_dict.get(test)
        if current_entry is None:
            continue

        try:
            current = float(current_entry.get('value', 0))
        except (ValueError, TypeError):
            continue

        history = history_by_test.get(test, [])
        if not history:
            # No historical data — still record current value for display
            trends[test] = {
                'current':      current,
                'previous_avg': None,
                'change_pct':   0.0,
                'label':        'No History',
                'direction':    'stable',
                'status':       current_entry.get('status', 'normal'),
            }
            continue

        avg_prev   = sum(history) / len(history)
        change_pct = ((current - avg_prev) / avg_prev * 100) if avg_prev else 0.0

        # Determine trend label
        if abs(change_pct) < 5:
            label = 'Stable'
        elif test in _GOOD_WHEN_HIGH:
            label = 'Improving' if change_pct > 0 else 'Worsening'
        elif test in _GOOD_WHEN_LOW:
            label = 'Improving' if change_pct < 0 else 'Worsening'
        else:
            label = 'Changed'

        trends[test] = {
            'current':      current,
            'previous_avg': round(avg_prev, 2),
            'change_pct':   round(change_pct, 1),
            'label':        label,
            'direction':    'up' if change_pct > 0 else ('down' if change_pct < 0 else 'stable'),
            'status':       current_entry.get('status', 'normal'),
        }

    return trends


def build_trend_summary(trends):
    """
    Build a human-readable summary string from trend analysis output.

    Args:
        trends (dict): Output from analyze_trends()

    Returns:
        str: Summary text for display on the report page
    """
    if not trends:
        return "No historical data available for trend comparison. Upload more reports over time to see trends."

    improving  = [t for t, d in trends.items() if d['label'] == 'Improving']
    worsening  = [t for t, d in trends.items() if d['label'] == 'Worsening']
    stable     = [t for t, d in trends.items() if d['label'] == 'Stable']

    parts = []
    if improving:
        parts.append(f"✅ Improving: {', '.join(improving)}")
    if worsening:
        parts.append(f"⚠️ Worsening: {', '.join(worsening)}")
    if stable:
        parts.append(f"➡️ Stable: {', '.join(stable)}")

    return " | ".join(parts) if parts else "All tracked values are stable."