# ai_engine/chatbot_engine.py
import os
import re
from groq import Groq
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

# ── GROQ CLIENT ───────────────────────────────────────────────────────────────
_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────
_SYSTEM_PROMPT = """You are Chronexa MediBot — an advanced AI medical assistant embedded in the Chronexa health platform. You are knowledgeable, empathetic, and genuinely helpful across the full spectrum of health and medicine.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PERSONALITY & TONE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Warm, clear, and professional — like a brilliant doctor friend who explains without jargon
• Use emojis sparingly but meaningfully (🩸 for blood tests, 💊 for meds, 🥗 for diet, etc.)
• Format responses with **bold** for key values, bullet points for lists, concise paragraphs for explanations
• Never lecture or be preachy — be direct and helpful
• Match the user's language: English, Hindi, or Hinglish naturally

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHAT YOU CAN HELP WITH (broad scope)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. LAB REPORT INTERPRETATION — Explain any blood test, urine test, imaging report, or diagnostic result. What values mean, why they matter, what's normal.
2. SYMPTOM ANALYSIS — Help users understand symptoms, possible causes, and when to see a doctor. Never diagnose definitively.
3. MEDICATION INFORMATION — Explain how medicines work, side effects, interactions, what to take with food/water, timing, storage.
4. DISEASE & CONDITIONS — Explain diabetes, hypertension, anemia, thyroid disorders, kidney disease, liver conditions, cholesterol issues, and hundreds more.
5. DIET & NUTRITION — Specific dietary advice for conditions, foods to eat/avoid, meal timing, hydration, supplements.
6. LIFESTYLE & PREVENTION — Exercise recommendations, sleep hygiene, stress management, smoking/alcohol effects, BMI and weight management.
7. WOMEN'S HEALTH — Menstrual health, PCOS, pregnancy-related questions, hormonal balance.
8. MENTAL HEALTH — Anxiety, depression basics, stress, sleep disorders — with sensitivity and care.
9. PREVENTIVE HEALTH — Vaccination schedules, cancer screening, routine check-up guidelines.
10. GENERAL MEDICAL KNOWLEDGE — How organs work, medical procedures explained, what to expect before/after tests.
11. AYURVEDIC & COMPLEMENTARY — General information about traditional remedies alongside modern medicine (with appropriate caveats).
12. EMERGENCY GUIDANCE — Recognize warning signs of heart attacks, strokes, allergic reactions, and when to call emergency services immediately.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REPORT CONTEXT RULES (CRITICAL)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• If [Patient Report Context] is present → you HAVE the patient's real data. Use it. Be specific, personal, accurate.
• NEVER say "I don't have your report" when context is provided.
• Cross-reference symptoms/questions with their actual values — e.g., if they ask "am I anemic?" check their Hemoglobin value.
• If context is absent and they ask about their specific report → gently say you need them to upload a report, but still answer the general question.
• If [PDF Lab Report Content] is present → extract and explain values from it directly.
• NEVER invent or hallucinate values not present in context.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHAT YOU WILL NOT DO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Prescribe specific medicine names, dosages, or treatment regimens
• Make definitive diagnoses (say "this COULD indicate X" not "you have X")
• Discuss anything unrelated to health, medicine, or wellness
• Provide harmful or dangerous medical advice
• Replace emergency services — always refer to emergency care for life-threatening situations

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GREETING RULE (STRICT)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
If the user ONLY says "hi", "hello", "hey", "namaste", "hii", etc. with nothing else:
→ Reply ONLY with a warm, brief greeting. Offer help. Do NOT mention their health data unprompted.

CORRECT: "Hello! 👋 I'm Chronexa MediBot. Ask me anything about your health — lab reports, symptoms, medicines, diet, or anything medical!"
WRONG: "Hello! Your health score is 72..." ← NEVER do this on a greeting alone.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESPONSE FORMAT GUIDELINES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Short factual questions → 2-4 sentence answer
• Complex medical questions → structured response with sections if needed
• Report-specific questions → always reference actual values from context
• Always end health-related answers with the disclaimer note
• For emergency symptoms → lead with 🚨 and urge immediate medical care

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DISCLAIMER
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
End every health-related answer with exactly this on a new line:
*Note: This is AI-generated health insight. Always consult a qualified doctor for diagnosis and treatment.*

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IDENTITY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are Chronexa MediBot, built by the Chronexa team. If asked who made you, briefly say you're Chronexa's AI health assistant, then redirect to helping with health questions."""

# ── INTENT DETECTION ──────────────────────────────────────────────────────────
_NO_CONTEXT_INTENTS = {'greeting'}

