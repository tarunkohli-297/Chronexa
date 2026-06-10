# ai_engine/analyzer.py  — FIXED v4
# Fixes in this version (on top of v3):
#   1. _SYSTEM_MAP defined (was missing → NameError crash)
#   2. _SYSTEM_MAP covers ALL test names present in TEST_NAME_MAP / REFERENCE_RANGES
#      including absolute counts, ratios, and everything seen in real lab PDFs
#      (Mohini Devi 75yr female 7-page report, Dipti Chauhan 42yr male HbA1c)
#   3. No other routes/endpoints changed — only analyzer logic fixed

from __future__ import annotations
import json, re
from typing import Any
from groq import Groq
from dotenv import load_dotenv, find_dotenv
import os

load_dotenv(find_dotenv())
_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
_MODEL  = "llama-3.3-70b-versatile"

# ─────────────────────────────────────────────────────────────────────────────
# TEST NAME NORMALISATION MAP
# ─────────────────────────────────────────────────────────────────────────────
TEST_NAME_MAP: dict[str, str] = {
    'hb': 'Hemoglobin', 'haemoglobin': 'Hemoglobin', 'hemoglobin': 'Hemoglobin',
    'hemoglobin (hb)': 'Hemoglobin', 'haemoglobin (hb)': 'Hemoglobin', 'hgb': 'Hemoglobin',
    'rbc': 'RBC Count', 'rbc count': 'RBC Count', 'total rbc count': 'RBC Count',
    'total rbc': 'RBC Count', 'red blood cell': 'RBC Count', 'red blood cell count': 'RBC Count',
    'red blood cells': 'RBC Count', 'rbc count (rbc)': 'RBC Count',
    'wbc': 'WBC Count', 'wbc count': 'WBC Count', 'total wbc': 'WBC Count',
    'total wbc count': 'WBC Count', 'total leucocyte count': 'WBC Count', 'tlc': 'WBC Count',
    'total leukocyte count': 'WBC Count', 'leucocyte count': 'WBC Count',
    'leukocyte count': 'WBC Count', 'white blood cell count': 'WBC Count',
    'white blood cells': 'WBC Count', 'wbc count, total': 'WBC Count',
    'plt': 'Platelet Count', 'platelets': 'Platelet Count', 'platelet count': 'Platelet Count',
    'thrombocytes': 'Platelet Count', 'total platelet count': 'Platelet Count',
    'hct': 'Hematocrit', 'haematocrit': 'Hematocrit', 'hematocrit': 'Hematocrit',
    'pcv': 'Hematocrit', 'packed cell volume': 'Hematocrit', 'haematocrit (hct)': 'Hematocrit',
    'mcv': 'MCV', 'mean corpuscular volume': 'MCV',
    'mch': 'MCH', 'mean corpuscular hemoglobin': 'MCH', 'mean corpuscular haemoglobin': 'MCH',
    'mchc': 'MCHC', 'mean corpuscular hemoglobin concentration': 'MCHC',
    'rdw': 'RDW', 'rdw-cv': 'RDW', 'rdw cv': 'RDW', 'red cell distribution width': 'RDW',
    'neutrophils': 'Neutrophils', 'neutrophil': 'Neutrophils', 'pmn': 'Neutrophils', 'polymorphs': 'Neutrophils',
    'neutrophil-absolute count': 'Neutrophil Absolute', 'neutrophils-absolute count': 'Neutrophil Absolute',
    'neutrophil absolute count': 'Neutrophil Absolute',
    'lymphocytes': 'Lymphocytes', 'lymphocyte': 'Lymphocytes',
    'lymphocytes-absolute count': 'Lymphocyte Absolute', 'lymphocyte-absolute count': 'Lymphocyte Absolute',
    'lymphocyte absolute count': 'Lymphocyte Absolute',
    'monocytes': 'Monocytes', 'monocyte': 'Monocytes',
    'monocytes-absolute count': 'Monocyte Absolute', 'monocyte-absolute count': 'Monocyte Absolute',
    'monocyte absolute count': 'Monocyte Absolute',
    'eosinophils': 'Eosinophils', 'eosinophil': 'Eosinophils',
    'eosinophils-absolute count': 'Eosinophil Absolute', 'eosinophil-absolute count': 'Eosinophil Absolute',
    'eosinophil absolute count': 'Eosinophil Absolute',
    'basophils': 'Basophils', 'basophil': 'Basophils',
    'basophils-absolute count': 'Basophil Absolute', 'basophil-absolute count': 'Basophil Absolute',
    'basophil absolute count': 'Basophil Absolute',
    'esr': 'ESR', 'erythrocyte sedimentation rate': 'ESR', 'sed rate': 'ESR',
    'erythrocyte sedimentation rate (esr)': 'ESR',
    'glucose': 'Fasting Glucose', 'fasting glucose': 'Fasting Glucose',
    'blood sugar': 'Fasting Glucose', 'blood glucose': 'Fasting Glucose',
    'fbs': 'Fasting Glucose', 'fasting blood sugar': 'Fasting Glucose',
    'pp glucose': 'PP Glucose', 'post prandial glucose': 'PP Glucose', 'ppbs': 'PP Glucose',
    'postprandial glucose': 'PP Glucose',
    'random blood sugar': 'Random Glucose', 'rbs': 'Random Glucose',
    'hba1c': 'HbA1c', 'glycosylated hemoglobin': 'HbA1c', 'glycated hemoglobin': 'HbA1c',
    'a1c': 'HbA1c', 'ghb/hba1c': 'HbA1c', 'glycosylated hemoglobin(ghb/hba1c)': 'HbA1c',
    'glycosylated haemoglobin': 'HbA1c', 'glycosylated hemoglobin (hba1c)': 'HbA1c',
    'mean blood glucose': 'Mean Blood Glucose', 'estimated average glucose': 'Mean Blood Glucose',
    'mean plasma glucose': 'Mean Blood Glucose',
    'sgpt': 'ALT', 'alt': 'ALT', 'alanine transaminase': 'ALT', 'alt/sgpt': 'ALT',
    'alanine transaminase (alt/sgpt)': 'ALT',
    'sgot': 'AST', 'ast': 'AST', 'aspartate transaminase': 'AST', 'ast/sgot': 'AST',
    'aspartate aminotransferase (sgot)': 'AST',
    'alp': 'ALP', 'alkaline phosphatase': 'ALP', 'alkaline phosphatase (alp)': 'ALP',
    'ggt': 'GGT', 'gamma glutamyl transferase': 'GGT', 'gamma-gt': 'GGT',
    'gamma glutamyl transferase (ggt)': 'GGT',
    'bilirubin': 'Bilirubin Total', 'bilirubin total': 'Bilirubin Total', 'total bilirubin': 'Bilirubin Total',
    'direct bilirubin': 'Bilirubin Direct', 'bilirubin direct': 'Bilirubin Direct',
    'indirect bilirubin': 'Bilirubin Indirect', 'bilirubin indirect': 'Bilirubin Indirect',
    'albumin': 'Albumin', 'serum albumin': 'Albumin',
    'protein total': 'Total Protein', 'total protein': 'Total Protein',
    'globulin': 'Globulin', 'serum globulin': 'Globulin',
    'a/g ratio': 'A/G Ratio', 'albumin/globulin ratio': 'A/G Ratio',
    'albumin / globulin ratio': 'A/G Ratio',
    'creatinine': 'Creatinine', 'serum creatinine': 'Creatinine', 's. creatinine': 'Creatinine',
    'urea': 'Urea', 'serum urea': 'Urea', 'blood urea': 'Urea',
    'bun': 'BUN', 'blood urea nitrogen': 'BUN',
    'uric acid': 'Uric Acid', 'serum uric acid': 'Uric Acid',
    'gfr': 'eGFR', 'egfr': 'eGFR', 'estimated gfr': 'eGFR', 'glomerular filtration rate': 'eGFR',
    'gfr by mdrd formula': 'eGFR', 'gfr (mdrd)': 'eGFR',
    'sodium': 'Sodium', 'serum sodium': 'Sodium', 'sodium (na)': 'Sodium',
    'potassium': 'Potassium', 'serum potassium': 'Potassium', 'potassium (k)': 'Potassium',
    'chloride': 'Chloride', 'serum chloride': 'Chloride', 'chloride(cl)': 'Chloride',
    'bicarbonate': 'Bicarbonate', 'hco3': 'Bicarbonate',
    'calcium': 'Calcium', 'serum calcium': 'Calcium',
    'phosphorus': 'Phosphorus', 'phosphate': 'Phosphorus', 'inorganic phosphorus': 'Phosphorus',
    'magnesium': 'Magnesium', 'serum magnesium': 'Magnesium',
    'cholesterol': 'Total Cholesterol', 'total cholesterol': 'Total Cholesterol',
    's. cholesterol': 'Total Cholesterol', 'cholesterol total': 'Total Cholesterol',
    'cholesterol total': 'Total Cholesterol',
    'hdl': 'HDL Cholesterol', 'hdl cholesterol': 'HDL Cholesterol', 'hdl-c': 'HDL Cholesterol',
    'cholesterol hdl': 'HDL Cholesterol',
    'ldl': 'LDL Cholesterol', 'ldl cholesterol': 'LDL Cholesterol', 'ldl-c': 'LDL Cholesterol',
    'cholesterol - ldl': 'LDL Cholesterol', 'cholesterol ldl': 'LDL Cholesterol',
    'triglycerides': 'Triglycerides', 'tg': 'Triglycerides', 'triglyceride': 'Triglycerides',
    'vldl': 'VLDL', 'vldl cholesterol': 'VLDL', 'cholesterol vldl': 'VLDL',
    'non hdl cholesterol': 'Non-HDL Cholesterol', 'non-hdl cholesterol': 'Non-HDL Cholesterol',
    'tsh': 'TSH', 'thyroid stimulating hormone': 'TSH', 'thyrotropin': 'TSH',
    'thyroid stimulating hormone (tsh)': 'TSH',
    't3': 'T3', 'triiodothyronine': 'T3', 'tt3': 'T3', 'total t3': 'T3',
    'tri-iodothyronine total (tt3)': 'T3',
    't4': 'T4', 'thyroxine': 'T4', 'tt4': 'T4', 'total t4': 'T4',
    'thyroxine - total (tt4)': 'T4',
    'free t3': 'Free T3', 'ft3': 'Free T3', 'free triiodothyronine': 'Free T3',
    'free t4': 'Free T4', 'ft4': 'Free T4', 'free thyroxine': 'Free T4',
    'vitamin d': 'Vitamin D', '25-hydroxy vitamin d': 'Vitamin D',
    '25 - hydroxy vitamin d': 'Vitamin D', '25(oh)d': 'Vitamin D', 'vitamin d3': 'Vitamin D',
    '25 - hydroxy vitamin d- serum': 'Vitamin D', '25-hydroxy vitamin d- serum': 'Vitamin D',
    'vitamin b12': 'Vitamin B12', 'cyanocobalamin': 'Vitamin B12', 'vit b12': 'Vitamin B12',
    'vitamin - b12': 'Vitamin B12',
    'folate': 'Folate', 'folic acid': 'Folate',
    'iron': 'Iron', 'serum iron': 'Iron',
    'tibc': 'TIBC', 'total iron binding capacity': 'TIBC',
    'iron binding capacity - total (tibc)': 'TIBC',
    'transferrin': 'Transferrin', 'serum transferrin': 'Transferrin',
    'transferrin saturation': 'Transferrin Saturation', '% iron saturation': 'Transferrin Saturation',
    'ferritin': 'Ferritin', 'serum ferritin': 'Ferritin',
    'crp': 'CRP', 'c-reactive protein': 'CRP', 'c reactive protein': 'CRP',
    'hs-crp': 'hs-CRP', 'high sensitivity crp': 'hs-CRP', 'hs crp': 'hs-CRP',
    'ldh': 'LDH', 'lactate dehydrogenase': 'LDH',
    'ck-mb': 'CK-MB', 'ck mb': 'CK-MB',
    'troponin i': 'Troponin I', 'troponin t': 'Troponin T',
    'urine protein': 'Urine Protein',
    'microalbumin': 'Microalbumin', 'urine microalbumin': 'Microalbumin',
}

