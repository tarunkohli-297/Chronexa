# ai_engine/risk_engine.py

def calculate_risk(normalized_values, conditions):
    """
    Calculate overall risk level from abnormal values and detected conditions.

    Args:
        normalized_values (list[dict]): Output from normalize_values()
        conditions (list[dict]):        Output from detect_diseases()

    Returns:
        str: 'Low' | 'Moderate' | 'High'
    """
    critical_count  = sum(1 for v in normalized_values if v.get('status') == 'critical')
    high_count      = sum(1 for v in normalized_values if v.get('status') == 'high')
    low_count       = sum(1 for v in normalized_values if v.get('status') == 'low')
    total_abnormal  = critical_count + high_count + low_count

    condition_risks = [c.get('risk', 'Low') for c in conditions]
    has_high        = 'High'     in condition_risks or critical_count > 0
    has_moderate    = 'Moderate' in condition_risks or high_count >= 2 or low_count >= 2

    # Critical value or any High-risk condition → High overall risk
    if has_high or critical_count > 0:
        return 'High'

    # 2+ moderate conditions, or 3+ abnormal values → Moderate
    if has_moderate or total_abnormal >= 3 or len(conditions) >= 2:
        return 'Moderate'

    return 'Low'