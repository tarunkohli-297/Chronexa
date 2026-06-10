# app.py - CHRONEXA main application
import os, json
from datetime import datetime, date
from flask import (Flask, render_template, request, redirect, url_for,
                   session, jsonify, flash, abort)
from werkzeug.utils import secure_filename
from functools import wraps
from sqlalchemy import text

from database.db import (db, User, PatientProfile, DoctorProfile, Report,
                          ExtractedValue, AnalysisResult,
                          ChatHistory, Alert, Medication, Feedback, Trend,
                          Medicine, Prescription)
from services.auth_service import register_user, authenticate_user
from services.report_service import (process_report, get_dashboard_kpis,
                                      get_prescriptions, create_prescription,
                                      toggle_prescription)
from services.user_service import (get_all_patients, get_all_doctors, get_all_users,
                                    deactivate_user, update_patient_profile,
                                    update_doctor_profile, get_assigned_patients)
from services.notification_service import (get_user_alerts, mark_alert_read,
                                             mark_all_read, count_unread)
from ai_engine.chatbot_engine import get_chatbot_response
from ai_engine.recommendation_engine import (generate_recommendations,
                                              compare_drugs,
                                              _search_medicines_autocomplete)

# ─── App Configuration ───────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'chronexa-secret-2024-xyz')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chronexa.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'bmp'}

