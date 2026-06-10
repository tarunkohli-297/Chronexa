# ai_engine/explanation_engine.py
EXPLANATIONS = {
    'Hemoglobin': {
        'low': 'Your hemoglobin is below the normal range. Hemoglobin is the protein in red blood cells that carries oxygen. Low levels may cause fatigue, weakness, or shortness of breath.',
        'high': 'Your hemoglobin is slightly higher than normal. This can sometimes occur with dehydration or other conditions. A doctor can advise further.',
        'critical': 'Your hemoglobin is at a critically low level. This requires urgent medical attention as your blood may not be carrying enough oxygen.',
    },
    'Fasting Glucose': {
        'low': 'Your blood sugar level is below normal. Low blood sugar (hypoglycemia) can cause dizziness, weakness, or sweating.',
        'high': 'Your fasting blood sugar is elevated. High blood sugar may indicate diabetes or prediabetes. Diet changes and follow-up are important.',
        'critical': 'Your blood sugar level is at a dangerous level. Please seek medical attention immediately.',
    },
    'HbA1c': {
        'low': 'Your HbA1c (3-month blood sugar average) is below normal range.',
        'high': 'Your HbA1c is elevated. This reflects high average blood sugar over the past 2–3 months, which may indicate diabetes or prediabetes.',
        'critical': 'Your HbA1c is critically high, suggesting very poor blood sugar control. Please consult your doctor immediately.',
    },
    'ALT': {
        'high': 'Your ALT (liver enzyme) is elevated. High ALT can indicate liver cell damage or inflammation.',
        'critical': 'Your ALT is critically elevated — this may indicate significant liver damage. Consult a doctor promptly.',
    },
    'AST': {
        'high': 'Your AST is elevated. This liver enzyme can rise due to liver issues or muscle damage.',
        'critical': 'Your AST is critically elevated. Urgent medical evaluation is recommended.',
    },
    'Creatinine': {
        'high': 'Your creatinine is above normal. Creatinine is a waste product filtered by kidneys; elevated levels may indicate reduced kidney function.',
        'critical': 'Your creatinine is critically high — this strongly suggests kidney dysfunction. Seek immediate medical care.',
    },
    'eGFR': {
        'low': 'Your eGFR is below normal, suggesting your kidneys may not be filtering blood as efficiently as expected.',
        'critical': 'Your eGFR is critically low — this indicates possible kidney failure. Please seek urgent medical attention.',
    },
    'Platelet Count': {
        'low': 'Your platelet count is below normal. Platelets help blood clot. Low platelets may increase bleeding risk.',
        'critical': 'Your platelet count is critically low — this poses a significant bleeding risk. Seek immediate medical care.',
    },
    'Potassium': {
        'high': 'Your potassium level is above normal. High potassium can affect heart function and requires medical attention.',
        'critical': 'Critically high potassium — this is a cardiac emergency. Seek immediate care.',
        'low': 'Low potassium (hypokalemia) can cause muscle weakness, cramps, or heart irregularities.',
    },
    'TSH': {
        'high': 'Your TSH is elevated, which may suggest an underactive thyroid (hypothyroidism). Symptoms can include fatigue, weight gain, or feeling cold.',
        'low': 'Your TSH is low, which may suggest an overactive thyroid (hyperthyroidism). Symptoms can include weight loss, anxiety, or rapid heartbeat.',
    },
    'Vitamin D': {
        'low': 'Your Vitamin D level is below the sufficient range. Vitamin D is important for bones, immunity, and mood. Sunlight exposure and dietary sources can help.',
        'critical': 'Critically low Vitamin D. Supplementation and medical advice are recommended.',
    },
    'Vitamin B12': {
        'low': 'Your Vitamin B12 is below normal. B12 is essential for nerve function and red blood cell production. Deficiency can cause fatigue and neurological symptoms.',
    },
    'Total Cholesterol': {
        'high': 'Your total cholesterol is above the desirable range. High cholesterol can increase cardiovascular risk over time.',
    },
    'LDL Cholesterol': {
        'high': 'Your LDL ("bad") cholesterol is elevated. High LDL increases the risk of heart disease and stroke.',
    },
    'HDL Cholesterol': {
        'low': 'Your HDL ("good") cholesterol is below optimal. Low HDL is associated with increased heart disease risk.',
    },
    'Triglycerides': {
        'high': 'Your triglycerides are elevated. High triglycerides are associated with metabolic syndrome and cardiovascular risk.',
    },
}

def explain_findings(normalized_values):
    """
    Generate plain-language explanations for abnormal values.
    Returns: list of explanation strings
    """
    explanations = []
    for v in normalized_values:
        name = v.get('test_name')
        status = v.get('status')
        value = v.get('value')
        unit = v.get('unit', '')

        if status in ('normal', None):
            continue

        test_exp = EXPLANATIONS.get(name, {})
        specific = test_exp.get(status) or test_exp.get('high' if status == 'critical' else status)

        if specific:
            explanations.append(f"**{name}** ({value} {unit}): {specific}")
        else:
            label = {'low': 'below normal', 'high': 'above normal', 'critical': 'at a critical level'}.get(status, status)
            explanations.append(f"**{name}** ({value} {unit}) is {label}.")

    return explanations