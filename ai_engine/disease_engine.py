# ai_engine/disease_engine.py - Multi-disease detection using pattern-based logic

def detect_diseases(values_dict, gender='male', age=30):
    """
    Detect disease risk indicators from normalized lab values.
    values_dict: {test_name: {value, status, unit, ...}}
    Returns: list of {condition, risk, indicators, explanation}
    """
    conditions = []

    # Helper
    def get(name, default=None):
        item = values_dict.get(name, {})
        return item.get('value', default) if item else default

    def status(name):
        item = values_dict.get(name, {})
        return item.get('status', 'normal') if item else 'normal'

    # ── 1. ANEMIA DETECTION ──────────────────────────────────────────
    hb = get('Hemoglobin')
    rbc = get('RBC Count')
    hct = get('Hematocrit')
    mcv = get('MCV')
    mchc = get('MCHC')
    rdw = get('RDW')
    iron = get('Iron')
    b12 = get('Vitamin B12')

    anemia_score = 0
    anemia_indicators = []

    if hb is not None:
        hb_low = 13.0 if gender == 'male' else 12.0
        if hb < hb_low:
            anemia_score += 2
            anemia_indicators.append(f"Low Hemoglobin: {hb} g/dL")
        if hb < 8.0:
            anemia_score += 3  # severe

    if rbc is not None and status('RBC Count') in ['low', 'critical']:
        anemia_score += 1
        anemia_indicators.append(f"Low RBC: {rbc}")

    if hct is not None and status('Hematocrit') in ['low', 'critical']:
        anemia_score += 1
        anemia_indicators.append(f"Low Hematocrit: {hct}%")

    if mcv is not None:
        if mcv < 80:
            anemia_score += 1
            anemia_indicators.append(f"Low MCV ({mcv} fl) — suggests iron deficiency / microcytic anemia")
        elif mcv > 100:
            anemia_score += 1
            anemia_indicators.append(f"High MCV ({mcv} fl) — suggests B12/folate deficiency / macrocytic anemia")

    if iron is not None and iron < 60:
        anemia_score += 1
        anemia_indicators.append(f"Low Iron: {iron} µg/dL")

    if b12 is not None and b12 < 200:
        anemia_score += 1
        anemia_indicators.append(f"Low Vitamin B12: {b12} pg/mL")

    if anemia_score >= 2:
        risk = 'High' if anemia_score >= 5 else ('Moderate' if anemia_score >= 3 else 'Low')
        conditions.append({
            'condition': 'Anemia',
            'risk': risk,
            'indicators': anemia_indicators,
            'explanation': 'Your blood test shows patterns associated with anemia (reduced ability of blood to carry oxygen).'
        })

    # ── 2. DIABETES / PREDIABETES ────────────────────────────────────
    glucose = get('Fasting Glucose')
    hba1c = get('HbA1c')

    diabetes_score = 0
    diabetes_indicators = []

    if glucose is not None:
        if glucose >= 126:
            diabetes_score += 3
            diabetes_indicators.append(f"High Fasting Glucose: {glucose} mg/dL (≥126 is diabetic range)")
        elif glucose >= 100:
            diabetes_score += 1
            diabetes_indicators.append(f"Borderline Fasting Glucose: {glucose} mg/dL (prediabetic range: 100–125)")

    if hba1c is not None:
        if hba1c >= 6.5:
            diabetes_score += 3
            diabetes_indicators.append(f"High HbA1c: {hba1c}% (≥6.5% indicates diabetes)")
        elif hba1c >= 5.7:
            diabetes_score += 2
            diabetes_indicators.append(f"Borderline HbA1c: {hba1c}% (5.7–6.4% = prediabetes)")

    tg = get('Triglycerides')
    if tg is not None and tg > 150:
        diabetes_score += 1
        diabetes_indicators.append(f"Elevated Triglycerides: {tg} mg/dL (associated with insulin resistance)")

    if diabetes_score >= 2:
        risk = 'High' if diabetes_score >= 5 else ('Moderate' if diabetes_score >= 3 else 'Low')
        conditions.append({
            'condition': 'Diabetes / Prediabetes',
            'risk': risk,
            'indicators': diabetes_indicators,
            'explanation': 'Your blood sugar markers show patterns that may indicate glucose regulation issues.'
        })

    # ── 3. LIVER DISEASE ─────────────────────────────────────────────
    alt = get('ALT')
    ast = get('AST')
    alp = get('ALP')
    ggt = get('GGT')
    bili = get('Bilirubin Total')
    alb = get('Albumin')
    tp = get('Total Protein')

    liver_score = 0
    liver_indicators = []

    alt_ul = 40 if gender == 'male' else 35
    ast_ul = 40 if gender == 'male' else 35

    if alt is not None and alt > alt_ul:
        liver_score += 2 if alt > alt_ul * 2 else 1
        liver_indicators.append(f"Elevated ALT (SGPT): {alt} U/L")

    if ast is not None and ast > ast_ul:
        liver_score += 2 if ast > ast_ul * 2 else 1
        liver_indicators.append(f"Elevated AST (SGOT): {ast} U/L")

    if alp is not None and alp > 147:
        liver_score += 1
        liver_indicators.append(f"Elevated ALP: {alp} U/L")

    if ggt is not None and ggt > (61 if gender == 'male' else 36):
        liver_score += 1
        liver_indicators.append(f"Elevated GGT: {ggt} U/L")

    if bili is not None and bili > 1.2:
        liver_score += 1
        liver_indicators.append(f"Elevated Bilirubin: {bili} mg/dL")

    if alb is not None and alb < 3.5:
        liver_score += 2
        liver_indicators.append(f"Low Albumin: {alb} g/dL (suggests reduced liver function)")

    if tp is not None and tp < 6.3:
        liver_score += 1
        liver_indicators.append(f"Low Total Protein: {tp} g/dL")

    if liver_score >= 2:
        risk = 'High' if liver_score >= 5 else ('Moderate' if liver_score >= 3 else 'Low')
        conditions.append({
            'condition': 'Liver Disease',
            'risk': risk,
            'indicators': liver_indicators,
            'explanation': 'Your liver function tests show some abnormal markers that may indicate liver stress or damage.'
        })

    # ── 4. KIDNEY DISEASE ────────────────────────────────────────────
    creat = get('Creatinine')
    urea = get('Urea')
    bun = get('BUN')
    egfr = get('eGFR')
    potassium = get('Potassium')
    sodium = get('Sodium')

    kidney_score = 0
    kidney_indicators = []

    creat_ul = 1.3 if gender == 'male' else 1.1
    if creat is not None and creat > creat_ul:
        kidney_score += 2 if creat > creat_ul * 1.5 else 1
        kidney_indicators.append(f"Elevated Creatinine: {creat} mg/dL")

    if urea is not None and urea > 40:
        kidney_score += 1
        kidney_indicators.append(f"Elevated Urea: {urea} mg/dL")

    if bun is not None and bun > 20:
        kidney_score += 1
        kidney_indicators.append(f"Elevated BUN: {bun} mg/dL")

    if egfr is not None:
        if egfr < 30:
            kidney_score += 3
            kidney_indicators.append(f"Severely reduced eGFR: {egfr} mL/min — Stage 4 CKD risk")
        elif egfr < 60:
            kidney_score += 2
            kidney_indicators.append(f"Reduced eGFR: {egfr} mL/min — Stage 3 CKD risk")
        elif egfr < 90:
            kidney_score += 1
            kidney_indicators.append(f"Mildly reduced eGFR: {egfr} mL/min")

    if potassium is not None and potassium > 5.0:
        kidney_score += 1
        kidney_indicators.append(f"Elevated Potassium: {potassium} mmol/L (kidney-related)")

    if sodium is not None and sodium < 136:
        kidney_score += 1
        kidney_indicators.append(f"Low Sodium: {sodium} mmol/L")

    if kidney_score >= 2:
        risk = 'High' if kidney_score >= 5 else ('Moderate' if kidney_score >= 3 else 'Low')
        conditions.append({
            'condition': 'Kidney Disease',
            'risk': risk,
            'indicators': kidney_indicators,
            'explanation': 'Your kidney function markers show patterns that may suggest reduced kidney function.'
        })

    # ── 5. THYROID DISORDER ──────────────────────────────────────────
    tsh = get('TSH')
    t3 = get('T3')
    t4 = get('T4')

    thyroid_score = 0
    thyroid_indicators = []

    if tsh is not None:
        if tsh > 4.0:
            thyroid_score += 2
            thyroid_indicators.append(f"High TSH: {tsh} µIU/mL — suggests hypothyroidism")
        elif tsh < 0.4:
            thyroid_score += 2
            thyroid_indicators.append(f"Low TSH: {tsh} µIU/mL — suggests hyperthyroidism")

    if t3 is not None and status('T3') in ['low', 'high']:
        thyroid_score += 1
        thyroid_indicators.append(f"Abnormal T3: {t3} ng/dL")

    if t4 is not None and status('T4') in ['low', 'high']:
        thyroid_score += 1
        thyroid_indicators.append(f"Abnormal T4: {t4} µg/dL")

    if thyroid_score >= 2:
        risk = 'High' if thyroid_score >= 4 else 'Moderate'
        conditions.append({
            'condition': 'Thyroid Disorder',
            'risk': risk,
            'indicators': thyroid_indicators,
            'explanation': 'Your thyroid hormone levels suggest possible thyroid gland dysfunction.'
        })

    # ── 6. CARDIOVASCULAR RISK ───────────────────────────────────────
    hdl = get('HDL Cholesterol')
    ldl = get('LDL Cholesterol')
    tc = get('Total Cholesterol')

    cardio_score = 0
    cardio_indicators = []

    if tc is not None and tc > 200:
        cardio_score += 1
        cardio_indicators.append(f"High Total Cholesterol: {tc} mg/dL")

    if ldl is not None and ldl > 130:
        cardio_score += 2 if ldl > 160 else 1
        cardio_indicators.append(f"High LDL: {ldl} mg/dL")

    if hdl is not None:
        hdl_ll = 40 if gender == 'male' else 50
        if hdl < hdl_ll:
            cardio_score += 1
            cardio_indicators.append(f"Low HDL: {hdl} mg/dL (protective cholesterol)")

    if tg is not None and tg > 200:
        cardio_score += 1
        cardio_indicators.append(f"High Triglycerides: {tg} mg/dL")

    if cardio_score >= 2:
        risk = 'High' if cardio_score >= 4 else 'Moderate'
        conditions.append({
            'condition': 'Cardiovascular Risk',
            'risk': risk,
            'indicators': cardio_indicators,
            'explanation': 'Your lipid profile shows patterns that may increase cardiovascular risk.'
        })

    return conditions