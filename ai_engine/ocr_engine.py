# ai_engine/ocr_engine.py
# GROQ VISION + pdfplumber hybrid OCR
# Strategy:
#   PDF  → pdfplumber text extraction first (fast, free)
#          if text is empty/garbage → convert pages to images → Groq Vision
#   Image → Groq Vision directly
#   Then → Groq LLM to parse raw text into structured {test_name, value, unit, range}

from __future__ import annotations

import os
import io
import re
import base64
import json
import unicodedata
from typing import Optional

from groq import Groq
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# ── Model constants ────────────────────────────────────────────────────────────
_VISION_MODEL  = "meta-llama/llama-4-scout-17b-16e-instruct"  # FREE vision model
_PARSE_MODEL   = "llama-3.3-70b-versatile"                    # FREE text model

# ── System prompts ─────────────────────────────────────────────────────────────
_OCR_SYSTEM_PROMPT = """You are a medical lab report OCR engine.
Your ONLY job: extract ALL lab test values visible in this image.

OUTPUT FORMAT — return ONLY a plain text table, one test per line:
TEST_NAME | VALUE | UNIT | REFERENCE_RANGE

RULES:
- Extract every single test result you can see
- Keep test names exactly as printed
- VALUE must be the numeric result only (e.g. 12.5, not "12.5 g/dL")
- UNIT as printed (g/dL, mg/dL, U/L, %, etc.)
- REFERENCE_RANGE as printed (e.g. 13.0-17.5 or 70-100)
- If unit or range is missing, leave blank but keep the pipe |
- Do NOT include headers, footnotes, patient info, doctor info
- Do NOT add any explanation or commentary
- Do NOT skip any test — extract everything

Example output:
Hemoglobin | 14.5 | g/dL | 13.0-17.5
WBC Count | 7.2 | 10^9/L | 4.0-11.0
Platelet Count | 220 | 10^9/L | 150-410
Fasting Glucose | 95 | mg/dL | 70-100"""

_PARSE_SYSTEM_PROMPT = """You are a medical lab report parser.
Given raw text from a lab report, extract ALL test results into a JSON array.

OUTPUT: Return ONLY a valid JSON array. No markdown, no explanation, no preamble.

Each item in the array must have exactly these keys:
{
  "test_name": "exact test name as written",
  "value": 12.5,
  "unit": "g/dL",
  "normal_range": "13.0-17.5"
}

RULES:
- "value" must be a NUMBER (float/int), not a string
- If unit is missing, use ""
- If normal_range is missing, use ""
- Skip rows that have no numeric value
- Skip header rows, patient info, doctor info, dates, footnotes
- Skip ratio rows like "SGOT/SGPT Ratio"
- Skip interpretation rows like "Desirable", "Borderline", "Optimal"
- Include ALL actual test results — CBC, LFT, KFT, Lipids, Thyroid, Vitamins, etc.
- Do NOT invent values — only extract what is explicitly written

Example output:
[
  {"test_name": "Hemoglobin", "value": 14.5, "unit": "g/dL", "normal_range": "13.0-17.5"},
  {"test_name": "WBC Count", "value": 7200, "unit": "cells/cumm", "normal_range": "4000-11000"}
]"""


# ═══════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ═══════════════════════════════════════════════════════════════════════════════

def extract_text_from_file(file_path: str) -> str:
    """
    Extract raw text from a PDF or image file.
    Returns plain text string for further parsing.
    """
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == '.pdf':
            return _extract_from_pdf(file_path)
        elif ext in ('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp'):
            return _extract_from_image_groq(file_path)
        else:
            print(f"[OCR] Unsupported file type: {ext}")
            return ""
    except Exception as e:
        print(f"[OCR] Extraction error: {e}")
        return ""


def parse_lab_values(text: str) -> list[dict]:
    """
    Parse raw text into structured lab value dicts using Groq LLM.
    Returns list of {test_name, raw_value, unit, normal_range}
    """
    if not text or not text.strip():
        return []

    # Try Groq-powered parsing first
    results = _parse_with_groq(text)

    # Fallback to regex if Groq fails
    if not results:
        print("[OCR] Groq parse failed — using regex fallback")
        results = _parse_with_regex(text)

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# PDF EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_from_pdf(file_path: str) -> str:
    """
    PDF extraction strategy:
    1. pdfplumber text extraction (fast, works for digital PDFs)
    2. If text quality is poor → convert to images → Groq Vision OCR
    """
    text_parts: list[str] = []

    # ── Strategy 1: pdfplumber ─────────────────────────────────────────────────
    try:
        import pdfplumber
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text and len(page_text.strip()) > 50:
                    text_parts.append(page_text)

        combined = "\n".join(text_parts).strip()
        if combined and _is_good_quality_text(combined):
            print(f"[OCR] pdfplumber extracted {len(combined)} chars")
            return combined

    except ImportError:
        print("[OCR] pdfplumber not installed — pip install pdfplumber")
    except Exception as e:
        print(f"[OCR] pdfplumber error: {e}")

    # ── Strategy 2: PyMuPDF text ───────────────────────────────────────────────
    try:
        import fitz
        doc = fitz.open(file_path)
        for page in doc:
            t = page.get_text("text")
            if t and len(t.strip()) > 50:
                text_parts.append(t)
        doc.close()

        combined = "\n".join(text_parts).strip()
        if combined and _is_good_quality_text(combined):
            print(f"[OCR] PyMuPDF extracted {len(combined)} chars")
            return combined

    except Exception as e:
        print(f"[OCR] PyMuPDF error: {e}")

    # ── Strategy 3: Convert PDF pages to images → Groq Vision ─────────────────
    print("[OCR] Text extraction poor quality — using Groq Vision on PDF pages")
    return _pdf_pages_to_groq_vision(file_path)


