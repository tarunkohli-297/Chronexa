# services/user_service.py
from database.db import db, User, PatientProfile, DoctorProfile, doctor_patients
from datetime import datetime
import json


# ─────────────────────────────────────────────────────────────────────────────
# Generic user helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_all_patients():
    return User.query.filter_by(role='patient', is_active=True).all()

def get_all_doctors():
    return User.query.filter_by(role='doctor', is_active=True).all()

def get_all_users():
    return User.query.filter_by(is_active=True).all()

def get_user_by_id(user_id: int) -> User | None:
    return User.query.get(user_id)

def deactivate_user(user_id: int) -> bool:
    user = User.query.get(user_id)
    if user:
        user.is_active = False
        db.session.commit()
        return True
    return False

def reactivate_user(user_id: int) -> bool:
    user = User.query.get(user_id)
    if user:
        user.is_active = True
        db.session.commit()
        return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# PatientProfile
# ─────────────────────────────────────────────────────────────────────────────

def get_patient_profile(user_id: int) -> PatientProfile | None:
    return PatientProfile.query.filter_by(user_id=user_id).first()

def update_patient_profile(user_id: int, data: dict) -> PatientProfile:
    """
    Update (or create) a PatientProfile.

    JSON list fields (existing_diseases, family_history, allergies, surgeries,
    chronic_conditions, current_medications) accept either:
      - a Python list  → serialised automatically
      - a plain string → used as-is (already-serialised JSON or comma-separated)
    """
    _JSON_LIST_FIELDS = {
        'existing_diseases', 'family_history', 'allergies',
        'surgeries', 'chronic_conditions', 'current_medications',
    }

    profile = PatientProfile.query.filter_by(user_id=user_id).first()
    if not profile:
        profile = PatientProfile(user_id=user_id)
        db.session.add(profile)

    for key, val in data.items():
        if not hasattr(profile, key):
            continue
        if key in _JSON_LIST_FIELDS:
            if isinstance(val, list):
                setattr(profile, key, json.dumps(val))
            elif isinstance(val, str):
                # Accept comma-separated freeform entry from HTML inputs
                try:
                    json.loads(val)           # already valid JSON
                    setattr(profile, key, val)
                except json.JSONDecodeError:
                    items = [v.strip() for v in val.split(',') if v.strip()]
                    setattr(profile, key, json.dumps(items))
        else:
            setattr(profile, key, val)

    profile.updated_at = datetime.utcnow()
    db.session.commit()
    return profile


# ─────────────────────────────────────────────────────────────────────────────
# DoctorProfile
# ─────────────────────────────────────────────────────────────────────────────

def get_doctor_profile(user_id: int) -> DoctorProfile | None:
    return DoctorProfile.query.filter_by(user_id=user_id).first()

def update_doctor_profile(user_id: int, data: dict) -> DoctorProfile:
    """
    Update (or create) a DoctorProfile.
    JSON list fields: qualifications, available_days.
    """
    _JSON_LIST_FIELDS = {'qualifications', 'available_days'}

    profile = DoctorProfile.query.filter_by(user_id=user_id).first()
    if not profile:
        profile = DoctorProfile(user_id=user_id)
        db.session.add(profile)

    for key, val in data.items():
        if not hasattr(profile, key):
            continue
        if key in _JSON_LIST_FIELDS:
            if isinstance(val, list):
                setattr(profile, key, json.dumps(val))
            elif isinstance(val, str):
                try:
                    json.loads(val)
                    setattr(profile, key, val)
                except json.JSONDecodeError:
                    items = [v.strip() for v in val.split(',') if v.strip()]
                    setattr(profile, key, json.dumps(items))
        else:
            setattr(profile, key, val)

    profile.updated_at = datetime.utcnow()
    db.session.commit()
    return profile


# ─────────────────────────────────────────────────────────────────────────────
# RBAC: Doctor ↔ Patient assignment  (Admin-only operations)
# ─────────────────────────────────────────────────────────────────────────────

