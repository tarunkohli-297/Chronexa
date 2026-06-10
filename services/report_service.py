# services/report_service.py  — FIXED
# Bugs fixed in this version:
#   1. health_score was always 0 — compute_health_score() over-penalized large panels
#      (penalty > 100 → max(0,...) = 0). Fixed in analyzer.py (new formula).
#   2. 'Basophils 0.0% CRITICAL' false alerts — crit_low=0 triggered on normal-low
#      basophil/monocyte/eosinophil values. Fixed in analyzer.py (crit_low=-1).
#   3. Key Abnormal Findings showing only "Range:" — build_key_findings() returns
#      plain strings but report_service was also exposing conditions_raw (system names)
#      as 'possible_conditions'. Now conditions_raw comes from '_conditions' key
#      (actual detected condition names) in build_report() output.

import json
from datetime import datetime
from database.db import db, Report, ExtractedValue, AnalysisResult, Trend, Alert

from ai_engine.ocr_engine import extract_text_from_file, parse_lab_values
from ai_engine.analyzer   import normalize_values, build_report   # single source of truth


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def process_report(report_id, user_profile=None):
    """
    Full pipeline: OCR → normalize → build_report (Groq) → save to DB.

    analyzer.build_report() returns:
        {
          'Health Score':          int   (0-100)  ← FIXED: was always 0
          'Risk Level':            str   ('HIGH' | 'MODERATE' | 'LOW')
          'Abnormal Values':       int
          'Conditions Detected':   int
          'Risk indicators':       list[str]  ← body system names (Haematology, etc.)
          '_conditions':           list[str]  ← actual condition names (Anaemia, etc.)
          'All Test Results':      list[{Test, Value, Range, Status}]
          'Key Abnormal Findings': list[str]  ← plain strings, NOT dicts
          'Trend Analysis':        str
          'Alerts':                list[str]
          'Explanation':           str
          'Recommendations':       list[str]
        }
    """
    report = Report.query.get(report_id)
    if not report:
        return False, "Report not found"

    try:
        # ── Step 1: Extract raw text + parse lab values ───────────────
        if report.upload_method == 'file' and report.file_path:
            raw_text   = extract_text_from_file(report.file_path)
            raw_values = parse_lab_values(raw_text)

        elif report.upload_method == 'manual':
            raw_text   = report.raw_text or ''
            raw_values = _parse_manual_json(raw_text)

        elif report.upload_method == 'demo':
            raw_text   = 'Demo report'
            raw_values = _get_demo_values()

        else:
            raw_text   = report.raw_text or ''
            raw_values = parse_lab_values(raw_text)

        report.raw_text = str(raw_text)[:5000] if raw_text else ''

        # ── Step 2: Get patient context ───────────────────────────────
        gender = 'male'
        age    = 30
        if user_profile:
            gender = (user_profile.gender or 'male').lower()
            age    = int(user_profile.age or 30)

        # ── Step 3: Normalize values (classify each test) ─────────────
        normalized = normalize_values(raw_values, gender=gender, age=age)

        if not normalized and raw_text:
            raw_values = parse_lab_values(raw_text)
            normalized = normalize_values(raw_values, gender=gender, age=age)

        if not normalized:
            report.status = 'failed'
            db.session.commit()
            return False, "No lab values could be extracted from the report."

        # ── Step 4: Save extracted values to DB ───────────────────────
        ExtractedValue.query.filter_by(report_id=report_id).delete()
        for v in normalized:
            ev = ExtractedValue(
                report_id    = report_id,
                test_name    = v['test_name'],
                value        = float(v['value']),
                unit         = v.get('unit', ''),
                normal_range = v.get('normal_range', ''),
                status       = v.get('status', 'normal'),
                raw_value    = str(v.get('raw_value', v['value']))
            )
            db.session.add(ev)

        # ── Step 5: Run full AI analysis (Groq + rule-based) ──────────
        analysis_data = build_report(normalized, gender=gender, age=age)

        # ── Step 6: Extract all fields from analysis_data ─────────────
        health_score = float(analysis_data.get('Health Score', 0))
        risk_level   = str(analysis_data.get('Risk Level', 'LOW')).upper()

        # Validate score is sensible — should never be 0 with actual data
        if health_score == 0 and normalized:
            print(f"[ReportService] WARNING: health_score=0 with {len(normalized)} values — check analyzer")

        risk_display = {
            'HIGH':     'High',
            'MODERATE': 'Moderate',
            'LOW':      'Low',
        }.get(risk_level, 'Low')

        # Key Abnormal Findings — plain strings list from build_key_findings()
        abnormal_findings  = analysis_data.get('Key Abnormal Findings', [])

        # FIXED: use '_conditions' (actual condition names like 'Anaemia')
        # NOT 'Risk indicators' (which are body system names like 'Haematology')
        detected_conditions = analysis_data.get('_conditions', [])
        conditions_list = [{'condition': c, 'risk': 'Moderate'} for c in detected_conditions]

        trend_text      = analysis_data.get('Trend Analysis', '')
        alerts_raw      = analysis_data.get('Alerts', [])
        explanation     = analysis_data.get('Explanation', '')
        recommendations = analysis_data.get('Recommendations', [])
        abnormal_count  = analysis_data.get('Abnormal Values', 0)

        summary = _build_summary(abnormal_findings, conditions_list, risk_display, health_score)

        # ── Step 7: Save AnalysisResult to DB ─────────────────────────
        AnalysisResult.query.filter_by(report_id=report_id).delete()
        result = AnalysisResult(
            report_id           = report_id,
            health_score        = health_score,
            risk_level          = risk_display,
            summary             = summary,
            abnormal_findings   = json.dumps(abnormal_findings),
            possible_conditions = json.dumps(conditions_list),
            trend_analysis      = json.dumps({'summary': trend_text}),
            alerts_json         = json.dumps(alerts_raw),
            explanation         = explanation,
            recommendations     = json.dumps(recommendations),
        )
        db.session.add(result)

        # ── Step 8: Save Alert objects (for notification bell) ─────────
        Alert.query.filter_by(report_id=report_id).delete()
        for alert_msg in alerts_raw:
            alert_obj = Alert(
                user_id    = report.user_id,
                report_id  = report_id,
                alert_type = 'critical',
                message    = alert_msg,
                is_read    = False,
            )
            db.session.add(alert_obj)

        # ── Step 9: Save Trend data ────────────────────────────────────
        for v in normalized:
            trend = Trend(
                user_id     = report.user_id,
                test_name   = v['test_name'],
                value       = float(v['value']),
                report_date = report.uploaded_at or datetime.utcnow(),
                report_id   = report_id,
            )
            db.session.add(trend)

        report.status = 'done'
        db.session.commit()

        print(f"[ReportService] Report {report_id} done — "
              f"Score: {health_score}, Risk: {risk_display}, "
              f"Abnormal: {abnormal_count}, Conditions: {len(conditions_list)}")

        return True, "Analysis complete"

    except Exception as e:
        db.session.rollback()
        report.status = 'failed'
        db.session.commit()
        import traceback
        traceback.print_exc()
        print(f"[ReportService] Pipeline error for report {report_id}: {e}")
        return False, str(e)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _build_summary(abnormal_findings, conditions, risk_level, health_score):
    lines = [f"Health Score: {int(health_score)}/100 | Risk Level: {risk_level}", ""]
    if abnormal_findings:
        lines.append(f"Found {len(abnormal_findings)} abnormal value(s):")
        for finding in abnormal_findings[:5]:
            # finding is a plain string
            lines.append(f"  • {finding}")
        if len(abnormal_findings) > 5:
            lines.append(f"  • ...and {len(abnormal_findings) - 5} more")
        lines.append("")
    if conditions:
        lines.append("Detected condition risk indicators:")
        for c in conditions:
            if isinstance(c, dict):
                lines.append(f"  • {c.get('condition', c)}: {c.get('risk', 'Moderate')} Risk")
            else:
                lines.append(f"  • {c}")
        lines.append("")
    lines.append("⚠️  AI-generated insight. Please consult a qualified doctor.")
    return '\n'.join(lines)