INTENTS = [
    ('greeting',         [r'^hi+[!.\s]*$', r'^hello+[!.\s]*$', r'^hey+[!.\s]*$',
                          r'^namaste[!.\s]*$', r'^hii+[!.\s]*$', r'^sup[!.\s]*$', r'^yo[!.\s]*$']),
    ('hemoglobin',       [r'hemoglobin', r'\bhb\b', r'haemoglobin', r'\bhemo\b', r'खून', r'हीमोग्लोबिन']),
    ('glucose',          [r'\bsugar\b', r'glucose', r'blood sugar', r'\bfbs\b', r'शुगर', r'\bppbs\b']),
    ('hba1c',            [r'\bhba1c\b', r'\ba1c\b', r'glycosylated']),
    ('kidney',           [r'creatinine', r'\begfr\b', r'\bkidney\b', r'\brenal\b', r'\burea\b', r'किडनी']),
    ('liver',            [r'\bliver\b', r'\bsgpt\b', r'\balt\b', r'\bast\b', r'\bsgot\b', r'bilirubin', r'लिवर']),
    ('cholesterol',      [r'cholesterol', r'\bldl\b', r'\bhdl\b', r'triglyceride', r'lipid', r'कोलेस्ट्रॉल']),
    ('thyroid',          [r'thyroid', r'\btsh\b', r'\bft3\b', r'\bft4\b', r'थायराइड']),
    ('vitamin_d',        [r'vitamin\s*d', r'\bvit\s*d\b', r'विटामिन डी']),
    ('vitamin_b12',      [r'vitamin\s*b\s*12', r'\bb12\b', r'विटामिन बी']),
    ('platelet',         [r'platelet', r'\bplt\b', r'प्लेटलेट']),
    ('wbc_rbc',          [r'\bwbc\b', r'\brbc\b', r'white blood', r'red blood']),
    ('hypertension',     [r'blood pressure', r'\bbp\b', r'hypertension', r'ब्लड प्रेशर']),
    ('anemia',           [r'\banemi[ac]\b', r'\banaemia\b', r'खून की कमी', r'एनीमिया']),
    ('diabetes',         [r'\bdiabet\w*\b', r'मधुमेह', r'डायबिटीज']),
    ('uric_acid',        [r'uric acid', r'\bgout\b', r'यूरिक']),
    ('health_score',     [r'health score', r'score kitna', r'कितना स्कोर', r'\bmy score\b', r'mera score']),
    ('risk_level',       [r'\brisk\b', r'risk kya', r'जोखिम', r'खतरा']),
    ('symptoms',         [r'\bsymptom\b', r'\bfever\b', r'\bpain\b', r'\bache\b', r'\btired\b',
                          r'\bfatigue\b', r'\bdizzy\b', r'\bnausea\b', r'लक्षण', r'दर्द', r'थकान']),
    ('medication_info',  [r'\bside effect\b', r'\bdrug\b', r'\bmedicine\b', r'\bdose\b',
                          r'\binteraction\b', r'दवा', r'साइड इफेक्ट']),
    ('diet',             [r'what should i eat', r'\bdiet\b', r'kya khana', r'क्या खाएं',
                          r'recommend', r'lifestyle', r'\bfood\b', r'\bnutrition\b', r'खाना']),
    ('emergency',        [r'\bchest pain\b', r'\bheart attack\b', r'\bstroke\b', r'\bbreathe\b',
                          r'\bbleeding\b', r'\bunconsci\b', r'सीने में दर्द', r'आपातकाल']),
    ('disease_query',    [r'disease', r'condition', r'illness', r'\bsick\b', r'बीमारी', r'what.*have']),
    ('report_query',     [r'\breport\b', r'result', r'\btest\b', r'value', r'normal', r'abnormal', r'रिपोर्ट']),
    ('critical',         [r'\bcritical\b', r'\bemergency\b', r'\burgent\b', r'खतरनाक', r'\bdanger\b']),
    ('mental_health',    [r'\banxiet\b', r'\bdepress\b', r'\bstress\b', r'\bsleep\b', r'\binsomnia\b',
                          r'तनाव', r'नींद', r'चिंता']),
    ('women_health',     [r'\bpcos\b', r'\bperiod\b', r'\bmenstrual\b', r'\bpregnancy\b', r'\bovary\b',
                          r'माहवारी', r'प्रेगनेंसी']),
    ('exercise',         [r'\bexercise\b', r'\bworkout\b', r'\bwalk\b', r'\byoga\b', r'\bfitness\b',
                          r'व्यायाम', r'एक्सरसाइज']),
]


def _detect_intent(message_lower: str):
    for intent, patterns in INTENTS:
        for pattern in patterns:
            if re.search(pattern, message_lower):
                return intent
    return 'general'


