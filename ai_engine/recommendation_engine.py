# ai_engine/recommendation_engine.py
import os
import json
from groq import Groq
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

_SYSTEM_PROMPT = """You are a medical recommendation engine for a health report analysis app.

Generate PERSONALIZED lifestyle and dietary recommendations based STRICTLY on the patient's actual lab findings provided below.

STRICT RULES:
- Base recommendations ONLY on the conditions and abnormal values listed — do NOT give generic advice
- If Anemia is detected → give iron/B12/folate diet tips
- If Diabetes/Prediabetes is detected → give sugar/carb/exercise tips
- If Liver issue is detected → give liver-specific diet tips
- If Kidney issue is detected → give kidney-specific tips
- If Cardiovascular Risk is detected → give cholesterol/heart tips
- If Vitamin D is low → give sunlight/diet tips
- NEVER suggest medicines or dosages
- NEVER make a definitive diagnosis
- Always include a doctor follow-up recommendation as one item
- Always end with disclaimer as the last item
- Each item = one clear actionable sentence
- Return EXACTLY a valid JSON array of strings, maximum 12 items
- NO markdown, NO explanation, NO preamble — ONLY the JSON array

Example output:
["Include iron-rich foods like spinach and lentils daily.", "Walk 30 minutes daily to manage blood sugar.", "..."]"""


def _build_prompt(conditions, normalized_values):
    """Build a detailed, specific prompt from actual patient data."""

    # Extract condition names and risk levels
    condition_lines = []
    for c in conditions:
        name = c.get('condition', '')
        risk = c.get('risk', '')
        indicators = c.get('indicators', [])
        if name:
            line = f"- {name} ({risk} Risk)"
            if indicators:
                line += f": {', '.join(indicators[:3])}"
            condition_lines.append(line)

    # Extract only abnormal values with details
    abnormal_lines = []
    for v in normalized_values:
        if v.get('status') in ('low', 'high', 'critical'):
            abnormal_lines.append(
                f"- {v['test_name']}: {v.get('value', 'N/A')} {v.get('unit', '')} "
                f"[Normal: {v.get('normal_range', 'N/A')}] → {v.get('status', '').upper()}"
            )

    prompt = "Generate PERSONALIZED recommendations for this specific patient:\n\n"

    if condition_lines:
        prompt += "DETECTED CONDITIONS:\n" + "\n".join(condition_lines) + "\n\n"
    else:
        prompt += "DETECTED CONDITIONS: None detected\n\n"

    if abnormal_lines:
        prompt += "ABNORMAL LAB VALUES:\n" + "\n".join(abnormal_lines) + "\n\n"
    else:
        prompt += "ABNORMAL LAB VALUES: All values within normal range\n\n"

    prompt += "Return ONLY a JSON array of personalized recommendation strings based on the above data."
    return prompt