def _parse_manual_json(text):
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def _get_demo_values():
    """Demo CBC + metabolic panel — several abnormal values for testing KPIs."""
    return [
        {'test_name': 'Hemoglobin',        'raw_value': '10.2',  'unit': 'g/dL'},
        {'test_name': 'RBC Count',         'raw_value': '3.8',   'unit': '10^12/L'},
        {'test_name': 'MCV',               'raw_value': '72',    'unit': 'fL'},
        {'test_name': 'WBC Count',         'raw_value': '7.2',   'unit': '10^9/L'},
        {'test_name': 'Platelet Count',    'raw_value': '180',   'unit': '10^9/L'},
        {'test_name': 'Fasting Glucose',   'raw_value': '118',   'unit': 'mg/dL'},
        {'test_name': 'HbA1c',            'raw_value': '6.1',   'unit': '%'},
        {'test_name': 'ALT',              'raw_value': '52',    'unit': 'U/L'},
        {'test_name': 'AST',              'raw_value': '48',    'unit': 'U/L'},
        {'test_name': 'Creatinine',       'raw_value': '1.1',   'unit': 'mg/dL'},
        {'test_name': 'Total Cholesterol','raw_value': '215',   'unit': 'mg/dL'},
        {'test_name': 'LDL Cholesterol',  'raw_value': '138',   'unit': 'mg/dL'},
        {'test_name': 'HDL Cholesterol',  'raw_value': '38',    'unit': 'mg/dL'},
        {'test_name': 'Triglycerides',    'raw_value': '168',   'unit': 'mg/dL'},
        {'test_name': 'Vitamin D',        'raw_value': '14',    'unit': 'ng/mL'},
        {'test_name': 'TSH',              'raw_value': '2.1',   'unit': 'µIU/mL'},
        {'test_name': 'Iron',             'raw_value': '45',    'unit': 'µg/dL'},
    ]