def assign_patient_to_doctor(doctor_id: int, patient_id: int,
                              requesting_user: User) -> tuple[bool, str]:
    """
    Assign a patient to a doctor.
    Only admins may perform this action.
    Returns (success, message).
    """
    if requesting_user.role != 'admin':
        return False, "Permission denied. Only admins can assign patients."

    doctor = User.query.filter_by(id=doctor_id, role='doctor', is_active=True).first()
    if not doctor:
        return False, "Doctor not found or inactive."

    patient = User.query.filter_by(id=patient_id, role='patient', is_active=True).first()
    if not patient:
        return False, "Patient not found or inactive."

    # Ensure doctor has a DoctorProfile
    dp = get_doctor_profile(doctor_id)
    if not dp:
        dp = DoctorProfile(user_id=doctor_id)
        db.session.add(dp)
        db.session.flush()

    # Check not already assigned
    exists = db.session.execute(
        doctor_patients.select().where(
            doctor_patients.c.doctor_id == doctor_id,
            doctor_patients.c.patient_id == patient_id,
        )
    ).first()
    if exists:
        return False, "Patient already assigned to this doctor."

    db.session.execute(
        doctor_patients.insert().values(doctor_id=doctor_id, patient_id=patient_id)
    )
    db.session.commit()
    return True, "Patient assigned successfully."


def unassign_patient_from_doctor(doctor_id: int, patient_id: int,
                                  requesting_user: User) -> tuple[bool, str]:
    """Remove a patient assignment. Admin-only."""
    if requesting_user.role != 'admin':
        return False, "Permission denied. Only admins can unassign patients."

    db.session.execute(
        doctor_patients.delete().where(
            doctor_patients.c.doctor_id == doctor_id,
            doctor_patients.c.patient_id == patient_id,
        )
    )
    db.session.commit()
    return True, "Patient unassigned successfully."


def get_assigned_patients(doctor_id: int) -> list[User]:
    """Return all patients assigned to a doctor."""
    rows = db.session.execute(
        doctor_patients.select().where(doctor_patients.c.doctor_id == doctor_id)
    ).fetchall()
    patient_ids = [r.patient_id for r in rows]
    if not patient_ids:
        return []
    return User.query.filter(User.id.in_(patient_ids), User.is_active == True).all()


def get_assigned_doctor(patient_id: int) -> User | None:
    """Return the doctor assigned to a patient (if any)."""
    row = db.session.execute(
        doctor_patients.select().where(doctor_patients.c.patient_id == patient_id)
    ).first()
    if not row:
        return None
    return User.query.get(row.doctor_id)


# ─────────────────────────────────────────────────────────────────────────────
# Doctor verification  (Admin-only)
# ─────────────────────────────────────────────────────────────────────────────

def verify_doctor(doctor_id: int, admin_user: User) -> tuple[bool, str]:
    """Mark a doctor profile as verified. Admin-only."""
    if admin_user.role != 'admin':
        return False, "Permission denied."
    dp = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    if not dp:
        return False, "Doctor profile not found."
    dp.is_verified = True
    dp.verified_at = datetime.utcnow()
    dp.verified_by = admin_user.id
    db.session.commit()
    return True, "Doctor verified."


def unverify_doctor(doctor_id: int, admin_user: User) -> tuple[bool, str]:
    if admin_user.role != 'admin':
        return False, "Permission denied."
    dp = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    if not dp:
        return False, "Doctor profile not found."
    dp.is_verified = False
    dp.verified_at = None
    dp.verified_by = None
    db.session.commit()
    return True, "Doctor verification removed."

# ══════════════════════════════════════════════════════════════════════════════
# ADD THESE FUNCTIONS to services/user_service.py
# (append at the bottom of the file)
# ══════════════════════════════════════════════════════════════════════════════

# Make sure these imports are at the top of user_service.py:
# from database.db import db, User, PatientProfile, DoctorProfile, patient_doctor_requests
# from sqlalchemy import text

from database.db import db, User, PatientProfile, DoctorProfile
from sqlalchemy import text


