"""
scripts/import_medicines.py
===========================
One-time script to import A_Z_medicines_dataset_of_India.xlsx → SQLite medicines table.

Usage (from project root):
    python scripts/import_medicines.py

Requirements:
    pip install openpyxl pandas

The dataset columns expected:
    id, name, price(₹), Is_discontinued, manufacturer_name,
    type, pack_size_label, short_composition1, short_composition2
"""

import os
import sys
import re

# Add project root to path so we can import app
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from app import app
from database.db import db, Medicine

DATASET_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'data', 'A_Z_medicines_dataset_of_India.xlsx'
)

BATCH_SIZE = 500   # rows per DB commit — keeps memory low


def _parse_price(val) -> float | None:
    """Extract float from price strings like '₹12.50', '12.5', NaN."""
    if pd.isna(val):
        return None
    s = str(val).replace('₹', '').replace(',', '').strip()
    try:
        return float(s)
    except ValueError:
        # e.g. "MRP ₹12.50" → extract first number
        m = re.search(r'[\d.]+', s)
        return float(m.group()) if m else None


def _parse_bool(val) -> bool:
    """Convert Is_discontinued to bool."""
    if pd.isna(val):
        return False
    s = str(val).strip().lower()
    return s in ('true', '1', 'yes')


def run_import():
    if not os.path.exists(DATASET_PATH):
        print(f"❌ Dataset not found: {DATASET_PATH}")
        print("   Make sure A_Z_medicines_dataset_of_India.xlsx is in the data/ folder.")
        sys.exit(1)

    print(f"📂 Loading dataset: {DATASET_PATH}")
    df = pd.read_excel(DATASET_PATH, dtype=str)

    # Normalise column names (strip spaces, lowercase)
    df.columns = [c.strip().lower().replace(' ', '_').replace('(₹)', '_inr') for c in df.columns]
    print(f"   Columns found: {list(df.columns)}")
    print(f"   Total rows   : {len(df):,}")

    # Map columns defensively
    col_map = {
        'name'           : ['name'],
        'price_inr'      : ['price_inr', 'price(₹)', 'price'],
        'is_discontinued': ['is_discontinued'],
        'manufacturer'   : ['manufacturer_name', 'manufacturer'],
        'med_type'       : ['type'],
        'pack_size'      : ['pack_size_label', 'pack_size'],
        'composition1'   : ['short_composition1'],
        'composition2'   : ['short_composition2'],
    }

    def _find_col(options):
        for opt in options:
            if opt in df.columns:
                return opt
        return None

    resolved = {k: _find_col(v) for k, v in col_map.items()}
    missing  = [k for k, v in resolved.items() if v is None and k == 'name']
    if missing:
        print(f"❌ Required columns missing: {missing}")
        print(f"   Available: {list(df.columns)}")
        sys.exit(1)

    with app.app_context():
        # Drop + recreate medicines table
        db.create_all()
        existing = Medicine.query.count()
        if existing > 0:
            ans = input(f"⚠️  medicines table already has {existing:,} rows. Re-import? [y/N] ")
            if ans.strip().lower() != 'y':
                print("Aborted.")
                return
            Medicine.query.delete()
            db.session.commit()
            print("   Cleared existing data.")

        print("⏳ Importing…")
        batch  = []
        total  = 0
        errors = 0

        for _, row in df.iterrows():
            def _get(field):
                col = resolved.get(field)
                return str(row[col]).strip() if col and not pd.isna(row.get(col, float('nan'))) else ''

            name = _get('name')
            if not name or name.lower() in ('nan', ''):
                errors += 1
                continue

            med = Medicine(
                name            = name,
                price_inr       = _parse_price(row.get(resolved.get('price_inr', ''), None)),
                is_discontinued = _parse_bool(row.get(resolved.get('is_discontinued', ''), None)),
                manufacturer    = _get('manufacturer') or None,
                med_type        = _get('med_type') or None,
                pack_size       = _get('pack_size') or None,
                composition1    = _get('composition1') or None,
                composition2    = _get('composition2') or None,
            )
            batch.append(med)
            total += 1

            if len(batch) >= BATCH_SIZE:
                db.session.bulk_save_objects(batch)
                db.session.commit()
                batch.clear()
                print(f"   ✓ {total:,} rows imported…", end='\r')

        if batch:
            db.session.bulk_save_objects(batch)
            db.session.commit()

        print(f"\n✅ Import complete: {total:,} medicines imported, {errors} rows skipped.")
        print(f"   Total in DB: {Medicine.query.count():,}")


if __name__ == '__main__':
    run_import()