db.init_app(app)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ─── Helpers ─────────────────────────────────────────────────────────────────
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    return db.session.get(User, uid)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('login'))
        if current_user() is None:
            session.clear()
            flash('Session expired. Please log in again.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated(*args, **kwargs):
            if session.get('role') not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated
    return decorator

def inject_globals():
    uid = session.get('user_id')
    if uid:
        return {'unread_alerts': count_unread(uid), 'current_role': session.get('role')}
    return {'unread_alerts': 0, 'current_role': None}

app.context_processor(inject_globals)

@app.template_global()
def now():
    return datetime.utcnow()

import json as _json
@app.template_filter('tojson')
def tojson_filter(value):
    return _json.dumps(value)

# ─── Choose-Doctor helpers (inline, no extra service file needed) ─────────────

def _get_verified_doctors():
    """Return (doctors_list, {user_id: DoctorProfile}) for all verified doctors."""
    dps = DoctorProfile.query.filter_by(is_verified=True).all()
    doctor_ids = [dp.user_id for dp in dps]
    if not doctor_ids:
        return [], {}
    doctors = User.query.filter(
        User.id.in_(doctor_ids),
        User.is_active == True,
        User.role == 'doctor',
    ).all()
    profiles = {dp.user_id: dp for dp in dps}
    return doctors, profiles


def _get_patient_doctor_assignment(patient_id: int):
    """
    Returns (doctor_user, doctor_profile, status|None).
    status: 'accepted' | 'pending' | None
    """
    row = db.session.execute(
        text(
            "SELECT doctor_id, status FROM patient_doctor_requests "
            "WHERE patient_id = :pid LIMIT 1"
        ),
        {"pid": patient_id},
    ).fetchone()
    if not row:
        return None, None, None
    doctor = db.session.get(User, row.doctor_id)
    dp     = DoctorProfile.query.filter_by(user_id=row.doctor_id).first()
    return doctor, dp, row.status


def _choose_doctor(patient_id: int, doctor_id: int):
    """Assign a patient to a doctor. Returns (ok, message)."""
    doctor = db.session.get(User, doctor_id)
    if not doctor or doctor.role != 'doctor':
        return False, "Doctor not found."
    dp = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    if not dp or not dp.is_verified:
        return False, "Doctor is not verified."

    # Remove any existing patient_doctor_requests row for this patient
    db.session.execute(
        text("DELETE FROM patient_doctor_requests WHERE patient_id = :pid"),
        {"pid": patient_id},
    )
    # Insert new assignment
    db.session.execute(
        text(
            "INSERT INTO patient_doctor_requests "
            "(patient_id, doctor_id, status, requested_at) "
            "VALUES (:pid, :did, 'accepted', datetime('now'))"
        ),
        {"pid": patient_id, "did": doctor_id},
    )

    # Keep legacy doctor_patients table in sync so doctor dashboard works
    db.session.execute(
        text("DELETE FROM doctor_patients WHERE patient_id = :pid"),
        {"pid": patient_id},
    )
    exists = db.session.execute(
        text("SELECT 1 FROM doctor_patients WHERE doctor_id=:did AND patient_id=:pid"),
        {"did": doctor_id, "pid": patient_id},
    ).fetchone()
    if not exists:
        db.session.execute(
            text("INSERT INTO doctor_patients (doctor_id, patient_id) VALUES (:did, :pid)"),
            {"did": doctor_id, "pid": patient_id},
        )

    db.session.commit()
    return True, f"Dr. {dp.full_name or doctor.username} is now your doctor!"


def _remove_doctor_assignment(patient_id: int):
    """Remove a patient's doctor assignment entirely."""
    db.session.execute(
        text("DELETE FROM patient_doctor_requests WHERE patient_id = :pid"),
        {"pid": patient_id},
    )
    db.session.execute(
        text("DELETE FROM doctor_patients WHERE patient_id = :pid"),
        {"pid": patient_id},
    )
    db.session.commit()
    return True, "Doctor assignment removed."


def _get_assigned_patients_for_doctor(doctor_id: int):
    """
    RBAC: return only the patients who chose this doctor.
    Used in doctor_dashboard instead of get_assigned_patients().
    """
    rows = db.session.execute(
        text(
            "SELECT patient_id FROM patient_doctor_requests "
            "WHERE doctor_id = :did AND status = 'accepted'"
        ),
        {"did": doctor_id},
    ).fetchall()
    patient_ids = [r.patient_id for r in rows]
    if not patient_ids:
        return []
    return User.query.filter(
        User.id.in_(patient_ids),
        User.is_active == True,
    ).all()


def _get_all_specializations() -> list:
    dps = DoctorProfile.query.filter(
        DoctorProfile.is_verified == True,
        DoctorProfile.specialization.isnot(None),
        DoctorProfile.specialization != '',
    ).with_entities(DoctorProfile.specialization).distinct().all()
    return sorted({d.specialization for d in dps if d.specialization})


# ─── DB table creation (called at startup) ───────────────────────────────────
def _create_patient_doctor_table():
    """Create patient_doctor_requests table if it doesn't exist yet."""
    db.session.execute(text("""
        CREATE TABLE IF NOT EXISTS patient_doctor_requests (
            patient_id   INTEGER NOT NULL REFERENCES users(id),
            doctor_id    INTEGER NOT NULL REFERENCES users(id),
            status       TEXT    NOT NULL DEFAULT 'accepted',
            requested_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (patient_id)
        )
    """))
    db.session.commit()


# ─── Auth Routes ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    # If already logged in → go straight to the role dashboard
    if 'user_id' in session:
        role = session.get('role', 'patient')
        return redirect(url_for(f"{role}_dashboard"))
    # Otherwise → show the public landing page
    return render_template('home.html')


# ─── Also update the /login route slightly so ?tab=register works ─────────────
# Find the existing login route and add show_register logic:

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user, err = authenticate_user(request.form['username'], request.form['password'])
        if err:
            flash(err, 'danger')
            return render_template('login.html')
        session['user_id'] = user.id
        session['username'] = user.username
        session['role'] = user.role
        return redirect(url_for(f"{user.role}_dashboard"))
    # Support ?tab=register from the home page "Get Started" button
    show_register = request.args.get('tab') == 'register'
    return render_template('login.html', show_register=show_register)
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        user, err = register_user(
            request.form['username'],
            request.form['email'],
            request.form['password'],
            request.form.get('role', 'patient')
        )
        if err:
            flash(err, 'danger')
            return render_template('login.html', show_register=True)
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('login.html', show_register=True)

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

# ─── Patient Routes ───────────────────────────────────────────────────────────

@app.route('/patient/dashboard')
@role_required('patient')
def patient_dashboard():
    user = current_user()
    profile = PatientProfile.query.filter_by(user_id=user.id).first()

    reports = (Report.query
               .filter_by(user_id=user.id)
               .order_by(Report.uploaded_at.desc())
               .limit(5)
               .all())

    latest = next((r for r in reports if r.status == 'done'), None)
    latest_analysis = None
    if latest:
        latest_analysis = AnalysisResult.query.filter_by(report_id=latest.id).first()

    kpis = get_dashboard_kpis(user.id)
    alerts = get_user_alerts(user.id, unread_only=True)[:5]
    medications = Medication.query.filter_by(user_id=user.id, is_active=True).all()

    # ── FIX: fetch doctor assignment and pass to template ──────────────────
    assigned_doc, assigned_dp, assignment_status = _get_patient_doctor_assignment(user.id)
    assigned_doctor = assigned_doc if assignment_status == 'accepted' else None
    assigned_doctor_profile = assigned_dp if assignment_status == 'accepted' else None
    # ───────────────────────────────────────────────────────────────────────

    return render_template(
        'patient_dashboard.html',
        user=user,
        profile=profile,
        reports=reports,
        latest=latest,
        latest_analysis=latest_analysis,
        alerts=alerts,
        medications=medications,
        health_score=kpis['health_score'],
        risk_level=kpis['risk_level'],
        total_reports=kpis['total_reports'],
        unread_alerts=kpis['unread_alerts'],
        # ── NEW: doctor assignment vars ──
        assigned_doctor=assigned_doctor,
        assigned_doctor_profile=assigned_doctor_profile,
    )


# ─── SIRF YE FUNCTION REPLACE KARO app.py MEIN ──────────────────────────────
# Find karo: @app.route('/patient/upload', methods=['GET', 'POST'])
# Aur poora function replace karo is se:

@app.route('/patient/upload', methods=['GET', 'POST'])
@role_required('patient')
def upload_report():
    user = current_user()
    if request.method == 'POST':
        upload_method = request.form.get('upload_method', 'file')
        report_type   = request.form.get('report_type', 'General')

        if upload_method == 'file':
            f = request.files.get('report_file')
            if not f or not allowed_file(f.filename):
                flash('Invalid file. Please upload PDF or image.', 'danger')
                return redirect(request.url)

            # ── Month+Year based filename ─────────────────────────────
            # Format: username_ReportType_Apr2026_originalname.ext
            now_dt   = datetime.now()
            month_yr = now_dt.strftime('%b%Y')           # e.g. Apr2026
            orig     = secure_filename(f.filename)
            rtype    = report_type.replace(' ', '')       # e.g. FullBodyCheckup
            new_name = f"{user.username}_{rtype}_{month_yr}_{orig}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], new_name)

            # ── Duplicate check: same user, same file this month ──────
            existing = Report.query.filter(
                Report.user_id      == user.id,
                Report.file_path    == filepath,
                Report.upload_method == 'file',
            ).first()

            if existing:
                flash(
                    f'⚠️ You already uploaded this file this month '
                    f'({month_yr}). Please check your report history.',
                    'warning'
                )
                return redirect(url_for('report_history'))

            # ── Save report row first to get ID ───────────────────────
            report = Report(
                user_id=user.id, report_type=report_type,
                upload_method=upload_method, status='processing',
                file_path=filepath,
            )
            db.session.add(report)
            db.session.flush()

            f.save(filepath)

        else:
            # manual / demo — no file involved
            report = Report(
                user_id=user.id, report_type=report_type,
                upload_method=upload_method, status='processing',
            )
            db.session.add(report)
            db.session.flush()

            if upload_method == 'manual':
                report.raw_text = request.form.get('manual_values', '[]')

        db.session.commit()

        profile = PatientProfile.query.filter_by(user_id=user.id).first()
        success, msg = process_report(report.id, profile)
        if success:
            flash('Report analyzed successfully!', 'success')
            return redirect(url_for('view_report', report_id=report.id))
        else:
            flash(f'Analysis failed: {msg}', 'danger')
            return redirect(url_for('upload_report'))

    return render_template('upload_report.html', user=user)
@app.route('/patient/report/<int:report_id>')
@login_required
def view_report(report_id):
    report = Report.query.get_or_404(report_id)
    if session['role'] == 'patient' and report.user_id != session['user_id']:
        abort(403)

    analysis            = AnalysisResult.query.filter_by(report_id=report.id).first()
    values              = ExtractedValue.query.filter_by(report_id=report.id).all()
    feedback            = Feedback.query.filter_by(report_id=report.id).all()
    abnormal_findings   = []
    possible_conditions = []
    trend_analysis      = {}
    alerts_list         = []
    recommendations     = []

    if analysis:
        try: abnormal_findings   = json.loads(analysis.abnormal_findings   or '[]')
        except: pass
        try: possible_conditions = json.loads(analysis.possible_conditions or '[]')
        except: pass
        try: trend_analysis      = json.loads(analysis.trend_analysis      or '{}')
        except: pass
        try: alerts_list         = json.loads(analysis.alerts_json         or '[]')
        except: pass
        try: recommendations     = json.loads(analysis.recommendations     or '[]')
        except: pass

    owner   = db.session.get(User, report.user_id)
    profile = PatientProfile.query.filter_by(user_id=report.user_id).first()

    return render_template('report_view.html',
        report=report, analysis=analysis, values=values,
        abnormal_findings=abnormal_findings,
        possible_conditions=possible_conditions,
        trend_analysis=trend_analysis,
        alerts_list=alerts_list,
        recommendations=recommendations,
        feedback=feedback,
        owner=owner, profile=profile)

@app.route('/patient/history')
@role_required('patient')
def report_history():
    user     = current_user()
    reports  = Report.query.filter_by(user_id=user.id).order_by(Report.uploaded_at.desc()).all()
    analyses = {r.id: AnalysisResult.query.filter_by(report_id=r.id).first() for r in reports}
    return render_template('report_history.html', user=user, reports=reports, analyses=analyses)

@app.route('/patient/medications', methods=['GET', 'POST'])
@role_required('patient')
def medications():
    user = current_user()

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            med = Medication(
                user_id       = user.id,
                medicine_name = request.form['medicine_name'],
                dosage        = request.form.get('dosage', ''),
                frequency     = request.form.get('frequency', ''),
                notes         = request.form.get('notes', ''),
                start_date    = date.today(),
            )
            db.session.add(med)
            db.session.commit()
            flash('Medication added.', 'success')
        elif action == 'toggle':
            med_id = request.form.get('med_id')
            med    = db.session.get(Medication, int(med_id)) if med_id else None
            if med and med.user_id == user.id:
                med.is_active = not med.is_active
                db.session.commit()
        return redirect(url_for('medications'))

    meds          = (Medication.query
                     .filter_by(user_id=user.id)
                     .order_by(Medication.created_at.desc())
                     .all())
    prescriptions = get_prescriptions(user.id)

    return render_template(
        'medications.html',
        user          = user,
        medications   = meds,
        prescriptions = prescriptions,
    )

@app.route('/patient/profile', methods=['GET', 'POST'])
@role_required('patient')
def patient_profile():
    user    = current_user()
    profile = PatientProfile.query.filter_by(user_id=user.id).first()

    if request.method == 'POST':
        def _int(key):
            try: return int(request.form.get(key) or 0) or None
            except: return None

        def _float(key):
            try: return float(request.form.get(key) or 0) or None
            except: return None

        def _date(key):
            val = request.form.get(key, '').strip()
            if not val:
                return None
            try:
                from datetime import date as _date_cls
                return _date_cls.fromisoformat(val)
            except Exception:
                return None

        data = {
            'full_name':          request.form.get('full_name'),
            'age':                _int('age'),
            'gender':             request.form.get('gender'),
            'blood_group':        request.form.get('blood_group'),
            'phone':              request.form.get('phone'),
            'date_of_birth':      _date('date_of_birth'),
            'weight':             _float('weight'),
            'height':             _float('height'),
            'existing_diseases':  request.form.get('existing_diseases',  '[]'),
            'chronic_conditions': request.form.get('chronic_conditions', '[]'),
            'family_history':     request.form.get('family_history',     '[]'),
            'allergies':          request.form.get('allergies',          '[]'),
            'current_medications':request.form.get('current_medications','[]'),
            'surgeries':          request.form.get('surgeries',          '[]'),
            'smoking_status':     request.form.get('smoking_status',  'never'),
            'alcohol_status':     request.form.get('alcohol_status',  'never'),
            'activity_level':     request.form.get('activity_level',  'moderate'),
            'diet_type':          request.form.get('diet_type',       'omnivore'),
            'sleep_hours':        _float('sleep_hours'),
            'stress_level':       request.form.get('stress_level',    'medium'),
            'systolic_bp':        _int('systolic_bp'),
            'diastolic_bp':       _int('diastolic_bp'),
            'resting_hr':         _int('resting_hr'),
            'temperature':        _float('temperature'),
        }
        data = {k: v for k, v in data.items() if v is not None}
        update_patient_profile(user.id, data)
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('patient_profile'))

    return render_template('patient_profile.html', user=user, profile=profile)