# ── FALLBACK (rule-based, mirrors Groq logic) ─────────────────────────────────
def _fallback_recommendations(conditions, normalized_values):
    """Rule-based fallback — used only if Groq API fails."""
    recs = []
    condition_names = [c.get('condition', '') for c in conditions]
    values_dict = {v['test_name']: v for v in normalized_values}

    # Universal
    recs.append("Stay well-hydrated — drink 8–10 glasses of water daily.")
    recs.append("Get 7–8 hours of quality sleep each night.")
    recs.append("Schedule a follow-up with your doctor to discuss these results.")

    if 'Anemia' in condition_names:
        recs.append("Include iron-rich foods: spinach, lentils, beans, red meat (if non-vegetarian), and fortified cereals.")
        recs.append("Consume Vitamin C-rich foods (lemon, amla, orange) alongside iron-rich meals to improve absorption.")
        recs.append("Avoid tea or coffee immediately after meals — they reduce iron absorption.")

    if any('Diabetes' in c for c in condition_names):
        recs.append("Reduce sugary foods, refined carbohydrates (white bread, white rice), and sweetened beverages.")
        recs.append("Include fiber-rich foods: whole grains, vegetables, legumes, and fruits in moderate portions.")
        recs.append("Walk for 30 minutes daily — regular light exercise helps manage blood sugar naturally.")
        recs.append("Monitor your blood sugar regularly and keep a log of your readings.")

    if 'Liver Disease' in condition_names:
        recs.append("Avoid alcohol completely — it directly worsens liver function.")
        recs.append("Reduce fried, fatty, and processed foods from your daily diet.")
        recs.append("Include liver-supportive foods: garlic, leafy greens, turmeric, and green tea.")

    if 'Kidney Disease' in condition_names:
        recs.append("Stay hydrated, but ask your doctor about the right daily fluid intake for your condition.")
        recs.append("Limit high-protein, high-sodium, and high-potassium foods as advised by your doctor.")
        recs.append("Avoid NSAIDs (ibuprofen, diclofenac) without medical advice — they can harm kidney function.")

    if 'Cardiovascular Risk' in condition_names:
        recs.append("Cut down on saturated fats, trans fats, and processed foods to improve your cholesterol profile.")
        recs.append("Add omega-3 rich foods: flaxseeds, walnuts, and fish (if non-vegetarian).")
        recs.append("Engage in regular aerobic activity — walking, swimming, or cycling supports heart health.")

    if 'Thyroid Disorder' in condition_names:
        recs.append("Get your thyroid function tested regularly as directed by your doctor.")
        recs.append("Ensure adequate iodine in your diet through iodized salt and seafood.")

    if 'Hypertension' in condition_names:
        recs.append("Reduce salt intake — aim for less than 5g (1 teaspoon) of salt per day.")
        recs.append("Practice stress-reduction: deep breathing, yoga, or meditation daily.")

    if values_dict.get('Vitamin D', {}).get('status') in ('low', 'critical'):
        recs.append("Get 15–20 minutes of morning sunlight daily to naturally boost Vitamin D levels.")
        recs.append("Include Vitamin D-rich foods: eggs, fatty fish, and fortified milk.")

    if values_dict.get('Vitamin B12', {}).get('status') in ('low', 'critical'):
        recs.append("Include B12-rich foods: dairy products, eggs, and meat; vegetarians can try fortified cereals.")

    if values_dict.get('Triglycerides', {}).get('status') in ('high', 'critical'):
        recs.append("Limit alcohol, sugary drinks, and refined carbs — these directly raise triglyceride levels.")

    if values_dict.get('LDL Cholesterol', {}).get('status') in ('high', 'critical'):
        recs.append("Reduce LDL cholesterol by limiting fried foods, red meat, and full-fat dairy.")

    if values_dict.get('HDL Cholesterol', {}).get('status') == 'low':
        recs.append("Boost HDL by exercising regularly and adding healthy fats like olive oil, nuts, and seeds.")

    if values_dict.get('Iron', {}).get('status') == 'low':
        recs.append("Your iron is low — include iron-rich foods and pair them with Vitamin C for better absorption.")

    recs.append("⚠️ This is AI-generated health insight. Always consult a qualified doctor before making health decisions.")

    # Deduplicate
    seen = set()
    unique = []
    for r in recs:
        if r not in seen:
            seen.add(r)
            unique.append(r)

    return unique[:12]


# ── MAIN FUNCTION ─────────────────────────────────────────────────────────────
def generate_recommendations(conditions, normalized_values):
    """
    Generate personalized lifestyle recommendations using Groq AI.
    Falls back to rule-based logic if API call fails.

    Args:
        conditions (list[dict]): Output from detect_diseases()
            e.g. [{'condition': 'Anemia', 'risk': 'Moderate', 'indicators': [...]}]
        normalized_values (list[dict]): Output from normalize_values()
            e.g. [{'test_name': 'Hemoglobin', 'value': 9.2, 'unit': 'g/dL', 'status': 'low', ...}]

    Returns:
        list[str]: Up to 12 personalized recommendation strings
    """
    # Debug log — remove after testing
    print(f"[RecommendationEngine] conditions={[c.get('condition') for c in conditions]}")
    print(f"[RecommendationEngine] abnormal={[v['test_name'] for v in normalized_values if v.get('status') != 'normal']}")

    try:
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user",   "content": _build_prompt(conditions, normalized_values)},
            ],
            temperature=0.2,
            max_tokens=900,
        )

        raw = response.choices[0].message.content.strip()

        # Strip markdown fences if model adds them
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        # Find JSON array in response (even if model adds text before/after)
        start = raw.find('[')
        end = raw.rfind(']') + 1
        if start != -1 and end > start:
            raw = raw[start:end]

        recommendations = json.loads(raw)

        if not isinstance(recommendations, list):
            raise ValueError("Response is not a list")

        recommendations = [r for r in recommendations if isinstance(r, str) and r.strip()]

        print(f"[RecommendationEngine] Groq returned {len(recommendations)} recommendations")
        return recommendations[:12]

    except Exception as e:
        print(f"[RecommendationEngine] Groq failed: {e} — using fallback")
        return _fallback_recommendations(conditions, normalized_values)