def _pdf_pages_to_groq_vision(file_path: str) -> str:
    """Convert each PDF page to image and run Groq Vision OCR."""
    results = []
    try:
        import fitz
        doc = fitz.open(file_path)
        for page_num, page in enumerate(doc):
            print(f"[OCR] Running Groq Vision on page {page_num + 1}")
            pix = page.get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            page_text = _groq_vision_ocr(img_bytes, "image/png")
            if page_text:
                results.append(page_text)
        doc.close()
        return "\n\n".join(results)

    except ImportError:
        print("[OCR] PyMuPDF not installed — pip install pymupdf")
    except Exception as e:
        print(f"[OCR] PDF→Vision error: {e}")

    # Last resort: pytesseract
    return _pytesseract_fallback_pdf(file_path)


def _pytesseract_fallback_pdf(file_path: str) -> str:
    """Last resort: pytesseract OCR on PDF pages."""
    try:
        import fitz
        import pytesseract
        from PIL import Image

        doc = fitz.open(file_path)
        parts = []
        for page in doc:
            pix = page.get_pixmap(dpi=300)
            img = Image.open(io.BytesIO(pix.tobytes("png"))).convert('L')
            text = pytesseract.image_to_string(img, config=r'--oem 3 --psm 6')
            parts.append(text)
        doc.close()
        return "\n".join(parts)
    except Exception as e:
        print(f"[OCR] pytesseract fallback error: {e}")
        return ""


# ═══════════════════════════════════════════════════════════════════════════════
# IMAGE EXTRACTION (Groq Vision)
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_from_image_groq(file_path: str) -> str:
    """Send image directly to Groq Vision for OCR."""
    try:
        with open(file_path, 'rb') as f:
            img_bytes = f.read()

        ext = os.path.splitext(file_path)[1].lower()
        mime_map = {
            '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
            '.png': 'image/png',  '.bmp': 'image/bmp',
            '.tiff': 'image/tiff', '.tif': 'image/tiff',
            '.webp': 'image/webp',
        }
        mime_type = mime_map.get(ext, 'image/jpeg')

        return _groq_vision_ocr(img_bytes, mime_type)

    except Exception as e:
        print(f"[OCR] Image extraction error: {e}")
        return ""


def _groq_vision_ocr(img_bytes: bytes, mime_type: str) -> str:
    """
    Call Groq Vision model to extract text from image bytes.
    Returns pipe-separated text table.
    """
    try:
        b64 = base64.b64encode(img_bytes).decode('utf-8')

        response = _client.chat.completions.create(
            model=_VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{b64}"
                            }
                        },
                        {
                            "type": "text",
                            "text": (
                                "Extract ALL lab test results from this medical report image.\n"
                                "Return ONLY a plain text table, one test per line:\n"
                                "TEST_NAME | VALUE | UNIT | REFERENCE_RANGE\n\n"
                                "Rules:\n"
                                "- Extract every test result visible\n"
                                "- VALUE = numeric result only\n"
                                "- Include unit and reference range exactly as printed\n"
                                "- Skip patient info, doctor info, dates, footnotes\n"
                                "- No explanations, no commentary\n"
                                "- Do NOT skip any test"
                            )
                        }
                    ]
                }
            ],
            temperature=0.0,
            max_tokens=2000,
        )

        result = response.choices[0].message.content.strip()
        print(f"[OCR] Groq Vision extracted {len(result)} chars")
        return result

    except Exception as e:
        print(f"[OCR] Groq Vision error: {e}")
        return ""