@app.route('/patient/choose-doctor', methods=['GET', 'POST'])
@role_required('patient')
def choose_doctor_page():
    user = current_user()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'choose':
            doctor_id = request.form.get('doctor_id', type=int)
            if not doctor_id:
                flash('Please select a valid doctor.', 'danger')
                return redirect(url_for('choose_doctor_page'))
            ok, msg = _choose_doctor(user.id, doctor_id)
            flash(msg, 'success' if ok else 'danger')

        elif action in ('remove', 'cancel'):
            _remove_doctor_assignment(user.id)
            flash('Doctor assignment removed.' if action == 'remove' else 'Request cancelled.', 'info')

        return redirect(url_for('choose_doctor_page'))

    # GET
    doctors, doc_profiles           = _get_verified_doctors()
    assigned_doc, assigned_dp, status = _get_patient_doctor_assignment(user.id)

    assigned_doctor         = assigned_doc if status == 'accepted' else None
    assigned_doctor_profile = assigned_dp  if status == 'accepted' else None
    pending_doctor          = assigned_doc if status == 'pending'  else None
    pending_doctor_profile  = assigned_dp  if status == 'pending'  else None

    return render_template(
        'choose_doctor.html',
        user                    = user,
        doctors                 = doctors,
        doc_profiles            = doc_profiles,
        assigned_doctor         = assigned_doctor,
        assigned_doctor_profile = assigned_doctor_profile,
        pending_doctor          = pending_doctor,
        pending_doctor_profile  = pending_doctor_profile,
        specializations         = _get_all_specializations(),
    )


