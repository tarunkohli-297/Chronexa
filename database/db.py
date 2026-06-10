# database/db.py - SQLite database setup and models
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import json

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='patient')  # patient, doctor, admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    profile = db.relationship('PatientProfile', backref='user', uselist=False, cascade='all, delete')
    doctor_profile = db.relationship(
        'DoctorProfile',
        foreign_keys='DoctorProfile.user_id',
        backref='user', uselist=False, cascade='all, delete',
    )
    reports = db.relationship('Report', backref='user', lazy=True, cascade='all, delete')
    alerts = db.relationship('Alert', backref='user', lazy=True, cascade='all, delete')
    medications = db.relationship('Medication', backref='user', lazy=True, cascade='all, delete')
    chat_history = db.relationship('ChatHistory', backref='user', lazy=True, cascade='all, delete')


class PatientProfile(db.Model):
    __tablename__ = 'patient_profile'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # ── Basic personal info ────────────────────────────────────────────────
    full_name = db.Column(db.String(100))
    age = db.Column(db.Integer)
    gender = db.Column(db.String(10))
    blood_group = db.Column(db.String(5))
    weight = db.Column(db.Float)          # kg
    height = db.Column(db.Float)          # cm
    phone = db.Column(db.String(15))
    date_of_birth = db.Column(db.Date)

    # ── Medical history ────────────────────────────────────────────────────
    existing_diseases = db.Column(db.Text, default='[]')   # JSON list
    family_history = db.Column(db.Text, default='[]')      # JSON list
    allergies = db.Column(db.Text, default='[]')           # JSON list
    surgeries = db.Column(db.Text, default='[]')           # JSON list – past surgeries
    chronic_conditions = db.Column(db.Text, default='[]')  # JSON list – long-term conditions
    current_medications = db.Column(db.Text, default='[]') # JSON list – freeform med names

    # ── Lifestyle ──────────────────────────────────────────────────────────
    smoking_status = db.Column(db.String(20), default='never')
    alcohol_status = db.Column(db.String(20), default='never')
    activity_level = db.Column(db.String(20), default='moderate')
    diet_type = db.Column(db.String(20), default='omnivore')
    sleep_hours = db.Column(db.Float)
    stress_level = db.Column(db.String(10), default='medium')

    # ── Vitals (self-reported / last measured) ─────────────────────────────
    systolic_bp = db.Column(db.Integer)
    diastolic_bp = db.Column(db.Integer)
    resting_hr = db.Column(db.Integer)
    temperature = db.Column(db.Float)

    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ── Helpers ────────────────────────────────────────────────────────────
    def _json_list(self, field: str) -> list:
        try:
            return json.loads(getattr(self, field) or '[]')
        except Exception:
            return []

    def get_diseases(self) -> list:           return self._json_list('existing_diseases')
    def get_family_history(self) -> list:     return self._json_list('family_history')
    def get_allergies(self) -> list:          return self._json_list('allergies')
    def get_surgeries(self) -> list:          return self._json_list('surgeries')
    def get_chronic_conditions(self) -> list: return self._json_list('chronic_conditions')
    def get_current_medications(self) -> list:return self._json_list('current_medications')

    @property
    def bmi(self) -> float | None:
        if self.weight and self.height and self.height > 0:
            h_m = self.height / 100
            return round(self.weight / (h_m ** 2), 1)
        return None

    def as_ai_context(self) -> dict:
        """Return a compact dict the AI engine uses for personalised analysis."""
        return {
            'age':                self.age,
            'gender':             self.gender,
            'bmi':                self.bmi,
            'blood_group':        self.blood_group,
            'existing_diseases':  self.get_diseases(),
            'chronic_conditions': self.get_chronic_conditions(),
            'family_history':     self.get_family_history(),
            'allergies':          self.get_allergies(),
            'current_medications':self.get_current_medications(),
            'surgeries':          self.get_surgeries(),
            'smoking_status':     self.smoking_status,
            'alcohol_status':     self.alcohol_status,
            'activity_level':     self.activity_level,
            'diet_type':          self.diet_type,
            'sleep_hours':        self.sleep_hours,
            'stress_level':       self.stress_level,
            'systolic_bp':        self.systolic_bp,
            'diastolic_bp':       self.diastolic_bp,
            'resting_hr':         self.resting_hr,
        }