# ═══════════════════════════════════════════════════════════════════════════════
# ADD TO: ai_engine/recommendation_engine.py
#
# REPLACE the existing compare_drugs() and _fallback_compare() functions
# with everything below.  Keep the rest of the file unchanged.
# ═══════════════════════════════════════════════════════════════════════════════

# ── NEW imports needed at top of recommendation_engine.py ────────────────────
# from difflib import get_close_matches   ← add to top of file
# import re                               ← add to top of file

import re
from difflib import get_close_matches


# ── CSV / DB lookup helpers ───────────────────────────────────────────────────

def _lookup_medicine(query: str) -> dict | None:
    """
    Search the `medicines` table for the closest matching drug name.

    Strategy:
      1. Exact name match (case-insensitive)
      2. name LIKE '%query%'
      3. Fuzzy match against all names using difflib

    Returns a dict with dataset fields, or None if not found.
    """
    try:
        from database.db import Medicine

        q = query.strip().lower()

        # 1 — exact
        med = Medicine.query.filter(
            Medicine.name.ilike(q)
        ).filter_by(is_discontinued=False).first()

        # 2 — contains
        if not med:
            med = Medicine.query.filter(
                Medicine.name.ilike(f'%{q}%'),
                Medicine.is_discontinued == False
            ).first()

        # 3 — fuzzy (fetch top-100 names, difflib picks best)
        if not med:
            candidates = [
                m for m in Medicine.query
                .filter(Medicine.is_discontinued == False)
                .limit(2000).all()
            ]
            names = [c.name.lower() for c in candidates]
            matches = get_close_matches(q, names, n=1, cutoff=0.55)
            if matches:
                target = matches[0]
                med = next((c for c in candidates if c.name.lower() == target), None)

        return med.to_dict() if med else None

    except Exception as e:
        print(f"[MedLookup] DB error: {e}")
        return None


def _search_medicines_autocomplete(query: str, limit: int = 8) -> list[dict]:
    """
    Return up to `limit` medicine suggestions for autocomplete (AJAX).
    Used by the compare page search box.
    """
    try:
        from database.db import Medicine
        q = query.strip()
        if len(q) < 2:
            return []

        results = (Medicine.query
                   .filter(Medicine.name.ilike(f'%{q}%'),
                           Medicine.is_discontinued == False)
                   .order_by(Medicine.name)
                   .limit(limit)
                   .all())
        return [m.to_dict() for m in results]
    except Exception as e:
        print(f"[Autocomplete] Error: {e}")
        return []


# ── Groq prompt for the AI-only fields ───────────────────────────────────────