# ─── Doctor Routes ────────────────────────────────────────────────────────────
@app.route('/doctor/dashboard')
@role_required('doctor')
def doctor_dashboard():
    user              = current_user()
    dp                = DoctorProfile.query.filter_by(user_id=user.id).first()
    patients          = get_all_patients()                         # full list (read-only)
    assigned_patients = _get_assigned_patients_for_doctor(user.id) # RBAC: only chosen patients
    recent_reports    = (
        Report.query
        .filter(Report.user_id.in_([p.id for p in assigned_patients]))
        .order_by(Report.uploaded_at.desc())
        .limit(10)
        .all()
    ) if assigned_patients else []
    issued_prescriptions = (Prescription.query
                            .filter_by(doctor_id=user.id)
                            .order_by(Prescription.prescribed_at.desc())
                            .all())
    return render_template('doctor_dashboard.html',
        user                 = user,
        dp                   = dp,
        patients             = patients,
        assigned_patients    = assigned_patients,
        recent_reports       = recent_reports,
        issued_prescriptions = issued_prescriptions,
    )

@app.route('/doctor/profile/update', methods=['POST'])
@role_required('doctor')
def doctor_profile_update():
    user = current_user()

    def _int(key):
        try: return int(request.form.get(key) or 0) or None
        except: return None

    def _float(key):
        try: return float(request.form.get(key) or 0) or None
        except: return None

    data = {
        'full_name':            request.form.get('full_name'),
        'phone':                request.form.get('phone'),
        'gender':               request.form.get('gender'),
        'specialization':       request.form.get('specialization'),
        'sub_specialization':   request.form.get('sub_specialization'),
        'medical_license_no':   request.form.get('medical_license_no'),
        'years_of_experience':  _int('years_of_experience'),
        'qualifications':       request.form.get('qualifications', '[]'),
        'hospital_affiliation': request.form.get('hospital_affiliation'),
        'clinic_address':       request.form.get('clinic_address'),
        'consultation_fee':     _float('consultation_fee'),
        'available_days':       request.form.get('available_days', '[]'),
        'bio':                  request.form.get('bio'),
    }
    data = {k: v for k, v in data.items() if v not in (None, '', '[]') or k in ('qualifications', 'available_days')}
    update_doctor_profile(user.id, data)
    flash('Profile updated successfully.', 'success')
    return redirect(url_for('doctor_dashboard') + '#profile')

@app.route('/doctor/patient/<int:patient_id>')
@role_required('doctor')
def doctor_patient_view(patient_id):
    user    = current_user()
    patient = db.session.get(User, patient_id)
    if patient is None:
        abort(404)
    profile     = PatientProfile.query.filter_by(user_id=patient_id).first()
    reports     = Report.query.filter_by(user_id=patient_id).order_by(Report.uploaded_at.desc()).all()
    analyses    = {r.id: AnalysisResult.query.filter_by(report_id=r.id).first() for r in reports}
    trends_data = _get_chart_data(patient_id)
    return render_template('doctor_petient_view.html',
        user=user, patient=patient, profile=profile,
        reports=reports, analyses=analyses, trends_data=trends_data)