# ═══════════════════════════════════════════════════════════════════════════════
# GROQ LLM PARSING
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_with_groq(text: str) -> list[dict]:
    """
    Use Groq LLM to parse raw lab report text into structured JSON.
    This handles messy OCR output, unusual formatting, Hindi text, etc.
    """
    # Truncate to fit token budget (keep first 6000 chars — covers most reports)
    truncated = text.strip()[:6000]

    try:
        response = _client.chat.completions.create(
            model=_PARSE_MODEL,
            messages=[
                {"role": "system", "content": _PARSE_SYSTEM_PROMPT},
                {"role": "user",   "content": f"Parse this lab report text:\n\n{truncated}"},
            ],
            temperature=0.0,
            max_tokens=3000,
        )

        raw = response.choices[0].message.content.strip()

        # Strip markdown fences if present
        if "```" in raw:
            raw = re.sub(r'```(?:json)?', '', raw).strip()

        # Find JSON array
        start = raw.find('[')
        end   = raw.rfind(']') + 1
        if start == -1 or end <= start:
            print("[OCR] Groq parse: no JSON array found in response")
            return []

        parsed = json.loads(raw[start:end])

        if not isinstance(parsed, list):
            return []

        # Normalise and validate each item
        results = []
        for item in parsed:
            if not isinstance(item, dict):
                continue

            test_name = str(item.get('test_name', '')).strip()
            raw_value = item.get('value')
            unit      = str(item.get('unit', '')).strip()
            ref_range = str(item.get('normal_range', '')).strip()

            if not test_name or raw_value is None:
                continue

            try:
                float_val = float(raw_value)
            except (ValueError, TypeError):
                continue

            results.append({
                'test_name':    test_name,
                'raw_value':    str(float_val),
                'unit':         unit,
                'normal_range': ref_range,
            })

        print(f"[OCR] Groq parse extracted {len(results)} test values")
        return results

    except json.JSONDecodeError as e:
        print(f"[OCR] Groq parse JSON error: {e}")
        return []
    except Exception as e:
        print(f"[OCR] Groq parse error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# REGEX FALLBACK PARSING
# ═══════════════════════════════════════════════════════════════════════════════

# Pattern: "Test Name | 12.5 | g/dL | 13.0-17.5"
_PIPE_RE = re.compile(
    r'^(?P<name>[A-Za-z][A-Za-z0-9\s\(\)/\-\.\,\'&%]{1,80}?)'
    r'\s*\|\s*'
    r'(?P<value>\d+\.?\d*(?:[eE][+\-]?\d+)?)'
    r'\s*\|\s*'
    r'(?P<unit>[^\|]{0,30}?)'
    r'\s*\|?\s*'
    r'(?P<range>[^\|]{0,40})?$',
    re.IGNORECASE,
)

# Pattern: "Test Name   12.5   g/dL   13.0-17.5"
_SPACE_RE = re.compile(
    r'^(?P<name>[A-Za-z][A-Za-z0-9\s\(\)/\-\.\,\'&%]{2,60}?)\s{2,}'
    r'(?P<value>\d+\.?\d*(?:[eE][+\-]?\d+)?)\s+'
    r'(?P<unit>[a-zA-Z%µg/\^0-9\.\*\-]{1,20})?\s*'
    r'(?P<range>[\d\.\-\s<>]{3,30})?$',
    re.IGNORECASE,
)

def _parse_with_regex(text: str) -> list[dict]:
    """Regex-based fallback parser for pipe-separated or space-separated text."""
    results = []
    seen    = set()

    for line in text.split('\n'):
        line = line.strip()
        if len(line) < 5:
            continue

        for pattern in (_PIPE_RE, _SPACE_RE):
            m = pattern.match(line)
            if not m:
                continue

            g         = m.groupdict()
            test_name = g.get('name', '').strip().rstrip('.:;,-').strip()
            raw_value = g.get('value', '').strip()
            unit      = g.get('unit', '').strip()
            ref_range = g.get('range', '').strip()

            if not test_name or not raw_value or len(test_name) < 2:
                break

            try:
                float(raw_value)
            except ValueError:
                break

            key = test_name.lower()
            if key in seen:
                break
            seen.add(key)

            results.append({
                'test_name':    test_name,
                'raw_value':    raw_value,
                'unit':         unit,
                'normal_range': ref_range,
            })
            break

    print(f"[OCR] Regex fallback extracted {len(results)} test values")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _is_good_quality_text(text: str) -> bool:
    """
    Check if extracted text is high quality enough to skip Vision OCR.
    Returns False if text looks like garbage (scanned image with poor extraction).
    """
    if len(text) < 100:
        return False

    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if len(lines) < 5:
        return False

    # Check if text has numeric values (lab reports always have numbers)
    numeric_lines = sum(1 for l in lines if re.search(r'\d+\.?\d*', l))
    if numeric_lines < 3:
        return False

    # Check for too many garbage characters (OCR failure indicator)
    total_chars   = len(text)
    garbage_chars = len(re.findall(r'[^\x20-\x7E\n\t]', text))
    if garbage_chars / total_chars > 0.15:
        return False

    return True