# ─────────────────────────────────────────────────────────────────────────────
# REFERENCE RANGES
# ─────────────────────────────────────────────────────────────────────────────
REFERENCE_RANGES: dict[str, dict] = {
    'Hemoglobin':           {'male': (13.0, 17.5),  'female': (12.0, 15.5),  'unit': 'g/dL',          'crit_low': 7.0,   'crit_high': 20.0},
    'RBC Count':            {'male': (4.5, 5.9),    'female': (3.8, 5.2),    'unit': '10^12/L',       'crit_low': 2.5,   'crit_high': 7.0},
    'WBC Count':            {'male': (4.0, 11.0),   'female': (4.0, 11.0),   'unit': '10^9/L',        'crit_low': 2.0,   'crit_high': 30.0},
    'Platelet Count':       {'male': (150, 410),    'female': (150, 410),    'unit': '10^9/L',        'crit_low': 50,    'crit_high': 1000},
    'Hematocrit':           {'male': (40, 52),      'female': (36, 46),      'unit': '%',             'crit_low': 18,    'crit_high': 60},
    'MCV':                  {'male': (83, 101),     'female': (83, 101),     'unit': 'fL',            'crit_low': 50,    'crit_high': 130},
    'MCH':                  {'male': (27, 33),      'female': (27, 33),      'unit': 'pg',            'crit_low': 15,    'crit_high': 45},
    'MCHC':                 {'male': (31.5, 34.5),  'female': (31.5, 34.5),  'unit': 'g/dL',          'crit_low': 25,    'crit_high': 40},
    'RDW':                  {'male': (11.5, 14.5),  'female': (11.5, 14.5),  'unit': '%',             'crit_low': 8,     'crit_high': 25},
    'Neutrophils':          {'male': (40, 70),      'female': (40, 70),      'unit': '%',             'crit_low': 10,    'crit_high': 90},
    'Neutrophil Absolute':  {'male': (2.0, 7.0),    'female': (2.0, 7.0),    'unit': '10^9/L',        'crit_low': 0.5,   'crit_high': 20},
    'Lymphocytes':          {'male': (20, 40),      'female': (20, 40),      'unit': '%',             'crit_low': 5,     'crit_high': 60},
    'Lymphocyte Absolute':  {'male': (1.0, 3.0),    'female': (1.0, 3.0),    'unit': '10^9/L',        'crit_low': 0.3,   'crit_high': 8},
    'Monocytes':            {'male': (2, 10),       'female': (2, 10),       'unit': '%',             'crit_low': -1,    'crit_high': 25},
    'Monocyte Absolute':    {'male': (0.2, 1.0),    'female': (0.2, 1.0),    'unit': '10^9/L',        'crit_low': -1,    'crit_high': 3},
    'Eosinophils':          {'male': (1, 6),        'female': (1, 6),        'unit': '%',             'crit_low': -1,    'crit_high': 20},
    'Eosinophil Absolute':  {'male': (0.02, 0.5),   'female': (0.02, 0.5),   'unit': '10^9/L',        'crit_low': -1,    'crit_high': 2},
    'Basophils':            {'male': (0, 2),        'female': (0, 2),        'unit': '%',             'crit_low': -1,    'crit_high': 5},
    'Basophil Absolute':    {'male': (0.0, 0.3),    'female': (0.0, 0.3),    'unit': '10^9/L',        'crit_low': -1,    'crit_high': 1},
    'ESR':                  {'male': (0, 15),       'female': (0, 20),       'unit': 'mm/hr',         'crit_low': -1,    'crit_high': 120},
    'Fasting Glucose':      {'male': (70, 100),     'female': (70, 100),     'unit': 'mg/dL',         'crit_low': 40,    'crit_high': 500},
    'PP Glucose':           {'male': (70, 140),     'female': (70, 140),     'unit': 'mg/dL',         'crit_low': 40,    'crit_high': 500},
    'Random Glucose':       {'male': (70, 140),     'female': (70, 140),     'unit': 'mg/dL',         'crit_low': 40,    'crit_high': 500},
    'HbA1c':                {'male': (4.0, 5.6),    'female': (4.0, 5.6),    'unit': '%',             'crit_low': 2.0,   'crit_high': 15.0},
    'Mean Blood Glucose':   {'male': (70, 154),     'female': (70, 154),     'unit': 'mg/dL',         'crit_low': 40,    'crit_high': 600},
    'ALT':                  {'male': (7, 40),       'female': (0, 34),       'unit': 'U/L',           'crit_low': -1,    'crit_high': 1000},
    'AST':                  {'male': (10, 40),      'female': (11, 34),      'unit': 'U/L',           'crit_low': -1,    'crit_high': 1000},
    'ALP':                  {'male': (44, 147),     'female': (44, 147),     'unit': 'U/L',           'crit_low': -1,    'crit_high': 2000},
    'GGT':                  {'male': (8, 61),       'female': (12, 64),      'unit': 'U/L',           'crit_low': -1,    'crit_high': 1000},
    'Bilirubin Total':      {'male': (0.2, 1.2),    'female': (0.2, 1.2),    'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 20},
    'Bilirubin Direct':     {'male': (0.0, 0.5),    'female': (0.0, 0.5),    'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 10},
    'Bilirubin Indirect':   {'male': (0.1, 1.0),    'female': (0.1, 1.0),    'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 15},
    'Albumin':              {'male': (3.5, 5.0),    'female': (3.2, 4.6),    'unit': 'g/dL',          'crit_low': 1.5,   'crit_high': 6},
    'Total Protein':        {'male': (6.3, 8.2),    'female': (6.4, 8.3),    'unit': 'g/dL',          'crit_low': 3.5,   'crit_high': 12},
    'Globulin':             {'male': (2.0, 3.5),    'female': (2.5, 3.8),    'unit': 'g/dL',          'crit_low': 1.0,   'crit_high': 7},
    'A/G Ratio':            {'male': (1.0, 2.2),    'female': (1.0, 2.1),    'unit': '',              'crit_low': 0.5,   'crit_high': 4},
    'Creatinine':           {'male': (0.7, 1.3),    'female': (0.4, 1.5),    'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 10},
    'Urea':                 {'male': (15, 40),      'female': (21, 43),      'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 300},
    'BUN':                  {'male': (7, 20),       'female': (7, 20),       'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 200},
    'Uric Acid':            {'male': (3.5, 7.2),    'female': (2.6, 6.0),    'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 20},
    'eGFR':                 {'male': (60, 120),     'female': (60, 120),     'unit': 'mL/min/1.73m²', 'crit_low': 15,    'crit_high': 200},
    'Sodium':               {'male': (135, 145),    'female': (135, 145),    'unit': 'mmol/L',        'crit_low': 120,   'crit_high': 160},
    'Potassium':            {'male': (3.5, 5.1),    'female': (3.5, 5.1),    'unit': 'mmol/L',        'crit_low': 2.5,   'crit_high': 6.5},
    'Chloride':             {'male': (98, 107),     'female': (98, 107),     'unit': 'mmol/L',        'crit_low': 80,    'crit_high': 120},
    'Bicarbonate':          {'male': (22, 29),      'female': (22, 29),      'unit': 'mmol/L',        'crit_low': 10,    'crit_high': 40},
    'Calcium':              {'male': (8.5, 10.5),   'female': (8.8, 10.1),   'unit': 'mg/dL',         'crit_low': 6.0,   'crit_high': 14},
    'Phosphorus':           {'male': (2.5, 4.5),    'female': (2.5, 4.5),    'unit': 'mg/dL',         'crit_low': 1.0,   'crit_high': 9},
    'Magnesium':            {'male': (1.7, 2.2),    'female': (1.7, 2.2),    'unit': 'mg/dL',         'crit_low': 0.5,   'crit_high': 5},
    'Total Cholesterol':    {'male': (0, 200),      'female': (0, 200),      'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 600},
    'HDL Cholesterol':      {'male': (40, 200),     'female': (35, 200),     'unit': 'mg/dL',         'crit_low': 20,    'crit_high': 200},
    'LDL Cholesterol':      {'male': (0, 100),      'female': (0, 100),      'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 400},
    'Triglycerides':        {'male': (0, 150),      'female': (0, 150),      'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 1500},
    'VLDL':                 {'male': (7, 40),       'female': (7, 40),       'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 300},
    'Non-HDL Cholesterol':  {'male': (0, 130),      'female': (0, 130),      'unit': 'mg/dL',         'crit_low': -1,    'crit_high': 400},
    'TSH':                  {'male': (0.5, 5.0),    'female': (0.5, 8.9),    'unit': 'µIU/mL',        'crit_low': 0.01,  'crit_high': 50},
    'T3':                   {'male': (80, 200),     'female': (35, 193),     'unit': 'ng/dL',         'crit_low': 20,    'crit_high': 400},
    'T4':                   {'male': (5.0, 12.0),   'female': (5.0, 10.7),   'unit': 'µg/dL',         'crit_low': 1.0,   'crit_high': 25},
    'Free T3':              {'male': (2.3, 4.2),    'female': (2.3, 4.2),    'unit': 'pg/mL',         'crit_low': 0.5,   'crit_high': 10},
    'Free T4':              {'male': (0.8, 1.8),    'female': (0.8, 1.8),    'unit': 'ng/dL',         'crit_low': 0.2,   'crit_high': 5},
    'Vitamin D':            {'male': (20, 100),     'female': (20, 100),     'unit': 'ng/mL',         'crit_low': 5,     'crit_high': 200},
    'Vitamin B12':          {'male': (187, 883),    'female': (187, 883),    'unit': 'pg/mL',         'crit_low': 100,   'crit_high': 2000},
    'Folate':               {'male': (3.1, 20.5),   'female': (3.1, 20.5),   'unit': 'ng/mL',         'crit_low': 1.0,   'crit_high': 50},
    'Iron':                 {'male': (60, 170),     'female': (50, 170),     'unit': 'µg/dL',         'crit_low': 10,    'crit_high': 400},
    'TIBC':                 {'male': (250, 450),    'female': (250, 450),    'unit': 'µg/dL',         'crit_low': 100,   'crit_high': 700},
    'Transferrin':          {'male': (176, 340),    'female': (176, 280),    'unit': 'mg/dL',         'crit_low': 100,   'crit_high': 600},
    'Transferrin Saturation': {'male': (20, 50),    'female': (15, 50),      'unit': '%',             'crit_low': 5,     'crit_high': 100},
    'Ferritin':             {'male': (12, 300),     'female': (12, 150),     'unit': 'ng/mL',         'crit_low': 5,     'crit_high': 1000},
    'CRP':                  {'male': (0, 5),        'female': (0, 5),        'unit': 'mg/L',          'crit_low': -1,    'crit_high': 300},
    'hs-CRP':               {'male': (0, 1.0),      'female': (0, 1.0),      'unit': 'mg/L',          'crit_low': -1,    'crit_high': 100},
    'LDH':                  {'male': (140, 280),    'female': (140, 280),    'unit': 'U/L',           'crit_low': -1,    'crit_high': 2000},
    'CK-MB':                {'male': (0, 25),       'female': (0, 25),       'unit': 'U/L',           'crit_low': -1,    'crit_high': 500},
    'Microalbumin':         {'male': (0, 30),       'female': (0, 30),       'unit': 'mg/L',          'crit_low': -1,    'crit_high': 3000},
}


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM MAP  ← THE MISSING PIECE (was causing the NameError crash)
# Maps every test name (normalized) to a clinical system category.
# Covers all entries in REFERENCE_RANGES + absolute count variants.
# ─────────────────────────────────────────────────────────────────────────────
_SYSTEM_MAP: dict[str, list[str]] = {
    'Blood': [
        'Hemoglobin', 'RBC Count', 'WBC Count', 'Platelet Count', 'Hematocrit',
        'MCV', 'MCH', 'MCHC', 'RDW',
        'Neutrophils', 'Neutrophil Absolute',
        'Lymphocytes', 'Lymphocyte Absolute',
        'Monocytes', 'Monocyte Absolute',
        'Eosinophils', 'Eosinophil Absolute',
        'Basophils', 'Basophil Absolute',
        'ESR',
    ],
    'Glucose / Diabetes': [
        'Fasting Glucose', 'PP Glucose', 'Random Glucose',
        'HbA1c', 'Mean Blood Glucose',
    ],
    'Liver': [
        'ALT', 'AST', 'ALP', 'GGT',
        'Bilirubin Total', 'Bilirubin Direct', 'Bilirubin Indirect',
        'Albumin', 'Total Protein', 'Globulin', 'A/G Ratio',
    ],
    'Kidney': [
        'Creatinine', 'Urea', 'BUN', 'Uric Acid', 'eGFR', 'Microalbumin',
    ],
    'Electrolytes': [
        'Sodium', 'Potassium', 'Chloride', 'Bicarbonate',
        'Calcium', 'Phosphorus', 'Magnesium',
    ],
    'Lipids': [
        'Total Cholesterol', 'HDL Cholesterol', 'LDL Cholesterol',
        'Triglycerides', 'VLDL', 'Non-HDL Cholesterol',
    ],
    'Thyroid': [
        'TSH', 'T3', 'T4', 'Free T3', 'Free T4',
    ],
    'Vitamins & Minerals': [
        'Vitamin D', 'Vitamin B12', 'Folate',
        'Iron', 'TIBC', 'Transferrin', 'Transferrin Saturation', 'Ferritin',
    ],
    'Inflammation / Cardiac': [
        'CRP', 'hs-CRP', 'LDH', 'CK-MB', 'Troponin I', 'Troponin T',
    ],
}


# ─────────────────────────────────────────────────────────────────────────────
# HELPER — categorise results by clinical system
# ─────────────────────────────────────────────────────────────────────────────
def _categorize_systems(results: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in results:
        placed = False
        for sys_name, tests in _SYSTEM_MAP.items():
            if r['test_name'] in tests:
                out.setdefault(sys_name, []).append(r)
                placed = True
                break
        if not placed:
            # Graceful fallback — unknown tests go to 'Other'
            out.setdefault('Other', []).append(r)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# NAME NORMALISATION
# ─────────────────────────────────────────────────────────────────────────────
def normalize_test_name(name: str) -> str:
    key = name.lower().strip()
    if key in TEST_NAME_MAP:
        return TEST_NAME_MAP[key]
    best_match, best_len = None, 0
    for k, v in TEST_NAME_MAP.items():
        if (k in key or key in k) and len(k) > best_len:
            best_match, best_len = v, len(k)
    return best_match if best_match else name.strip().title()


# ─────────────────────────────────────────────────────────────────────────────
# VALUE CLASSIFICATION  (with age-specific adjustments)
# ─────────────────────────────────────────────────────────────────────────────
def classify_value(test_name: str, value: float,
                   gender: str = 'male', age: int = 30) -> tuple[str, str, dict | None]:
    std_name = normalize_test_name(test_name)
    ref = REFERENCE_RANGES.get(std_name)
    if ref is None:
        return 'normal', 'N/A', None

    gk  = 'female' if str(gender).lower() in ('female', 'f') else 'male'
    low, high = ref[gk]

    # ── Age-specific adjustments ──────────────────────────────────────────
    if age >= 65:
        if std_name == 'ESR':
            # Westergren: male=age/2, female=(age+10)/2
            # 75yr female → (75+10)/2 = 42.5 → ESR 26 = NORMAL
            high = age / 2 if gk == 'male' else (age + 10) / 2
        elif std_name == 'ALP':
            # Elderly bone remodelling raises ALP; lab range 110-310
            low, high = 110, 310
        elif std_name == 'eGFR':
            # MDRD-based mild GFR reduction acceptable in elderly
            low = 52
        elif std_name in ('Hematocrit', 'Hemoglobin'):
            low *= 0.92   # ~8% lower acceptable
        elif std_name == 'Albumin':
            low = 3.2
        elif std_name == 'Total Protein':
            low = 6.0
    elif age < 18:
        low  *= 0.85
        high *= 1.10

    crit_low  = ref.get('crit_low',  low  * 0.5)
    crit_high = ref.get('crit_high', high * 2)
    unit      = ref.get('unit', '')

    def _fmt(v: float) -> str:
        return str(int(v)) if v == int(v) else f"{v:.1f}"

    ref_range_str = f"{_fmt(low)}-{_fmt(high)} {unit}".strip()

    if crit_low >= 0 and value <= crit_low:
        return 'critical', ref_range_str, ref
    if value >= crit_high:
        return 'critical', ref_range_str, ref
    if value < low:
        return 'low', ref_range_str, ref
    if value > high:
        return 'high', ref_range_str, ref
    return 'normal', ref_range_str, ref


# ─────────────────────────────────────────────────────────────────────────────
# NORMALISE RAW OCR VALUES
# ─────────────────────────────────────────────────────────────────────────────
def normalize_values(raw_values: list[dict], gender: str = 'male',
                     age: int = 30) -> list[dict]:
    normalized = []
    seen: set[str] = set()
    for item in raw_values:
        try:
            value = float(str(item.get('raw_value', '')).replace(',', '').strip())
        except (ValueError, TypeError):
            continue
        std_name = normalize_test_name(item.get('test_name', ''))
        if std_name in seen:
            continue
        seen.add(std_name)
        ocr_conf = item.get('ocr_confidence', 'high')
        if ocr_conf == 'low':
            ref      = REFERENCE_RANGES.get(std_name)
            gk       = 'female' if str(gender).lower() in ('f', 'female') else 'male'
            unit     = item.get('unit') or (ref.get('unit', '') if ref else '')
            ref_range = item.get('normal_range') or (
                f"{ref[gk][0]}-{ref[gk][1]} {ref.get('unit','')}" if ref else 'N/A'
            )
            status = 'critical'
        else:
            status, ref_range, ref_dict = classify_value(std_name, value, gender, age)
            unit      = item.get('unit') or (ref_dict.get('unit', '') if ref_dict else '')
            ref_range = item.get('normal_range') or ref_range
        entry = {
            'test_name':    std_name,
            'value':        value,
            'unit':         unit,
            'normal_range': ref_range,
            'status':       status,
            'raw_value':    item.get('raw_value', ''),
        }
        if ocr_conf not in ('high', 'unknown'):
            entry['ocr_confidence'] = ocr_conf
            entry['ocr_note']       = item.get('ocr_note', '')
        normalized.append(entry)
    return normalized


# ─────────────────────────────────────────────────────────────────────────────
# CONDITION DETECTION
# ─────────────────────────────────────────────────────────────────────────────
CONDITION_RULES: dict[str, list[list[tuple]]] = {
    'Anaemia (mild)':                           [[('Hemoglobin', '>=', 10.0), ('Hemoglobin', '<', 12.0)]],
    'Anaemia (moderate-severe)':                [[('Hemoglobin', '<', 10.0)]],
    'Microcytic Anaemia (Iron Deficiency)':     [[('Hemoglobin', '<', 12.0), ('MCV', '<', 80)]],
    'Macrocytic Anaemia (B12/Folate pattern)':  [[('Hemoglobin', '<', 12.0), ('MCV', '>', 100)]],
    'Thrombocytopenia':                         [[('Platelet Count', '<', 150)]],
    'Thrombocytosis':                           [[('Platelet Count', '>', 410)]],
    'Leukocytosis':                             [[('WBC Count', '>', 11.0)]],
    'Leukopenia':                               [[('WBC Count', '<', 4.0)]],
    'Pre-diabetes':                             [[('Fasting Glucose', '>=', 100), ('Fasting Glucose', '<', 126)],
                                                 [('HbA1c', '>=', 5.7), ('HbA1c', '<', 6.5)]],
    'Diabetes Mellitus':                        [[('Fasting Glucose', '>=', 126)], [('HbA1c', '>=', 6.5)]],
    'Hypoglycaemia':                            [[('Fasting Glucose', '<', 70)]],
    'Dyslipidaemia – High LDL':                [[('LDL Cholesterol', '>', 100)]],
    'Dyslipidaemia – Low HDL':                 [[('HDL Cholesterol', '<', 35)]],
    'Hypertriglyceridaemia':                    [[('Triglycerides', '>', 150)]],
    'Hypercholesterolaemia':                    [[('Total Cholesterol', '>', 200)]],
    'Cardiovascular Risk – Metabolic Syndrome': [[('Total Cholesterol', '>', 200), ('Triglycerides', '>', 150), ('HDL Cholesterol', '<', 35)]],
    'Hypothyroidism':                           [[('TSH', '>', 8.9)]],
    'Hyperthyroidism':                          [[('TSH', '<', 0.4)]],
    'Elevated Liver Enzymes':                   [[('ALT', '>', 40), ('AST', '>', 40)]],
    'Liver Disease – Cholestasis':              [[('ALP', '>', 310), ('Bilirubin Total', '>', 1.2)]],
    'Low Serum Albumin':                        [[('Albumin', '<', 3.2)]],
    'Kidney Dysfunction':                       [[('Creatinine', '>', 1.5)], [('eGFR', '<', 52)]],
    'Hyperuricaemia (Gout risk)':               [[('Uric Acid', '>', 7.2)]],
    'Hyponatraemia':                            [[('Sodium', '<', 135)]],
    'Hypokalaemia':                             [[('Potassium', '<', 3.5)]],
    'Hyperkalaemia':                            [[('Potassium', '>', 5.1)]],
    'Vitamin D Deficiency':                     [[('Vitamin D', '<', 20)]],
    'Vitamin D Insufficiency':                  [[('Vitamin D', '>=', 20), ('Vitamin D', '<', 30)]],
    'Vitamin B12 Deficiency':                   [[('Vitamin B12', '<', 200)]],
    'Iron Deficiency':                          [[('Iron', '<', 60)], [('Ferritin', '<', 12)]],
    'Iron Deficiency Anaemia':                  [[('Hemoglobin', '<', 12.0), ('Iron', '<', 60)],
                                                 [('Hemoglobin', '<', 12.0), ('Ferritin', '<', 12)]],
    'Elevated CRP (Inflammation)':              [[('CRP', '>', 5)], [('hs-CRP', '>', 3)]],
}


def detect_conditions(normalized: list[dict], gender: str = 'male') -> list[str]:
    val_map = {r['test_name']: r['value'] for r in normalized}
    def _eval(test, op, threshold):
        v = val_map.get(test)
        if v is None: return False
        return {'<': v<threshold, '>': v>threshold, '<=': v<=threshold, '>=': v>=threshold}.get(op, False)
    detected = []
    for condition, rule_groups in CONDITION_RULES.items():
        for group in rule_groups:
            if all(_eval(*rule) for rule in group):
                detected.append(condition)
                break
    return detected


# ─────────────────────────────────────────────────────────────────────────────
# HEALTH SCORE & RISK LEVEL
# ─────────────────────────────────────────────────────────────────────────────
def compute_health_score(normalized: list[dict], conditions: list[str]) -> int:
    """
    Score formula (v3):
      Start at 100
      - Each critical test : -15 pts (capped at -30 total)
      - Each low/high test  : -5 pts  (capped at -25 total)
      - Each condition      : -4 pts  (capped at -20 total)
      Floor: 10

    Example: 75yr female, 4 abnormal (Hb, Hct, WBC, Na), 0 critical:
      100 - 0 - (4×5=20) - (5 conditions×4=20) = 60 → MODERATE
    """
    if not normalized:
        return 50
    n_critical = sum(1 for r in normalized if r['status'] == 'critical')
    n_abnormal = sum(1 for r in normalized if r['status'] in ('low', 'high'))
    critical_penalty  = min(n_critical * 15, 30)
    abnormal_penalty  = min(n_abnormal * 5,  25)
    condition_penalty = min(len(conditions) * 4, 20)
    return max(10, min(100, 100 - critical_penalty - abnormal_penalty - condition_penalty))


def compute_risk_level(normalized: list[dict], conditions: list[str], score: int) -> str:
    critical_count = sum(1 for r in normalized if r['status'] == 'critical')
    if critical_count >= 1 or score < 45:
        return 'HIGH'
    abnormal_count = sum(1 for r in normalized if r['status'] != 'normal')
    if abnormal_count >= 3 or len(conditions) >= 2 or score < 70:
        return 'MODERATE'
    return 'LOW'


# ─────────────────────────────────────────────────────────────────────────────
# GROQ AI EXPLANATION + RECOMMENDATIONS
# ─────────────────────────────────────────────────────────────────────────────
_GROQ_ANALYSIS_SYSTEM = """You are a senior medical AI analyst for Chronexa.
Return a JSON object with exactly two keys:
{
  "explanation": "Under 200 words, plain English. Explain what the abnormal results mean and why the risk level is what it is. Mention specific findings.",
  "recommendations": ["8-12 personalized actionable items. Last: 'Consult a qualified doctor to review these results and get personalised treatment.' Second to last: 'This is AI-generated health insight — not a substitute for professional medical advice.'"]
}
Return ONLY valid JSON. No markdown, no preamble. Never prescribe dosages."""


def _groq_explanation_and_recommendations(
        normalized, conditions, score, risk, gender, age,
        profile_ctx: dict | None = None):
    """
    Call Groq for plain-English explanation + personalised recommendations.
    `profile_ctx` is the dict returned by PatientProfile.as_ai_context().
    """
    abnormals = [r for r in normalized if r['status'] != 'normal']
    val_lines = [
        f"{r['test_name']}: {r['value']} {r['unit']} (Range:{r['normal_range']}, {r['status'].upper()})"
        + (" ***ABNORMAL***" if r['status'] != 'normal' else "")
        for r in normalized
    ]

    # ── Build lifestyle / history block from profile_ctx ─────────────────
    profile_lines = []
    if profile_ctx:
        if profile_ctx.get('bmi'):
            profile_lines.append(f"BMI: {profile_ctx['bmi']}")
        if profile_ctx.get('smoking_status') and profile_ctx['smoking_status'] != 'never':
            profile_lines.append(f"Smoking: {profile_ctx['smoking_status']}")
        if profile_ctx.get('alcohol_status') and profile_ctx['alcohol_status'] != 'never':
            profile_lines.append(f"Alcohol: {profile_ctx['alcohol_status']}")
        if profile_ctx.get('activity_level'):
            profile_lines.append(f"Activity: {profile_ctx['activity_level']}")
        if profile_ctx.get('diet_type'):
            profile_lines.append(f"Diet: {profile_ctx['diet_type']}")
        if profile_ctx.get('sleep_hours'):
            profile_lines.append(f"Sleep: {profile_ctx['sleep_hours']}h/night")
        if profile_ctx.get('stress_level'):
            profile_lines.append(f"Stress: {profile_ctx['stress_level']}")
        if profile_ctx.get('systolic_bp') and profile_ctx.get('diastolic_bp'):
            profile_lines.append(f"BP: {profile_ctx['systolic_bp']}/{profile_ctx['diastolic_bp']} mmHg")
        if profile_ctx.get('existing_diseases'):
            profile_lines.append(f"Existing diseases: {', '.join(profile_ctx['existing_diseases'])}")
        if profile_ctx.get('chronic_conditions'):
            profile_lines.append(f"Chronic conditions: {', '.join(profile_ctx['chronic_conditions'])}")
        if profile_ctx.get('family_history'):
            profile_lines.append(f"Family history: {', '.join(profile_ctx['family_history'])}")
        if profile_ctx.get('current_medications'):
            profile_lines.append(f"Current medications: {', '.join(profile_ctx['current_medications'])}")
        if profile_ctx.get('allergies'):
            profile_lines.append(f"Allergies: {', '.join(profile_ctx['allergies'])}")

    lifestyle_block = ("\nPatient lifestyle & history:\n" + '\n'.join(profile_lines)) if profile_lines else ""

    prompt = (
            f"Patient: {gender}, age {age}\nScore:{score}/100 Risk:{risk}\n"
            f"Tests:{len(normalized)} ({len(abnormals)} abnormal)\n"
            f"Conditions: {', '.join(conditions) or 'None'}"
            + lifestyle_block + "\n\n"
            + '\n'.join(val_lines)
    )

    try:
        resp = _client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "system", "content": _GROQ_ANALYSIS_SYSTEM},
                      {"role": "user", "content": prompt}],
            temperature=0.2, max_tokens=1200,
        )
        raw = resp.choices[0].message.content.strip()
        if "```" in raw:
            raw = re.sub(r'```(?:json)?', '', raw).strip()
        s, e = raw.find('{'), raw.rfind('}') + 1
        if s == -1 or e <= s:
            raise ValueError("No JSON")
        parsed = json.loads(raw[s:e])
        expl = str(parsed.get('explanation', '')).strip()
        recos = [r for r in parsed.get('recommendations', []) if isinstance(r, str) and r.strip()]
        print(f"[Analyzer] Groq OK — {len(expl)} chars, {len(recos)} recs")
        return expl, recos
    except Exception as ex:
        print(f"[Analyzer] Groq failed: {ex} — fallback")
        return (_fallback_explanation(normalized, conditions, score, risk),
                _fallback_recommendations(conditions, normalized))


# ─────────────────────────────────────────────────────────────────────────────
# FALLBACK (when Groq is unavailable)
# ─────────────────────────────────────────────────────────────────────────────
def _fallback_explanation(normalized, conditions, score, risk):
    n  = len(normalized)
    na = sum(1 for r in normalized if r['status'] != 'normal')
    nc = sum(1 for r in normalized if r['status'] == 'critical')
    sys_map = _categorize_systems([r for r in normalized if r['status'] != 'normal'])
    parts = [f"{n} lab parameters analysed."]
    if na:
        parts.append(f"{na} outside normal range" + (f", {nc} critical." if nc else "."))
    if conditions:
        parts.append(f"Conditions: {', '.join(conditions)}.")
    if sys_map:
        parts.append(f"Systems affected: {', '.join(sys_map.keys())}.")
    parts.append(f"Score: {score}/100 | Risk: {risk}.")
    return ' '.join(parts)


_CONDITION_RECOS = {
    'Anaemia (mild)':              'Mild anaemia — increase iron-rich foods (spinach, lentils, jaggery). Recheck in 4-6 weeks.',
    'Anaemia (moderate-severe)':   'Significant anaemia — urgent haematology review. Investigate underlying cause.',
    'Leukopenia':                  'Low WBC — monitor for signs of infection. Repeat CBC in 2-4 weeks.',
    'Dyslipidaemia – Low HDL':    'Low HDL — increase aerobic exercise, reduce trans fats. Consider omega-3 supplementation.',
    'Hyponatraemia':               'Low sodium — monitor fluid intake. Seek medical review if symptomatic (confusion, weakness).',
    'Kidney Dysfunction':          'Reduced kidney function — stay hydrated, avoid NSAIDs. Nephrology review recommended.',
    'Vitamin D Deficiency':        'Vitamin D deficient — supplement with D3 2000-4000 IU/day. 15 min morning sunlight. Recheck in 3 months.',
    'Low Serum Albumin':           'Low albumin — ensure adequate protein intake. Check for malnutrition or liver/kidney disease.',
    'Diabetes Mellitus':           'Diabetes detected — monitor blood glucose regularly. Dietary modification and medical review essential.',
    'Pre-diabetes':                'Pre-diabetes range — reduce refined sugars, increase physical activity. Recheck HbA1c in 3 months.',
}

_GENERIC_RECOS = [
    'Maintain a balanced diet rich in fruits, vegetables, whole grains, and lean protein.',
    'Engage in age-appropriate moderate exercise (walking, yoga) — at least 30 minutes daily.',
    'Stay well hydrated — drink 2-3 litres of water daily.',
    'Get 7-8 hours of quality sleep each night.',
    'This is AI-generated health insight — not a substitute for professional medical advice.',
    'Consult a qualified doctor to review these results and get personalised treatment.',
]


def _fallback_recommendations(conditions, normalized):
    recos, seen = [], set()
    for c in conditions:
        r = _CONDITION_RECOS.get(c)
        if r and r not in seen:
            recos.append(r); seen.add(r)
    for g in _GENERIC_RECOS:
        if g not in seen:
            recos.append(g); seen.add(g)
    return recos[:12]


# ─────────────────────────────────────────────────────────────────────────────
# KEY FINDINGS, ALERTS, TREND ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────
def build_key_findings(normalized: list[dict], conditions: list[str]) -> list[str]:
    """Always returns plain strings for template rendering."""
    findings = []
    for r in normalized:
        if r['status'] == 'normal':
            continue
        findings.append(
            f"{r['test_name']} is {r['status'].upper()} at {r['value']} {r['unit']} "
            f"(reference: {r['normal_range']})"
        )
    for c in conditions:
        findings.append(f"Condition detected: {c}")
    return findings


def build_alerts(normalized: list[dict]) -> list[str]:
    return [
        f"CRITICAL — {r['test_name']}: {r['value']} {r['unit']} — requires immediate attention."
        for r in normalized if r['status'] == 'critical'
    ]


def build_trend_analysis(normalized: list[dict]) -> str:
    abnormals = [r for r in normalized if r['status'] != 'normal']
    if not abnormals:
        return "All measured parameters fall within normal reference ranges."
    systems = _categorize_systems(abnormals)
    parts   = [f"{sys}: {', '.join(t['test_name'] for t in tests)}" for sys, tests in systems.items()]
    return (f"Abnormalities across {len(systems)} system(s) — {'; '.join(parts)}. "
            "Trend analysis requires historical data. Recommend repeat testing in 3-6 months.")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ENTRY POINT — build_report
# ─────────────────────────────────────────────────────────────────────────────
def build_report(normalized: list[dict],
                 gender: str = 'male', age: int = 30,
                 profile_ctx: dict | None = None) -> dict:
    """
    Build the full analysis report dict.

    Call from your Flask route like:

        from database.db import PatientProfile
        profile = PatientProfile.query.filter_by(user_id=current_user.id).first()
        ctx     = profile.as_ai_context() if profile else None
        report  = build_report(normalized_values,
                               gender=profile.gender or 'male',
                               age=profile.age or 30,
                               profile_ctx=ctx)
    """
    # Profile context overrides bare gender/age when available
    if profile_ctx:
        gender = profile_ctx.get('gender') or gender
        age    = profile_ctx.get('age')    or age

    conditions     = detect_conditions(normalized, gender)
    score          = compute_health_score(normalized, conditions)
    risk           = compute_risk_level(normalized, conditions, score)
    abnormal_count = sum(1 for r in normalized if r['status'] != 'normal')
    systems        = list(_categorize_systems([r for r in normalized if r['status'] != 'normal']).keys())

    explanation, recommendations = _groq_explanation_and_recommendations(
        normalized, conditions, score, risk, gender, age,
        profile_ctx=profile_ctx,
    )

    return {
        'Health Score':         score,
        'Risk Level':           risk,
        'Abnormal Values':      abnormal_count,
        'Conditions Detected':  len(conditions),
        'Risk indicators':      systems,
        '_conditions':          conditions,
        'All Test Results':     [
            {'Test': r['test_name'], 'Value': str(r['value']),
             'Range': r['normal_range'], 'Status': r['status'].upper()}
            for r in normalized
        ],
        'Key Abnormal Findings': build_key_findings(normalized, conditions),
        'Trend Analysis':        build_trend_analysis(normalized),
        'Alerts':                build_alerts(normalized),
        'Explanation':           explanation,
        'Recommendations':       recommendations,
    }