@app.route('/doctor/prescribe/<int:patient_id>', methods=['GET', 'POST'])
@role_required('doctor')
def doctor_prescribe(patient_id):
    doctor  = current_user()
    patient = db.session.get(User, patient_id)
    if patient is None:
        abort(404)

    profile      = PatientProfile.query.filter_by(user_id=patient_id).first()
    reports      = (Report.query
                    .filter_by(user_id=patient_id, status='done')
                    .order_by(Report.uploaded_at.desc())
                    .all())
    patient_meds = (Medication.query
                    .filter_by(user_id=patient_id)
                    .order_by(Medication.created_at.desc())
                    .all())
    prior_rx     = get_prescriptions(patient_id)

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'prescribe':
            medicine_name = request.form.get('medicine_name', '').strip()
            if not medicine_name:
                flash('Medicine name is required.', 'danger')
                return redirect(request.url)
            rx, err = create_prescription(
                doctor_id     = doctor.id,
                patient_id    = patient_id,
                medicine_name = medicine_name,
                dosage        = request.form.get('dosage', ''),
                frequency     = request.form.get('frequency', ''),
                duration      = request.form.get('duration', ''),
                instructions  = request.form.get('instructions', ''),
                reason        = request.form.get('reason', ''),
                report_id     = request.form.get('report_id') or None,
            )
            if err:
                flash(f'Error: {err}', 'danger')
            else:
                flash(f'✅ Prescription sent to {patient.username}!', 'success')
            return redirect(url_for('doctor_prescribe', patient_id=patient_id))

        elif action == 'toggle_rx':
            rx_id = request.form.get('rx_id')
            if rx_id:
                _, err = toggle_prescription(int(rx_id), doctor.id)
                if err:
                    flash(f'Error: {err}', 'danger')
                else:
                    flash('Prescription status updated.', 'success')
            return redirect(url_for('doctor_prescribe', patient_id=patient_id))

    return render_template(
        'doctor_prescribe.html',
        doctor       = doctor,
        patient      = patient,
        profile      = profile,
        reports      = reports,
        patient_meds = patient_meds,
        prior_rx     = prior_rx,
    )

@app.route('/doctor/feedback/<int:report_id>', methods=['POST'])
@role_required('doctor')
def doctor_feedback(report_id):
    report = Report.query.get_or_404(report_id)
    fb = Feedback(
        doctor_id      = session['user_id'],
        report_id      = report_id,
        corrected_risk = request.form.get('corrected_risk'),
        clinical_notes = request.form.get('clinical_notes'),
        corrections    = request.form.get('corrections', '{}')
    )
    db.session.add(fb)
    if request.form.get('corrected_risk'):
        analysis = AnalysisResult.query.filter_by(report_id=report_id).first()
        if analysis:
            analysis.risk_level = request.form['corrected_risk']
    db.session.commit()
    flash('Feedback submitted and AI updated.', 'success')
    return redirect(url_for('view_report', report_id=report_id))

submit_feedback = doctor_feedback

# ─── MediBot Routes ───────────────────────────────────────────────────────────
@app.route('/patient/medibot')
@role_required('patient')
def medibot_page():
    user    = current_user()
    profile = PatientProfile.query.filter_by(user_id=user.id).first()
    latest_report = (Report.query
                     .filter_by(user_id=user.id, status='done')
                     .order_by(Report.uploaded_at.desc())
                     .first())
    kpis = get_dashboard_kpis(user.id)
    abnormal_values = []
    if latest_report:
        values = ExtractedValue.query.filter_by(report_id=latest_report.id).all()
        abnormal_values = [
            v for v in values
            if v.status and v.status.upper() in ('HIGH', 'LOW', 'CRITICAL_HIGH', 'CRITICAL_LOW')
        ][:6]
    return render_template(
        'medibot.html',
        user            = user,
        profile         = profile,
        latest_report   = latest_report,
        health_score    = kpis['health_score'],
        risk_level      = kpis['risk_level'],
        abnormal_values = abnormal_values,
    )

@app.route('/doctor/medibot/<int:patient_id>')
@role_required('doctor')
def doctor_medibot(patient_id):
    doctor  = current_user()
    patient = db.session.get(User, patient_id)
    if patient is None:
        abort(404)
    profile = PatientProfile.query.filter_by(user_id=patient_id).first()
    latest_report = (Report.query
                     .filter_by(user_id=patient_id, status='done')
                     .order_by(Report.uploaded_at.desc())
                     .first())
    kpis = get_dashboard_kpis(patient_id)
    abnormal_values = []
    if latest_report:
        values = ExtractedValue.query.filter_by(report_id=latest_report.id).all()
        abnormal_values = [
            v for v in values
            if v.status and v.status.upper() in ('HIGH', 'LOW', 'CRITICAL_HIGH', 'CRITICAL_LOW')
        ][:6]
    return render_template(
        'medibot.html',
        user            = doctor,
        profile         = profile,
        latest_report   = latest_report,
        health_score    = kpis['health_score'],
        risk_level      = kpis['risk_level'],
        abnormal_values = abnormal_values,
        patient_name    = patient.username,
    )

