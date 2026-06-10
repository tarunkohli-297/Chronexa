# services/auth_service.py
from werkzeug.security import generate_password_hash, check_password_hash
from database.db import db, User, PatientProfile, DoctorProfile
from functools import wraps
from flask_login import current_user
from flask import abort


# ─────────────────────────────────────────────────────────────────────────────
# Registration & authentication
# ─────────────────────────────────────────────────────────────────────────────

def register_user(username: str, email: str, password: str,
                  role: str = 'patient') -> tuple[User | None, str | None]:
    """
    Register a new user.
    - Patients get a PatientProfile created automatically.
    - Doctors get a DoctorProfile created automatically (unverified by default).
    Returns (user, error_message).  error_message is None on success.
    """
    if role not in ('patient', 'doctor', 'admin'):
        return None, "Invalid role."

    if User.query.filter_by(username=username).first():
        return None, "Username already taken."
    if User.query.filter_by(email=email).first():
        return None, "Email already registered."

    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
    )
    db.session.add(user)
    db.session.flush()   # get user.id before committing

    if role == 'patient':
        profile = PatientProfile(user_id=user.id, full_name=username)
        db.session.add(profile)

    elif role == 'doctor':
        dp = DoctorProfile(user_id=user.id, full_name=username, is_verified=False)
        db.session.add(dp)

    db.session.commit()
    return user, None


def authenticate_user(username_or_email: str,
                      password: str) -> tuple[User | None, str | None]:
    """
    Authenticate a user by username or email + password.
    Returns (user, error_message).  error_message is None on success.
    """
    user = (
        User.query.filter_by(username=username_or_email).first()
        or User.query.filter_by(email=username_or_email).first()
    )
    if not user:
        return None, "User not found."
    if not check_password_hash(user.password_hash, password):
        return None, "Incorrect password."
    if not user.is_active:
        return None, "Account is deactivated. Please contact support."
    return user, None


# ─────────────────────────────────────────────────────────────────────────────
# RBAC decorators
# ─────────────────────────────────────────────────────────────────────────────

def role_required(*roles):
    """
    Flask view decorator — aborts with 403 if current_user's role is not in
    the provided list.

    Usage::

        @app.route('/admin/panel')
        @login_required
        @role_required('admin')
        def admin_panel():
            ...

        @app.route('/review')
        @login_required
        @role_required('doctor', 'admin')
        def review():
            ...
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def admin_required(f):
    """Shorthand decorator — only admin may access."""
    return role_required('admin')(f)


def doctor_required(f):
    """Shorthand decorator — doctor or admin may access."""
    return role_required('doctor', 'admin')(f)


def patient_required(f):
    """Shorthand decorator — patient or admin may access."""
    return role_required('patient', 'admin')(f)


# ─────────────────────────────────────────────────────────────────────────────
# Helper: check verified doctor
# ─────────────────────────────────────────────────────────────────────────────

def is_verified_doctor(user: User) -> bool:
    """Return True if user is a doctor AND their profile is verified by an admin."""
    if user.role != 'doctor':
        return False
    dp = DoctorProfile.query.filter_by(user_id=user.id).first()
    return bool(dp and dp.is_verified)