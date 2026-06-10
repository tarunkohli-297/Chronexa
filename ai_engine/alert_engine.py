# ai_engine/alert_engine.py

# Critical thresholds — each test has its own entry (no duplicate keys)
CRITICAL_THRESHOLDS = {
    'Hemoglobin':      [{'low': 7.0,  'msg': '🚨 Critically low Hemoglobin — seek immediate medical attention'}],
    'Platelet Count':  [{'low': 50,   'msg': '🚨 Critically low Platelet Count — high bleeding risk'}],
    'Potassium':       [{'high': 6.0, 'msg': '🚨 Critically high Potassium — cardiac risk, seek urgent care'},
                        {'low': 2.5,  'msg': '🚨 Critically low Potassium — seek immediate medical care'}],
    'Sodium':          [{'high': 160, 'msg': '🚨 Critically high Sodium — seek immediate medical attention'},
                        {'low': 120,  'msg': '🚨 Critically low Sodium — seek immediate medical attention'}],
    'Fasting Glucose': [{'high': 400, 'msg': '🚨 Dangerously high Blood Sugar — seek immediate care'},
                        {'low': 40,   'msg': '🚨 Critically low Blood Sugar — seek immediate care'}],
    'Creatinine':      [{'high': 5.0, 'msg': '🚨 Severely elevated Creatinine — indicates possible kidney failure'}],
    'eGFR':            [{'low': 15,   'msg': '🚨 Severely reduced eGFR — possible kidney failure, seek urgent care'}],
    'WBC Count':       [{'low': 2.0,  'msg': '🚨 Very low WBC — severe infection risk / possible bone marrow issue'},
                        {'high': 30,  'msg': '🚨 Very high WBC — possible severe infection or blood disorder'}],
    'Bilirubin Total': [{'high': 10,  'msg': '🚨 Critically high Bilirubin — possible liver failure'}],
    'ALT':             [{'high': 500, 'msg': '🚨 Severely elevated ALT — significant liver damage, urgent review needed'}],
    'AST':             [{'high': 500, 'msg': '🚨 Severely elevated AST — significant liver/cardiac damage'}],
    'Calcium':         [{'high': 13,  'msg': '🚨 Critically high Calcium — hypercalcaemia, seek urgent care'},
                        {'low': 6.0,  'msg': '🚨 Critically low Calcium — hypocalcaemia, seek urgent care'}],
    'HbA1c':           [{'high': 12,  'msg': '🚨 Critically high HbA1c — very poor diabetes control, urgent review'}],
}


def generate_alerts(normalized_values, days_since_last_report=None):
    """
    Generate critical alerts from lab values.

    Args:
        normalized_values (list[dict]): Output from normalize_values()
        days_since_last_report (int, optional): Days since last report upload

    Returns:
        list[dict]: Alert dicts with keys: type, message, test_name, value
    """
    alerts = []
    seen = set()

    for v in normalized_values:
        name   = v.get('test_name')
        value  = v.get('value')
        status = v.get('status')

        if name is None or value is None:
            continue

        # OCR-flagged values — warn but don't raise critical alert
        if v.get('ocr_confidence') == 'low':
            alerts.append({
                'type':      'ocr_warning',
                'test_name': name,
                'value':     value,
                'message':   f"⚠️ OCR Warning — {name}: {value} may be inaccurate. Please verify against original report."
            })
            continue

        if status == 'critical' and name not in seen:
            seen.add(name)

            # Check specific threshold entries for a better message
            msg = None
            thresholds = CRITICAL_THRESHOLDS.get(name, [])
            for t in thresholds:
                if 'high' in t and value >= t['high']:
                    msg = t['msg']
                    break
                if 'low' in t and value <= t['low']:
                    msg = t['msg']
                    break

            if not msg:
                msg = f"🚨 Critical value detected: {name} = {value}"

            alerts.append({
                'type':      'critical',
                'test_name': name,
                'value':     value,
                'message':   msg
            })

    # Periodic checkup reminder
    if days_since_last_report is not None and days_since_last_report > 90:
        alerts.append({
            'type':      'reminder',
            'test_name': None,
            'value':     None,
            'message':   f'📅 No report uploaded in {days_since_last_report} days. Regular checkups are recommended.'
        })

    return alerts