# ─── HealthLens Routes ────────────────────────────────────────────────────────
@app.route('/patient/healthlens')
@role_required('patient')
def healthlens_page():
    user = current_user()
    return _render_healthlens(user.id, user)

@app.route('/doctor/healthlens')
@role_required('doctor')
def doctor_healthlens():
    user       = current_user()
    patient_id = request.args.get('patient_id', type=int)
    patients   = get_all_patients()
    if not patient_id and patients:
        patient_id = patients[0].id
    selected_user_id = patient_id or user.id
    return _render_healthlens(
        selected_user_id, user,
        patients         = patients,
        selected_user_id = selected_user_id,
    )

def _render_healthlens(user_id, current_usr, patients=None, selected_user_id=None):
    reports  = (Report.query
                .filter_by(user_id=user_id)
                .order_by(Report.uploaded_at.desc())
                .all())
    analyses = {r.id: AnalysisResult.query.filter_by(report_id=r.id).first() for r in reports}
    latest_report   = next((r for r in reports if r.status == 'done'), None)
    latest_analysis = analyses.get(latest_report.id) if latest_report else None
    kpis            = get_dashboard_kpis(user_id)
    values          = []
    if latest_report:
        values = ExtractedValue.query.filter_by(report_id=latest_report.id).all()

    abnormal_findings   = []
    possible_conditions = []
    recommendations     = []
    if latest_analysis:
        try: abnormal_findings   = json.loads(latest_analysis.abnormal_findings   or '[]')
        except: pass
        try: possible_conditions = json.loads(latest_analysis.possible_conditions or '[]')
        except: pass
        try: recommendations     = json.loads(latest_analysis.recommendations     or '[]')
        except: pass

    abnormal_count = sum(
        1 for v in values
        if v.status and v.status.upper() in ('HIGH', 'LOW', 'CRITICAL_HIGH', 'CRITICAL_LOW')
    )
    status_dist = {'normal': 0, 'high': 0, 'low': 0, 'critical': 0}
    for v in values:
        s = (v.status or '').upper()
        if 'CRITICAL' in s:      status_dist['critical'] += 1
        elif s == 'HIGH':        status_dist['high']     += 1
        elif s == 'LOW':         status_dist['low']      += 1
        else:                    status_dist['normal']   += 1

    score_history = {'labels': [], 'values': []}
    for r in reversed(reports[:10]):
        a = analyses.get(r.id)
        if a:
            score_history['labels'].append(r.uploaded_at.strftime('%d %b'))
            score_history['values'].append(float(a.health_score or 0))
    if not score_history['labels']:
        score_history = {'labels': ['No Data'], 'values': [0]}

    key_tests   = ['Hemoglobin', 'Fasting Glucose', 'Creatinine', 'HbA1c', 'Total Cholesterol']
    trends_data = {}
    for test in key_tests:
        items = (Trend.query
                 .filter_by(user_id=user_id, test_name=test)
                 .order_by(Trend.report_date.asc())
                 .limit(12).all())
        if items:
            trends_data[test] = {
                'labels': [t.report_date.strftime('%d %b') for t in items],
                'values': [float(t.value) for t in items],
            }
    if not trends_data:
        trends_data = {'No Data': {'labels': ['—'], 'values': [0]}}

    def _sys_score(tests_in_system):
        relevant = [v for v in values if v.test_name in tests_in_system]
        if not relevant:
            return 85
        normal_ct = sum(1 for v in relevant if (v.status or '').upper() == 'NORMAL')
        return round(100 * normal_ct / len(relevant))

    SYSTEMS = {
        'Haematology':   ['Hemoglobin','RBC Count','WBC Count','Platelet Count','MCV','MCH','MCHC'],
        'Metabolic':     ['Fasting Glucose','PP Glucose','HbA1c','Random Glucose'],
        'Cardiovascular':['Total Cholesterol','LDL Cholesterol','HDL Cholesterol','Triglycerides'],
        'Kidney':        ['Creatinine','eGFR','Urea','Uric Acid'],
        'Liver':         ['ALT','AST','ALP','Bilirubin Total','Albumin'],
        'Thyroid':       ['TSH','Free T3','Free T4'],
        'Vitamins':      ['Vitamin D','Vitamin B12','Iron','Ferritin'],
    }
    sys_scores   = {k: _sys_score(v) for k, v in SYSTEMS.items()}
    radar_scores = {'labels': list(sys_scores.keys()), 'values': list(sys_scores.values())}

    BM_RANGES = {
        'Hemoglobin':       (12, 17),
        'Fasting Glucose':  (70, 110),
        'HbA1c':            (4, 6),
        'Creatinine':       (0.6, 1.3),
        'Total Cholesterol':(140, 200),
        'TSH':              (0.4, 4.5),
        'Vitamin D':        (20, 80),
        'ALT':              (7, 45),
    }
    bm_labels, bm_values, bm_colors, bm_raw, bm_units = [], [], [], [], []
    val_dict = {v.test_name: v for v in values}
    for name, (lo, hi) in BM_RANGES.items():
        v = val_dict.get(name)
        if not v:
            continue
        try:
            raw = float(v.value)
        except (ValueError, TypeError):
            continue
        mid   = (lo + hi) / 2
        pct   = round((raw / mid) * 100, 1) if mid else 0
        color = '#48bb78' if lo <= raw <= hi else '#f56565'
        bm_labels.append(name); bm_values.append(pct)
        bm_colors.append(color); bm_raw.append(raw); bm_units.append(v.unit or '')

    if not bm_labels:
        bm_labels = ['No Data']; bm_values = [0]
        bm_colors = ['#8b949e']; bm_raw = [0]; bm_units = ['']

    biomarkers_data = {
        'labels': bm_labels, 'values': bm_values,
        'colors': bm_colors, 'raw_values': bm_raw, 'units': bm_units,
    }

    profile = PatientProfile.query.filter_by(user_id=user_id).first()
    current_user_name = profile.full_name if profile and profile.full_name else current_usr.username

    return render_template(
        'health_lens.html',
        user                = current_usr,
        reports             = reports,
        analyses            = analyses,
        values              = values,
        health_score        = kpis['health_score'],
        risk_level          = kpis['risk_level'],
        total_reports       = kpis['total_reports'],
        unread_alerts       = kpis['unread_alerts'],
        abnormal_count      = abnormal_count,
        conditions_count    = len(possible_conditions),
        total_values        = len(values),
        abnormal_findings   = abnormal_findings,
        possible_conditions = possible_conditions,
        recommendations     = recommendations,
        status_dist         = status_dist,
        score_history       = score_history,
        trends_data         = trends_data,
        radar_scores        = radar_scores,
        biomarkers_data     = biomarkers_data,
        haem_score     = sys_scores.get('Haematology',    85),
        meta_score     = sys_scores.get('Metabolic',      85),
        cardio_score   = sys_scores.get('Cardiovascular', 85),
        kidney_score   = sys_scores.get('Kidney',         85),
        liver_score    = sys_scores.get('Liver',          85),
        thyroid_score  = sys_scores.get('Thyroid',        85),
        vit_score      = sys_scores.get('Vitamins',       85),
        patients           = patients or [],
        selected_user_id   = selected_user_id or user_id,
        current_user_name  = current_user_name,
    )