# ─────────────────────────────────────────────────────────────────────────────
# DASHBOARD HELPERS (used by app.py routes)
# ─────────────────────────────────────────────────────────────────────────────

def get_dashboard_kpis(user_id):
    """
    Returns all 4 KPI values for the patient dashboard:
      - health_score  (float)
      - risk_level    (str)
      - total_reports (int)
      - unread_alerts (int)
    """
    from database.db import Report, AnalysisResult, Alert

    total_reports = Report.query.filter_by(user_id=user_id).count()
    unread_alerts = Alert.query.filter_by(user_id=user_id, is_read=False).count()

    latest_done = (Report.query
                   .filter_by(user_id=user_id, status='done')
                   .order_by(Report.uploaded_at.desc())
                   .first())

    health_score = 0.0
    risk_level   = 'N/A'

    if latest_done:
        analysis = AnalysisResult.query.filter_by(report_id=latest_done.id).first()
        if analysis:
            health_score = float(analysis.health_score or 0)
            risk_level   = str(analysis.risk_level or 'N/A')

    return {
        'health_score':  health_score,
        'risk_level':    risk_level,
        'total_reports': total_reports,
        'unread_alerts': unread_alerts,
    }


from database.db import db, Prescription, Alert

def get_prescriptions(patient_id: int) -> list:
    """
    Fetch all prescriptions issued to a patient, newest first.

    Args:
        patient_id (int): The patient's user ID

    Returns:
        list[Prescription]: All prescription records for this patient
    """
    from database.db import Prescription
    return (Prescription.query
            .filter_by(patient_id=patient_id)
            .order_by(Prescription.prescribed_at.desc())
            .all())


def create_prescription(doctor_id: int, patient_id: int,
                        medicine_name: str, dosage: str = '',
                        frequency: str = '', duration: str = '',
                        instructions: str = '', reason: str = '',
                        report_id: int = None) -> tuple:
    """
    Doctor issues a prescription and triggers a patient notification alert.

    Args:
        doctor_id    (int): Doctor's user ID
        patient_id   (int): Patient's user ID
        medicine_name(str): Name of the medicine
        dosage       (str): e.g. "500mg"
        frequency    (str): e.g. "Twice daily"
        duration     (str): e.g. "14 days"
        instructions (str): Special notes
        reason       (str): Why it was prescribed
        report_id    (int): Optional linked report

    Returns:
        (Prescription, None) on success
        (None, error_str) on failure
    """
    from database.db import db, Prescription, Alert, User, DoctorProfile
    try:
        # Validate patient exists
        from database.db import User
        patient = db.session.get(User, patient_id)
        if not patient:
            return None, "Patient not found"

        # Get doctor name for alert message
        from database.db import DoctorProfile
        dp = DoctorProfile.query.filter_by(user_id=doctor_id).first()
        doctor_name = dp.full_name if dp and dp.full_name else f"Doctor #{doctor_id}"

        # Create prescription
        rx = Prescription(
            patient_id    = patient_id,
            doctor_id     = doctor_id,
            report_id     = report_id,
            medicine_name = medicine_name.strip(),
            dosage        = dosage.strip(),
            frequency     = frequency.strip(),
            duration      = duration.strip(),
            instructions  = instructions.strip(),
            reason        = reason.strip(),
        )
        db.session.add(rx)
        db.session.flush()   # get rx.id

        # Fire notification alert to patient
        msg_parts = [f"💊 New prescription from {doctor_name}: {medicine_name}"]
        if dosage:     msg_parts.append(f"Dosage: {dosage}")
        if frequency:  msg_parts.append(f"Frequency: {frequency}")
        if duration:   msg_parts.append(f"Duration: {duration}")
        if instructions: msg_parts.append(f"Instructions: {instructions}")

        alert = Alert(
            user_id    = patient_id,
            report_id  = report_id,
            alert_type = 'reminder',
            message    = ' | '.join(msg_parts),
        )
        db.session.add(alert)

        # Mark prescription as notified
        rx.notified = True
        db.session.commit()

        return rx, None

    except Exception as e:
        db.session.rollback()
        return None, str(e)


def toggle_prescription(rx_id: int, doctor_id: int) -> tuple:
    """
    Toggle active/inactive status of a prescription (doctor only).

    Returns:
        (Prescription, None) or (None, error_str)
    """
    from database.db import db, Prescription
    rx = db.session.get(Prescription, rx_id)
    if not rx:
        return None, "Prescription not found"
    if rx.doctor_id != doctor_id:
        return None, "Unauthorized"
    rx.is_active = not rx.is_active
    db.session.commit()
    return rx, None