_COMPARE_GROQ_PROMPT = """You are a clinical pharmacology assistant.

You are given two drugs. For EACH drug return ONLY the AI-enriched fields listed below.
The caller already has: name, price, composition, manufacturer, pack_size from a database.
Do NOT repeat those fields — only return what is asked.

Return ONLY valid JSON, no markdown, no explanation:
{
  "drug_a": {
    "drug_class":           "pharmacological class",
    "mechanism":            "1-sentence mechanism of action",
    "uses":                 ["condition1", "condition2", "condition3"],
    "common_side_effects":  ["effect1", "effect2", "effect3"],
    "serious_warnings":     ["warning1", "warning2"],
    "interactions":         ["food/drug1", "food/drug2"],
    "contraindications":    ["condition1"],
    "onset":                "e.g. 30–60 minutes",
    "half_life":            "e.g. 6–8 hours",
    "score":                82
  },
  "drug_b": { ... same structure ... },
  "comparison": {
    "efficacy_winner":  "Drug A | Drug B | Equal",
    "safety_winner":    "Drug A | Drug B | Equal",
    "cost_winner":      "Drug A | Drug B | Equal",
    "summary":          "2–3 sentence plain-English comparison",
    "parameters": [
      {"label": "Efficacy",         "a": 85, "b": 72},
      {"label": "Side Effect Risk", "a": 70, "b": 55},
      {"label": "Onset Speed",      "a": 60, "b": 85},
      {"label": "Convenience",      "a": 80, "b": 65},
      {"label": "Cost Advantage",   "a": 0,  "b": 0}
    ]
  }
}

RULES:
- All scores 0-100. Higher = better for that axis.
- Side Effect Risk: higher = SAFER (lower risk).
- Cost Advantage: fill with 0 — caller will compute from real price data.
- Never recommend purchasing or prescribing.
- Always end summary with a disclaimer sentence."""


def _groq_enrich(drug_a_name: str, drug_b_name: str,
                 comp_a: str = '', comp_b: str = '') -> dict | None:
    """Call Groq to get AI-only fields for both drugs."""
    import json as _json

    context = ""
    if comp_a:
        context += f"Drug A composition: {comp_a}\n"
    if comp_b:
        context += f"Drug B composition: {comp_b}\n"

    prompt = (f"Drug A: {drug_a_name}\nDrug B: {drug_b_name}\n"
              f"{context}\nReturn ONLY the JSON object.")

    try:
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": _COMPARE_GROQ_PROMPT},
                {"role": "user",   "content": prompt},
            ],
            temperature=0.15,
            max_tokens=1400,
        )
        raw = response.choices[0].message.content.strip()

        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        start, end = raw.find('{'), raw.rfind('}') + 1
        if start != -1 and end > start:
            raw = raw[start:end]

        return _json.loads(raw)
    except Exception as e:
        print(f"[GroqEnrich] Failed: {e}")
        return None


def _compute_cost_score(price_a: float | None,
                        price_b: float | None) -> tuple[int, int]:
    """
    Return (score_a, score_b) for Cost Advantage (0-100).
    Cheaper drug gets higher score.
    If both prices are None → (60, 60).
    """
    if price_a is None and price_b is None:
        return 60, 60
    if price_a is None:
        return 50, 80
    if price_b is None:
        return 80, 50
    total = price_a + price_b
    if total == 0:
        return 60, 60
    # Inverse proportion — cheaper gets higher score
    score_a = round(100 * (price_b / total))
    score_b = round(100 * (price_a / total))
    return score_a, score_b


# ── MAIN public function ──────────────────────────────────────────────────────