# ─── Admin Routes ─────────────────────────────────────────────────────────────
@app.route('/admin/dashboard')
@role_required('admin')
def admin_dashboard():
    user  = current_user()
    stats = {
        'total_users':    User.query.count(),
        'patients':       User.query.filter_by(role='patient').count(),
        'doctors':        User.query.filter_by(role='doctor').count(),
        'total_reports':  Report.query.count(),
        'done_reports':   Report.query.filter_by(status='done').count(),
        'failed_reports': Report.query.filter_by(status='failed').count(),
    }
    recent_users   = User.query.order_by(User.created_at.desc()).limit(10).all()
    recent_reports = Report.query.order_by(Report.uploaded_at.desc()).limit(10).all()

    # Pending doctor verifications
    unverified_dps = DoctorProfile.query.filter_by(is_verified=False).all()
    pending_doctors = []
    for dp in unverified_dps:
        u = db.session.get(User, dp.user_id)
        if u and u.role == 'doctor' and u.is_active:
            pending_doctors.append((u, dp))

    return render_template('admin_dashboard.html', user=user, stats=stats,
        recent_users=recent_users, recent_reports=recent_reports,
        pending_doctors=pending_doctors)

@app.route('/admin/doctor/<int:uid>/verify', methods=['POST'])
@role_required('admin')
def admin_verify_doctor(uid):
    action = request.form.get('action')  # 'approve' or 'reject'
    u = db.session.get(User, uid)
    if u is None or u.role != 'doctor':
        abort(404)
    dp = DoctorProfile.query.filter_by(user_id=uid).first()
    if dp is None:
        flash('Doctor profile not found.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if action == 'approve':
        dp.is_verified = True
        dp.verified_at = datetime.utcnow()
        dp.verified_by = session['user_id']
        db.session.commit()
        flash(f'✅ Dr. {dp.full_name or u.username} has been verified!', 'success')
    elif action == 'reject':
        dp.is_verified = False
        db.session.commit()
        flash(f'❌ Dr. {dp.full_name or u.username} verification rejected.', 'warning')
    return redirect(url_for('admin_dashboard'))
@app.route('/admin/users')
@role_required('admin')
def admin_users():
    user  = current_user()
    users = get_all_users()
    return render_template('admin_users.html', user=user, users=users)

@app.route('/admin/user/<int:uid>/toggle')
@role_required('admin')
def admin_toggle_user(uid):
    u = db.session.get(User, uid)
    if u is None:
        abort(404)
    u.is_active = not u.is_active
    db.session.commit()
    flash(f'User {"activated" if u.is_active else "deactivated"}.', 'info')
    return redirect(url_for('admin_users'))

# ─── Medicine & Compare Routes ────────────────────────────────────────────────
@app.route('/api/medicine-search')
@login_required
def api_medicine_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    results = _search_medicines_autocomplete(q, limit=8)
    return jsonify(results)

@app.route('/compare-medicine')
@login_required
def compare_medicine():
    drug_a = request.args.get('drug_a', '').strip()
    drug_b = request.args.get('drug_b', '').strip()
    result = None
    if drug_a and drug_b:
        result = compare_drugs(drug_a, drug_b)
    return render_template(
        'compare_medicine.html',
        drug_a = drug_a,
        drug_b = drug_b,
        result = result,
    )

# ─── API Routes ───────────────────────────────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    data      = request.get_json() or {}
    message   = data.get('message', '').strip()
    report_id = data.get('report_id')

    if not message:
        return jsonify({'error': 'Empty message'}), 400

    def _build_full_context(report, analysis, values):
        if not analysis:
            return {}
        ctx = {
            'health_score': analysis.health_score,
            'risk_level':   analysis.risk_level,
            'report_type':  report.report_type if report else None,
        }
        for attr, key in [
            ('abnormal_findings',   'abnormal_findings'),
            ('possible_conditions', 'possible_conditions'),
            ('recommendations',     'recommendations'),
        ]:
            try:
                ctx[key] = json.loads(getattr(analysis, attr) or '[]')
            except Exception:
                ctx[key] = []
        if values:
            ctx['extracted_values'] = [
                {
                    'test_name':    v.test_name,
                    'value':        v.value,
                    'unit':         getattr(v, 'unit', ''),
                    'status':       getattr(v, 'status', ''),
                    'normal_range': getattr(v, 'reference_range',
                                    getattr(v, 'normal_range', 'N/A')),
                }
                for v in values
            ]
        return ctx

    context  = {}
    pdf_path = None

    if report_id:
        report   = Report.query.get(report_id)
        analysis = AnalysisResult.query.filter_by(report_id=report_id).first()
        values   = ExtractedValue.query.filter_by(report_id=report_id).all()
        context  = _build_full_context(report, analysis, values)
        if report and getattr(report, 'file_path', None) and \
                report.file_path.lower().endswith('.pdf'):
            pdf_path = report.file_path
    else:
        latest = Report.query.filter_by(
            user_id=session['user_id'], status='done'
        ).order_by(Report.uploaded_at.desc()).first()
        if latest:
            analysis = AnalysisResult.query.filter_by(report_id=latest.id).first()
            values   = ExtractedValue.query.filter_by(report_id=latest.id).all()
            context  = _build_full_context(latest, analysis, values)
            if getattr(latest, 'file_path', None) and \
                    latest.file_path.lower().endswith('.pdf'):
                pdf_path = latest.file_path

    response_text = get_chatbot_response(message, report_context=context, pdf_path=pdf_path)

    chat = ChatHistory(
        user_id      = session['user_id'],
        report_id    = report_id,
        user_message = message,
        bot_response = response_text
    )
    db.session.add(chat)
    db.session.commit()

    return jsonify({'response': response_text})

@app.route('/api/trends/<int:user_id>')
@login_required
def api_trends(user_id):
    if session['role'] == 'patient' and user_id != session['user_id']:
        abort(403)
    tests  = request.args.getlist('tests') or ['Hemoglobin', 'Fasting Glucose', 'Creatinine']
    result = {}
    for test in tests:
        items = Trend.query.filter_by(user_id=user_id, test_name=test)\
                           .order_by(Trend.report_date.asc()).limit(20).all()
        result[test] = {
            'labels': [t.report_date.strftime('%b %d') for t in items],
            'values': [t.value for t in items]
        }
    return jsonify(result)

@app.route('/api/alerts/read/<int:alert_id>', methods=['POST'])
@login_required
def api_mark_read(alert_id):
    mark_alert_read(alert_id)
    return jsonify({'ok': True})

@app.route('/api/alerts/read-all', methods=['POST'])
@login_required
def api_mark_all_read():
    mark_all_read(session['user_id'])
    return jsonify({'ok': True})

@app.route('/api/report/<int:report_id>/reanalyze', methods=['POST'])
@role_required('admin', 'doctor')
def reanalyze_report(report_id):
    report  = Report.query.get_or_404(report_id)
    profile = PatientProfile.query.filter_by(user_id=report.user_id).first()
    report.status = 'processing'
    db.session.commit()
    success, msg = process_report(report_id, profile)
    return jsonify({'success': success, 'message': msg})

# ─── Helper ───────────────────────────────────────────────────────────────────
def _get_chart_data(user_id):
    tests  = ['Hemoglobin', 'Fasting Glucose', 'Creatinine', 'HbA1c']
    result = {}
    for test in tests:
        items = Trend.query.filter_by(user_id=user_id, test_name=test)\
                           .order_by(Trend.report_date.asc()).limit(15).all()
        if items:
            result[test] = {
                'labels': [t.report_date.strftime('%b %d') for t in items],
                'values': [t.value for t in items]
            }
    return result

# ─── Error Handlers ───────────────────────────────────────────────────────────
@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, message="Access Denied"), 403

@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message="Page Not Found"), 404

# ─── DB Init + Seed ───────────────────────────────────────────────────────────
def seed_database():
    from werkzeug.security import generate_password_hash
    if User.query.filter_by(username='admin').first():
        return
    users = [
        User(username='admin',    email='admin@chronexa.ai',
             password_hash=generate_password_hash('admin123'),   role='admin'),
        User(username='dr_sharma',email='dr.sharma@chronexa.ai',
             password_hash=generate_password_hash('doctor123'),  role='doctor'),
        User(username='patient1', email='patient1@example.com',
             password_hash=generate_password_hash('patient123'), role='patient'),
    ]
    db.session.add_all(users)
    db.session.flush()
    profile = PatientProfile(
        user_id=users[2].id, full_name='Rajesh Verma',
        age=35, gender='male', blood_group='B+',
        existing_diseases='["Hypertension"]'
    )
    db.session.add(profile)
    db.session.commit()
    print("✅ Database seeded with sample users.")

# ─── Run ──────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        _create_patient_doctor_table()   # creates patient_doctor_requests if not exists
        seed_database()
    app.run(debug=True, host='0.0.0.0', port=5000)