# 🏥 Chronexa — AI Health Intelligence Platform

> **Upload any pathology report. Get AI-powered insights, risk scores, and trend analysis — in plain language.**

---

## 📌 Overview

Chronexa is a full-stack Flask web application that uses AI to analyze medical lab reports. Patients upload PDF or image reports, and the system automatically extracts lab values via OCR, detects disease patterns, calculates a health score, generates personalized recommendations, and enables a bilingual (Hindi/English) AI chatbot — all in one unified platform.

---

## 🗂️ Project Structure

```
chronexa/
│
├── app.py                          # Main Flask application, all routes
│
├── database/
│   └── db.py                       # SQLAlchemy models (User, Report, AnalysisResult, etc.)
│
├── services/
│   ├── auth_service.py             # Registration, login, RBAC decorators
│   ├── report_service.py           # Full report processing pipeline
│   ├── user_service.py             # Patient/Doctor profile management
│   └── notification_service.py    # Alert read/unread management
│
├── ai_engine/
│   ├── analyzer.py                 # Core AI: OCR normalization, health scoring, Groq LLM
│   ├── ocr_engine.py               # PDF/image OCR via pdfplumber + Groq Vision
│   ├── chatbot_engine.py           # Groq LLaMA-powered bilingual chatbot
│   ├── disease_engine.py           # Pattern-based multi-disease detection
│   ├── recommendation_engine.py    # Personalized diet/lifestyle recommendations
│   ├── alert_engine.py             # Critical threshold detection and alerts
│   ├── explanation_engine.py       # Plain-language explanations for abnormal values
│   ├── health_score.py             # Health score wrapper (compatibility layer)
│   ├── risk_engine.py              # Overall risk level calculator
│   └── trend_engine.py             # Historical trend analysis
│
├── templates/
│   ├── login.html                  # Auth page (sign in + register tabs)
│   ├── home.html                   # Public landing page ← NEW
│   ├── patient_dashboard.html
│   ├── doctor_dashboard.html
│   ├── admin_dashboard.html
│   ├── upload_report.html
│   ├── report_view.html
│   ├── report_history.html
│   ├── health_lens.html
│   ├── medibot.html
│   ├── medications.html
│   ├── patient_profile.html
│   ├── choose_doctor.html
│   ├── compare_medicine.html
│   └── error.html
│
├── static/
│   └── uploads/                    # Uploaded report files
│
├── .env                            # GROQ_API_KEY, SECRET_KEY
├── requirements.txt
└── README.md
```

---

## ⚙️ Setup & Installation

### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/your-repo/chronexa.git
cd chronexa
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install flask flask-sqlalchemy werkzeug flask-login groq pdfplumber pymupdf pytesseract pillow python-dotenv
```

### 3. Configure Environment Variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=your_secret_key_here
```

Get a free Groq API key at: https://console.groq.com

### 4. Run the Application

```bash
python app.py
```

The app starts at `http://localhost:5000`.  
On first run, the database is auto-created and seeded with demo users.

---

## 🔐 Demo Credentials

| Role    | Username    | Password    |
|---------|-------------|-------------|
| Patient | `patient1`  | `patient123`|
| Doctor  | `dr_sharma` | `doctor123` |
| Admin   | `admin`     | `admin123`  |

---

## 🗺️ Page Flow

```
/ (home)
  └──> /login  ──> /patient/dashboard
                ──> /doctor/dashboard
                ──> /admin/dashboard
```

The `/` route now serves a public **landing page**. Users click "Get Started" or "Sign In" to reach `/login`.

If already logged in, `/` redirects directly to the role-based dashboard.

---

## 🧠 AI Features

### 1. OCR Engine (`ocr_engine.py`)
- Extracts lab values from PDF and image files
- Strategy 1: `pdfplumber` text extraction (fast, free)
- Strategy 2: PyMuPDF text extraction
- Strategy 3: Groq Vision (`llama-4-scout-17b`) for scanned images
- Groq LLM parsing (`llama-3.3-70b-versatile`) to convert raw text → structured JSON

### 2. Analyzer (`analyzer.py`)
- Normalizes 100+ test names via `TEST_NAME_MAP`
- Classifies values (normal / low / high / critical) using `REFERENCE_RANGES`
- Age- and gender-adjusted thresholds (e.g., elderly ESR, ALP ranges)
- Detects 30+ conditions via rule-based `CONDITION_RULES`
- Computes Health Score (0–100) and Risk Level (Low / Moderate / High)
- Calls Groq LLM for plain-English explanation + 8–12 personalized recommendations

### 3. Disease Engine (`disease_engine.py`)
Detects:
- Anemia (iron deficiency, B12/folate, severity grading)
- Diabetes / Prediabetes
- Liver Disease
- Kidney Disease (with CKD staging)
- Thyroid Disorder (hypo/hyper)
- Cardiovascular Risk