def compare_drugs(drug_a: str, drug_b: str) -> dict:
    """
    Hybrid drug comparison:
      Step 1 — Lookup both drugs in the Indian medicine dataset (SQLite).
      Step 2 — Call Groq for clinical/AI fields not in the dataset.
      Step 3 — Merge and return a unified comparison dict.

    Args:
        drug_a (str): First medicine name (typed by user)
        drug_b (str): Second medicine name

    Returns:
        dict with structure:
        {
          "drug_a": { name, price_inr, manufacturer, pack_size, composition1,
                      composition2, drug_class, mechanism, uses, side_effects,
                      warnings, interactions, contraindications, score,
                      dataset_found: bool },
          "drug_b": { ... same ... },
          "comparison": { parameters[], efficacy_winner, safety_winner,
                          cost_winner, summary }
        }
    """
    print(f"[DrugCompare] Comparing: '{drug_a}'  vs  '{drug_b}'")

    # ── Step 1: Dataset lookup ────────────────────────────────────────────────
    db_a = _lookup_medicine(drug_a)
    db_b = _lookup_medicine(drug_b)

    print(f"[DrugCompare] Dataset: A={'FOUND' if db_a else 'NOT FOUND'}, "
          f"B={'FOUND' if db_b else 'NOT FOUND'}")

    # Resolved names (use dataset name if found, else original query)
    name_a = db_a['name'] if db_a else drug_a
    name_b = db_b['name'] if db_b else drug_b

    comp_a = ' '.join(filter(None, [db_a.get('composition1'), db_a.get('composition2')])) if db_a else ''
    comp_b = ' '.join(filter(None, [db_b.get('composition1'), db_b.get('composition2')])) if db_b else ''

    price_a = db_a.get('price_inr') if db_a else None
    price_b = db_b.get('price_inr') if db_b else None

    # ── Step 2: Groq enrichment ───────────────────────────────────────────────
    groq_data = _groq_enrich(name_a, name_b, comp_a, comp_b)

    # ── Step 3: Merge ─────────────────────────────────────────────────────────
    def _build_drug_node(db_row: dict | None, groq_node: dict | None,
                         fallback_name: str) -> dict:
        node = {
            # From dataset
            'name'          : (db_row or {}).get('name', fallback_name),
            'price_inr'     : (db_row or {}).get('price_inr'),
            'manufacturer'  : (db_row or {}).get('manufacturer', ''),
            'pack_size'     : (db_row or {}).get('pack_size', ''),
            'composition1'  : (db_row or {}).get('composition1', ''),
            'composition2'  : (db_row or {}).get('composition2', ''),
            'med_type'      : (db_row or {}).get('med_type', ''),
            'dataset_found' : db_row is not None,
            # From Groq (or fallback defaults)
            'drug_class'         : '',
            'mechanism'          : '',
            'uses'               : [],
            'common_side_effects': [],
            'serious_warnings'   : [],
            'interactions'       : [],
            'contraindications'  : [],
            'onset'              : '',
            'half_life'          : '',
            'score'              : 70,
        }
        if groq_node:
            for key in ('drug_class', 'mechanism', 'uses', 'common_side_effects',
                        'serious_warnings', 'interactions', 'contraindications',
                        'onset', 'half_life', 'score'):
                if key in groq_node:
                    node[key] = groq_node[key]
        return node

    g_a = groq_data.get('drug_a') if groq_data else None
    g_b = groq_data.get('drug_b') if groq_data else None

    final_a = _build_drug_node(db_a, g_a, drug_a)
    final_b = _build_drug_node(db_b, g_b, drug_b)

    # ── Cost scores from real price data ──────────────────────────────────────
    cost_a, cost_b = _compute_cost_score(price_a, price_b)

    # Merge Groq comparison, then fix Cost Advantage with real numbers
    if groq_data and 'comparison' in groq_data:
        cmp = groq_data['comparison']
        for p in cmp.get('parameters', []):
            if p.get('label') == 'Cost Advantage':
                p['a'] = cost_a
                p['b'] = cost_b
    else:
        cmp = _fallback_comparison(drug_a, drug_b, cost_a, cost_b)

    # Update cost winner based on real prices
    if price_a is not None and price_b is not None:
        if price_a < price_b:
            cmp['cost_winner'] = 'Drug A'
        elif price_b < price_a:
            cmp['cost_winner'] = 'Drug B'
        else:
            cmp['cost_winner'] = 'Equal'

    return {
        'drug_a'    : final_a,
        'drug_b'    : final_b,
        'comparison': cmp,
    }


def _fallback_comparison(drug_a: str, drug_b: str,
                         cost_a: int = 60, cost_b: int = 60) -> dict:
    """Used when Groq is unavailable."""
    return {
        'efficacy_winner': 'Equal',
        'safety_winner'  : 'Equal',
        'cost_winner'    : 'Equal',
        'summary'        : (
            f"AI comparison for {drug_a} vs {drug_b} is temporarily unavailable. "
            "Prices and compositions are from the Indian medicine database. "
            "⚠️ Consult your doctor or pharmacist before changing any medication."
        ),
        'parameters': [
            {'label': 'Efficacy',         'a': 70, 'b': 70},
            {'label': 'Side Effect Risk', 'a': 70, 'b': 70},
            {'label': 'Onset Speed',      'a': 70, 'b': 70},
            {'label': 'Convenience',      'a': 70, 'b': 70},
            {'label': 'Cost Advantage',   'a': cost_a, 'b': cost_b},
        ]
    }