# ── Admin-controlled doctor→patient assignment (many-to-many) ─────────────────
doctor_patients = db.Table(
    'doctor_patients',
    db.Column('doctor_id',  db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('patient_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
)


# ── Patient-initiated doctor choice (one active doctor per patient) ───────────
patient_doctor_requests = db.Table(
    'patient_doctor_requests',
    db.Column('patient_id',   db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('doctor_id',    db.Integer, db.ForeignKey('users.id'), nullable=False),
    db.Column('status',       db.String(20), nullable=False, default='accepted'),
    db.Column('requested_at', db.DateTime,   default=datetime.utcnow),
)


class DoctorProfile(db.Model):
    __tablename__ = 'doctor_profile'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    full_name = db.Column(db.String(100))
    phone = db.Column(db.String(15))
    gender = db.Column(db.String(10))
    date_of_birth = db.Column(db.Date)

    # ── Professional details ───────────────────────────────────────────────
    specialization = db.Column(db.String(100))
    sub_specialization = db.Column(db.String(100))
    medical_license_no = db.Column(db.String(60))
    years_of_experience = db.Column(db.Integer)
    qualifications = db.Column(db.Text, default='[]')
    hospital_affiliation = db.Column(db.String(150))
    clinic_address = db.Column(db.Text)
    consultation_fee = db.Column(db.Float)

    # ── Availability & meta ────────────────────────────────────────────────
    available_days = db.Column(db.Text, default='[]')
    bio = db.Column(db.Text)
    is_verified = db.Column(db.Boolean, default=False)
    verified_at = db.Column(db.DateTime)
    verified_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ── Admin-assigned patients (read-only, legacy) ────────────────────────
    assigned_patients = db.relationship(
        'User',
        secondary=doctor_patients,
        primaryjoin='DoctorProfile.user_id == doctor_patients.c.doctor_id',
        secondaryjoin='User.id == doctor_patients.c.patient_id',
        lazy='dynamic',
        viewonly=True,
    )

    # ── Helpers ────────────────────────────────────────────────────────────
    def get_qualifications(self) -> list:
        try: return json.loads(self.qualifications or '[]')
        except Exception: return []

    def get_available_days(self) -> list:
        try: return json.loads(self.available_days or '[]')
        except Exception: return []

    @property
    def display_name(self) -> str:
        return self.full_name or 'Dr. (name not set)'


class Report(db.Model):
    __tablename__ = 'reports'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_type = db.Column(db.String(50), default='General')
    file_path = db.Column(db.String(256))
    upload_method = db.Column(db.String(20), default='file')  # file, manual, demo
    status = db.Column(db.String(20), default='processing')   # processing, done, failed
    raw_text = db.Column(db.Text)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    extracted_values = db.relationship('ExtractedValue', backref='report', lazy=True, cascade='all, delete')
    analysis = db.relationship('AnalysisResult', backref='report', uselist=False, cascade='all, delete')


class ExtractedValue(db.Model):
    __tablename__ = 'extracted_values'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    test_name = db.Column(db.String(100))
    value = db.Column(db.Float)
    unit = db.Column(db.String(30))
    normal_range = db.Column(db.String(50))
    status = db.Column(db.String(20))   # low, normal, high, critical
    raw_value = db.Column(db.String(50))


class AnalysisResult(db.Model):
    __tablename__ = 'analysis_results'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    health_score = db.Column(db.Float, default=0)
    risk_level = db.Column(db.String(20), default='Low')
    summary = db.Column(db.Text)
    abnormal_findings = db.Column(db.Text, default='[]')
    possible_conditions = db.Column(db.Text, default='[]')
    trend_analysis = db.Column(db.Text, default='{}')
    alerts_json = db.Column(db.Text, default='[]')
    explanation = db.Column(db.Text)
    recommendations = db.Column(db.Text, default='[]')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def get_json(self, field):
        try: return json.loads(getattr(self, field))
        except Exception: return []


class ChatHistory(db.Model):
    __tablename__ = 'chat_history'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=True)
    user_message = db.Column(db.Text)
    bot_response = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Alert(db.Model):
    __tablename__ = 'alerts'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=True)
    alert_type = db.Column(db.String(30))   # critical, reminder, warning
    message = db.Column(db.Text)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Medication(db.Model):
    __tablename__ = 'medications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    medicine_name = db.Column(db.String(100))
    dosage = db.Column(db.String(50))
    frequency = db.Column(db.String(50))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Feedback(db.Model):
    __tablename__ = 'feedback'
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    corrected_risk = db.Column(db.String(20))
    clinical_notes = db.Column(db.Text)
    corrections = db.Column(db.Text, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Trend(db.Model):
    __tablename__ = 'trends'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    test_name = db.Column(db.String(100))
    value = db.Column(db.Float)
    report_date = db.Column(db.DateTime)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=True)


class Medicine(db.Model):
    """
    Indian medicine catalogue — imported from A_Z_medicines_dataset_of_India.csv
    """
    __tablename__ = 'medicines'

    id              = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name            = db.Column(db.String(200), nullable=False, index=True)
    price_inr       = db.Column(db.Float,  nullable=True)
    is_discontinued = db.Column(db.Boolean, default=False)
    manufacturer    = db.Column(db.String(200))
    med_type        = db.Column(db.String(60))
    pack_size       = db.Column(db.String(150))
    composition1    = db.Column(db.String(300))
    composition2    = db.Column(db.String(300))

    def to_dict(self) -> dict:
        return {
            'id'             : self.id,
            'name'           : self.name,
            'price_inr'      : self.price_inr,
            'is_discontinued': self.is_discontinued,
            'manufacturer'   : self.manufacturer,
            'med_type'       : self.med_type,
            'pack_size'      : self.pack_size,
            'composition1'   : self.composition1,
            'composition2'   : self.composition2,
        }


class Prescription(db.Model):
    """Doctor-issued prescription visible to the patient on medications.html."""
    __tablename__ = 'prescriptions'
    id              = db.Column(db.Integer, primary_key=True)
    patient_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    doctor_id       = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_id       = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=True)

    medicine_name   = db.Column(db.String(120), nullable=False)
    dosage          = db.Column(db.String(60))
    frequency       = db.Column(db.String(60))
    duration        = db.Column(db.String(60))
    instructions    = db.Column(db.Text)
    reason          = db.Column(db.Text)

    is_active       = db.Column(db.Boolean, default=True)
    prescribed_at   = db.Column(db.DateTime, default=datetime.utcnow)
    notified        = db.Column(db.Boolean, default=False)

    patient         = db.relationship('User', foreign_keys=[patient_id], backref='received_prescriptions')
    doctor          = db.relationship('User', foreign_keys=[doctor_id],  backref='issued_prescriptions')