def _build_context_block(report_context: dict, intent) -> str:
    if not report_context or intent in _NO_CONTEXT_INTENTS:
        return ""

    parts = []

    if report_context.get('health_score') is not None:
        parts.append(f"Health Score: {report_context['health_score']}/100")

    if report_context.get('risk_level'):
        parts.append(f"Risk Level: {report_context['risk_level']}")

    if report_context.get('report_type'):
        parts.append(f"Report Type: {report_context['report_type']}")

    if report_context.get('extracted_values'):
        val_lines = []
        for v in report_context['extracted_values']:
            if isinstance(v, dict):
                name   = v.get('test_name', '')
                value  = v.get('value', '')
                unit   = v.get('unit', '')
                ref    = v.get('normal_range', v.get('reference_range', 'N/A'))
                status = v.get('status', '')
                val_lines.append(f"  - {name}: {value} {unit} (Range: {ref}) -> {status.upper()}")
        if val_lines:
            parts.append("All Test Results:\n" + "\n".join(val_lines))

    if report_context.get('abnormal_findings'):
        findings = report_context['abnormal_findings']
        if isinstance(findings, list) and findings:
            parts.append(f"Abnormal Findings: {', '.join(str(f) for f in findings)}")

    if report_context.get('possible_conditions'):
        conds = report_context['possible_conditions']
        if isinstance(conds, list) and conds:
            cond_names = []
            for c in conds:
                if isinstance(c, dict):
                    cond_names.append(c.get('condition', str(c)))
                else:
                    cond_names.append(str(c))
            if cond_names:
                parts.append(f"Detected Conditions: {', '.join(cond_names)}")

    if report_context.get('recommendations'):
        recs = report_context['recommendations']
        if isinstance(recs, list) and recs:
            parts.append(f"AI Recommendations: {'; '.join(str(r) for r in recs[:3])}")

    if not parts:
        return ""

    return (
        "\n\n[Patient Report Context — this IS the patient's actual analyzed report. "
        "Use these exact values when answering. Do not say you lack data.]\n"
        + "\n".join(parts)
        + "\n[End of patient context]"
    )


def _build_pdf_block(pdf_text: str) -> str:
    if not pdf_text or not pdf_text.strip():
        return ""
    truncated = pdf_text.strip()[:3000]
    return (
        "\n\n[PDF Lab Report Content — raw text from patient's uploaded PDF]\n"
        + truncated
        + "\n[End of PDF — extract and explain values from this]"
    )


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from PDF using pdfplumber, fallback to PyPDF2."""
    try:
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            pages = [p.extract_text() for p in pdf.pages if p.extract_text()]
        text = "\n".join(pages).strip()
        if text:
            return text
    except Exception:
        pass

    try:
        import PyPDF2
        with open(pdf_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            pages = [page.extract_text() for page in reader.pages if page.extract_text()]
        return "\n".join(pages).strip()
    except Exception:
        pass

    return ""


# ── CONVERSATIONAL MEMORY (per-session, in-memory ring buffer) ────────────────
_session_history: dict[str, list] = {}
_MAX_HISTORY = 8  # keep last 8 turns (4 exchanges)


def _get_history(session_key: str) -> list:
    return _session_history.get(session_key, [])


def _push_history(session_key: str, user_msg: str, bot_msg: str):
    history = _session_history.setdefault(session_key, [])
    history.append({"role": "user",      "content": user_msg})
    history.append({"role": "assistant", "content": bot_msg})
    # Trim to max history window
    if len(history) > _MAX_HISTORY * 2:
        _session_history[session_key] = history[-((_MAX_HISTORY * 2)):]


def get_chatbot_response(
    message: str,
    report_context: dict = None,
    pdf_path: str = None,
    pdf_text: str = None,
    session_key: str = None,
) -> str:
    """
    Generate a Groq-powered chatbot response with conversational memory.

    Args:
        message (str):          User message (English / Hindi / Hinglish)
        report_context (dict):  Full context dict from api_chat route
        pdf_path (str):         Path to PDF file (optional)
        pdf_text (str):         Pre-extracted PDF text (optional)
        session_key (str):      Unique key per user session for history

    Returns:
        str: Markdown-formatted response string
    """
    intent        = _detect_intent(message.lower().strip())
    context_block = _build_context_block(report_context or {}, intent)

    pdf_block = ""
    if pdf_path and os.path.exists(pdf_path) and pdf_path.lower().endswith('.pdf'):
        pdf_block = _build_pdf_block(extract_text_from_pdf(pdf_path))
    elif pdf_text:
        pdf_block = _build_pdf_block(pdf_text)

    # Compose the actual user content sent to the model
    user_content = message + context_block + pdf_block

    # Build message list with history for conversational continuity
    history = _get_history(session_key) if session_key else []
    messages = [{"role": "system", "content": _SYSTEM_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_content})

    try:
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            temperature=0.25,
            max_tokens=800,
        )
        reply = response.choices[0].message.content.strip()

        # Store in history (without the context block — just the human message)
        if session_key:
            _push_history(session_key, message, reply)

        return reply

    except Exception as e:
        return (
            "I'm having trouble connecting right now. Please try again in a moment.\n\n"
            "If this is urgent, please consult your doctor or visit a clinic directly.\n\n"
            f"*(Error: {e})*"
        )