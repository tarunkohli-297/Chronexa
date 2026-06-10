"""
migrate_db.py  —  Run ONCE to add new columns to existing Chronexa database.

Usage:
    cd C:\\Users\\TARUN\\PycharmProjects\\chronexaa
    python migrate_db.py

Safe to run multiple times — each ALTER TABLE is skipped if the column already exists.
"""

import sqlite3
import os

# ── Adjust this path if your DB file is elsewhere ────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), 'instance', 'chronexa.db')
# If that doesn't work, try:  DB_PATH = 'chronexa.db'  or  'instance/site.db'

# ── New columns: (table, column_name, column_definition) ─────────────────────
MIGRATIONS = [
    # ── PatientProfile new columns ──────────────────────────────────────────
    ('patient_profile', 'date_of_birth',       'DATE'),
    ('patient_profile', 'surgeries',           'TEXT DEFAULT "[]"'),
    ('patient_profile', 'chronic_conditions',  'TEXT DEFAULT "[]"'),
    ('patient_profile', 'current_medications', 'TEXT DEFAULT "[]"'),
    ('patient_profile', 'smoking_status',      'VARCHAR(20) DEFAULT "never"'),
    ('patient_profile', 'alcohol_status',      'VARCHAR(20) DEFAULT "never"'),
    ('patient_profile', 'activity_level',      'VARCHAR(20) DEFAULT "moderate"'),
    ('patient_profile', 'diet_type',           'VARCHAR(20) DEFAULT "omnivore"'),
    ('patient_profile', 'sleep_hours',         'FLOAT'),
    ('patient_profile', 'stress_level',        'VARCHAR(10) DEFAULT "medium"'),
    ('patient_profile', 'systolic_bp',         'INTEGER'),
    ('patient_profile', 'diastolic_bp',        'INTEGER'),
    ('patient_profile', 'resting_hr',          'INTEGER'),
    ('patient_profile', 'temperature',         'FLOAT'),

    # ── DoctorProfile table (created fresh if missing) ───────────────────────
    # handled separately below
]

CREATE_DOCTOR_PROFILE = """
CREATE TABLE IF NOT EXISTS doctor_profile (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id),
    full_name           VARCHAR(100),
    phone               VARCHAR(15),
    gender              VARCHAR(10),
    date_of_birth       DATE,
    specialization      VARCHAR(100),
    sub_specialization  VARCHAR(100),
    medical_license_no  VARCHAR(60),
    years_of_experience INTEGER,
    qualifications      TEXT DEFAULT '[]',
    hospital_affiliation VARCHAR(150),
    clinic_address      TEXT,
    consultation_fee    FLOAT,
    available_days      TEXT DEFAULT '[]',
    bio                 TEXT,
    is_verified         BOOLEAN DEFAULT 0,
    verified_at         DATETIME,
    verified_by         INTEGER REFERENCES users(id),
    updated_at          DATETIME
);
"""

CREATE_DOCTOR_PATIENTS = """
CREATE TABLE IF NOT EXISTS doctor_patients (
    doctor_id  INTEGER NOT NULL REFERENCES users(id),
    patient_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (doctor_id, patient_id)
);
"""


def get_existing_columns(cursor, table: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cursor.fetchall()}


def get_existing_tables(cursor) -> set[str]:
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return {row[0] for row in cursor.fetchall()}


def run():
    global DB_PATH
    if not os.path.exists(DB_PATH):
        # Try sibling path (no instance/ subfolder)
        alt = os.path.join(os.path.dirname(__file__), 'chronexa.db')
        if os.path.exists(alt):
            DB_PATH = alt
        else:
            print(f"❌  Database not found at:\n    {DB_PATH}\n    {alt}")
            print("    Edit DB_PATH at the top of this script.")
            return

    print(f"📂  Using database: {DB_PATH}\n")
    conn = sqlite3.connect(DB_PATH)
    cur  = conn.cursor()

    tables = get_existing_tables(cur)

    # ── 1. Add new columns to patient_profile ────────────────────────────────
    if 'patient_profile' in tables:
        existing = get_existing_columns(cur, 'patient_profile')
        for table, col, defn in MIGRATIONS:
            if table != 'patient_profile':
                continue
            if col in existing:
                print(f"  ✓ patient_profile.{col} already exists — skipped")
            else:
                cur.execute(f"ALTER TABLE patient_profile ADD COLUMN {col} {defn}")
                print(f"  ➕ Added patient_profile.{col}")
    else:
        print("  ⚠️  patient_profile table not found — skipping column migrations")

    # ── 2. Create doctor_profile if missing ──────────────────────────────────
    if 'doctor_profile' in tables:
        print("  ✓ doctor_profile table already exists — skipped")
    else:
        cur.execute(CREATE_DOCTOR_PROFILE)
        print("  ➕ Created doctor_profile table")

    # ── 3. Create doctor_patients (join table) if missing ────────────────────
    if 'doctor_patients' in tables:
        print("  ✓ doctor_patients table already exists — skipped")
    else:
        cur.execute(CREATE_DOCTOR_PATIENTS)
        print("  ➕ Created doctor_patients table")

    conn.commit()
    conn.close()
    print("\n✅  Migration complete. You can now start app.py normally.")


if __name__ == '__main__':
    run()