### 4. Chatbot (`chatbot_engine.py`)
- Powered by Groq LLaMA-3.3-70b
- Supports English, Hindi, and Hinglish
- Intent detection (greeting, hemoglobin, glucose, kidney, etc.)
- Responds using actual patient report context (test values, conditions, score)
- Strict rules: no diagnosis, no prescriptions, always ends with AI disclaimer

### 5. Alert Engine (`alert_engine.py`)
- Checks 14 critical parameters (Hemoglobin, Potassium, Glucose, Creatinine, etc.)
- Sends specific alert messages for critical threshold breaches
- Periodic checkup reminders (>90 days since last report)

### 6. Trend Engine (`trend_engine.py`)
- Tracks 32 key tests across historical reports
- Labels each test: Improving / Worsening / Stable / No History
- Considers whether higher or lower values indicate better health per test

### 7. Recommendation Engine (`recommendation_engine.py`)
- Generates 8–12 personalized lifestyle recommendations via Groq
- Condition-specific tips (e.g., iron-rich foods for anemia, carb reduction for diabetes)
- Rule-based fallback when API is unavailable

### 8. Drug Comparison (`recommendation_engine.py → compare_drugs`)
- Looks up Indian medicine database (SQLite `medicines` table)
- Fuzzy name matching via `difflib`
- Groq enriches with: mechanism, uses, side effects, interactions, onset, half-life
- Radar chart parameters: Efficacy, Safety, Onset, Convenience, Cost

---

## 👥 User Roles & RBAC

| Role    | Capabilities |
|---------|-------------|
| **Patient** | Upload reports, view analysis, use chatbot, choose doctor, manage medications |
| **Doctor**  | View assigned patient reports, add clinical feedback, issue prescriptions, view HealthLens |
| **Admin**   | Manage all users, verify doctors, view platform statistics |

Doctor-patient assignments use a `patient_doctor_requests` table. Patients choose their own doctor; assignment is immediate (`status = 'accepted'`).

---

## 🗄️ Database Models

| Model | Purpose |
|-------|---------|
| `User` | Core user account (patient / doctor / admin) |
| `PatientProfile` | Demographics, vitals, lifestyle, history |
| `DoctorProfile` | Specialization, credentials, verification status |
| `Report` | Uploaded report metadata and processing status |
| `ExtractedValue` | Individual lab test results per report |
| `AnalysisResult` | Health score, risk level, conditions, recommendations |
| `Trend` | Historical values per test per user |
| `Alert` | Critical value notifications |
| `Medication` | Patient's self-reported medications |
| `Prescription` | Doctor-issued prescriptions with notifications |
| `ChatHistory` | Chatbot conversation log |
| `Feedback` | Doctor corrections/clinical notes on reports |
| `Medicine` | Indian medicine dataset for drug comparison |

---

## 🌐 Key Routes

| Route | Method | Description |
|-------|--------|-------------|
| `/` | GET | Public home page (redirects to dashboard if logged in) |
| `/login` | GET/POST | Sign in |
| `/register` | GET/POST | Create account |
| `/patient/dashboard` | GET | Patient home |
| `/patient/upload` | GET/POST | Upload lab report |
| `/patient/report/<id>` | GET | View analyzed report |
| `/patient/history` | GET | All reports |
| `/patient/medibot` | GET | AI chatbot page |
| `/patient/healthlens` | GET | Advanced analytics dashboard |
| `/patient/choose-doctor` | GET/POST | Select a verified doctor |
| `/patient/medications` | GET/POST | Medication tracker |
| `/doctor/dashboard` | GET | Doctor home with assigned patients |
| `/doctor/patient/<id>` | GET | View a patient's full record |
| `/doctor/prescribe/<id>` | GET/POST | Issue a prescription |
| `/admin/dashboard` | GET | Admin overview and doctor verification |
| `/compare-medicine` | GET | Drug comparison tool |
| `/api/chat` | POST | Chatbot API |
| `/api/trends/<user_id>` | GET | Trend data API |

---

## 🔧 Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | `chronexa-secret-2024-xyz` | Flask session key |
| `GROQ_API_KEY` | (required) | Groq API key for all AI features |
| `SQLALCHEMY_DATABASE_URI` | `sqlite:///chronexa.db` | Database path |
| `UPLOAD_FOLDER` | `static/uploads` | Uploaded file storage |
| `MAX_CONTENT_LENGTH` | 16 MB | Max upload size |

Allowed file types: `pdf`, `png`, `jpg`, `jpeg`, `bmp`

---

## 📦 Key Dependencies

```
flask
flask-sqlalchemy
werkzeug
groq                # AI/LLM API (Groq Cloud)
pdfplumber          # PDF text extraction
pymupdf (fitz)      # PDF to image conversion
pytesseract         # OCR fallback (requires Tesseract binary)
pillow              # Image processing
python-dotenv       # .env file support
```

---

## ⚠️ Medical Disclaimer

Chronexa provides **AI-assisted health insights only**. It is **NOT a substitute for professional medical diagnosis or treatment**. Always consult a qualified doctor before making any health decisions based on this platform's output.

---

## 📄 License

MIT License — see `LICENSE` for details.