# ─── Choose-Doctor helpers ────────────────────────────────────────────────────

def get_verified_doctors():
    """Return all verified doctors with their profiles."""
    dps = DoctorProfile.query.filter_by(is_verified=True).all()
    doctor_ids = [dp.user_id for dp in dps]
    doctors = User.query.filter(
        User.id.in_(doctor_ids),
        User.is_active == True,
        User.role == 'doctor',
    ).all()
    profiles = {dp.user_id: dp for dp in dps}
    return doctors, profiles


def get_patient_doctor_assignment(patient_id: int):
    """
    Returns (assigned_doctor_user, assigned_doctor_profile, status)
    status: 'accepted' | 'pending' | None
    """
    row = db.session.execute(
        text(
            "SELECT doctor_id, status FROM patient_doctor_requests "
            "WHERE patient_id = :pid "
            "ORDER BY requested_at DESC LIMIT 1"
        ),
        {"pid": patient_id},
    ).fetchone()

    if not row:
        return None, None, None

    doctor = db.session.get(User, row.doctor_id)
    dp     = DoctorProfile.query.filter_by(user_id=row.doctor_id).first()
    return doctor, dp, row.status


def choose_doctor(patient_id: int, doctor_id: int) -> tuple[bool, str]:
    """
    Patient chooses a doctor.
    - Removes any existing assignment/request for this patient.
    - Inserts a new row with status='accepted' (auto-accept for simplicity;
      change to 'pending' if you want approval workflow).
    - Also syncs the admin-controlled doctor_patients table so the doctor
      dashboard immediately shows the patient.
    Returns (success, message).
    """
    doctor = db.session.get(User, doctor_id)
    if not doctor or doctor.role != 'doctor':
        return False, "Doctor not found."

    dp = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    if not dp or not dp.is_verified:
        return False, "Doctor is not verified."

    # Remove old request rows for this patient
    db.session.execute(
        text("DELETE FROM patient_doctor_requests WHERE patient_id = :pid"),
        {"pid": patient_id},
    )

    # Insert new assignment (status = 'accepted' → immediately visible to doctor)
    db.session.execute(
        text(
            "INSERT INTO patient_doctor_requests (patient_id, doctor_id, status, requested_at) "
            "VALUES (:pid, :did, 'accepted', datetime('now'))"
        ),
        {"pid": patient_id, "did": doctor_id},
    )

    # ── Sync admin doctor_patients table ──────────────────────────────────────
    # Remove patient from any previous doctor's list
    db.session.execute(
        text("DELETE FROM doctor_patients WHERE patient_id = :pid"),
        {"pid": patient_id},
    )
    # Add to new doctor's list
    exists = db.session.execute(
        text(
            "SELECT 1 FROM doctor_patients WHERE doctor_id=:did AND patient_id=:pid"
        ),
        {"did": doctor_id, "pid": patient_id},
    ).fetchone()
    if not exists:
        db.session.execute(
            text(
                "INSERT INTO doctor_patients (doctor_id, patient_id) "
                "VALUES (:did, :pid)"
            ),
            {"did": doctor_id, "pid": patient_id},
        )

    db.session.commit()
    return True, f"Dr. {dp.full_name or doctor.username} is now your doctor!"


def remove_doctor_assignment(patient_id: int) -> tuple[bool, str]:
    """Remove the patient's current doctor assignment."""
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


def get_assigned_patients_for_doctor(doctor_id: int):
    """
    Returns patients assigned to this doctor via patient_doctor_requests.
    Used in doctor_dashboard to enforce RBAC — doctor sees ONLY these patients.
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


def get_all_specializations() -> list[str]:
    """Return unique specializations of verified doctors (for filter pills)."""
    dps = DoctorProfile.query.filter(
        DoctorProfile.is_verified == True,
        DoctorProfile.specialization.isnot(None),
        DoctorProfile.specialization != '',
    ).with_entities(DoctorProfile.specialization).distinct().all()
    return sorted({d.specialization for d in dps if d.specialization})