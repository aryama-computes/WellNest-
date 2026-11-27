import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from io import BytesIO
from datetime import date, datetime
import sqlite3
from pathlib import Path

st.set_page_config(page_title="Nutrient Gap Check for Women", page_icon="🌸", layout="wide")

# ----------------------------- Theme ---------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
:root { --pink:#8e2f5a; --pink2:#f6e9ee; --cream:#fbf7f4; }
.stApp { background:var(--cream); color:#2a1f26; font-family:'DM Sans',sans-serif; }
h1,h2,h3 { color:#432634; }
h1 { font-family:'Playfair Display',serif; }
.block-container { max-width:1150px; padding-top:2rem; }
div[data-testid="stMetric"] { background:white; border:1px solid #eadfe0; padding:14px; border-radius:15px; }
div.stButton > button { border-radius:12px; border:1px solid #8e2f5a; font-weight:600; }
div.stButton > button[kind="primary"] { background:#8e2f5a; color:white; }
div[data-testid="stExpander"] { background:white; border:1px solid #eadfe0; border-radius:14px; }
.pill { display:inline-block; background:#f6e9ee; color:#8e2f5a; padding:5px 12px; border-radius:30px; font-size:0.82rem; font-weight:700; }
section[data-testid="stSidebar"] {background:#f7edf0;}
</style>
""", unsafe_allow_html=True)

# ----------------------------- Knowledge Base ------------------------
# Food format: (name, diet_tags, budget_tier)
# budget_tier: "budget" (everyday affordable staples), "moderate" (regular household items), "premium" (specialty/higher-cost)
NUTRIENTS = {
    "Iron": {
        "threshold": 4,
        "foods": [
            ("Ragi (finger millet)", ["veg", "egg", "vegan"], "budget"),
            ("Roasted chana & lentils (dal)", ["veg", "egg", "vegan"], "budget"),
            ("Drumstick leaves (moringa) & spinach", ["veg", "egg", "vegan"], "budget"),
            ("Sesame seeds (til) & jaggery", ["veg", "egg", "vegan"], "budget"),
            ("Chickpeas (kabuli/kala chana)", ["veg", "egg", "vegan"], "moderate"),
            ("Tofu & pumpkin seeds", ["veg", "egg", "vegan"], "premium"),
            ("Eggs", ["egg", "nonveg"], "budget"),
            ("Lean meat & fish", ["nonveg"], "premium"),
        ],
        "lab_test": "Serum Ferritin + Complete Blood Count (CBC)",
        "lab_note": "Standard Hb checks anemia, while Serum Ferritin (< 30 ng/mL) detects early iron store depletion.",
        "question": "Given my life stage and symptoms, should we check Serum Ferritin alongside Hemoglobin before considering iron supplements?"
    },
    "Vitamin D": {
        "threshold": 3,
        "foods": [
            ("Morning sunlight exposure (15–20 mins)", ["veg", "egg", "vegan"], "budget"),
            ("Fortified milk or curd", ["veg", "egg"], "moderate"),
            ("UV-exposed mushrooms", ["veg", "egg", "vegan"], "premium"),
            ("Fortified soy/almond milk", ["veg", "egg", "vegan"], "premium"),
            ("Egg yolks", ["egg", "nonveg"], "budget"),
            ("Fatty fish (mackerel, sardines)", ["nonveg"], "moderate"),
        ],
        "lab_test": "25-Hydroxy Vitamin D [25(OH)D]",
        "lab_note": "Values below 20 ng/mL generally indicate deficiency; 20–30 ng/mL is often considered insufficient.",
        "question": "Would a 25-Hydroxy Vitamin D test help clarify if my bone/muscle discomfort is linked to low Vitamin D?"
    },
    "Calcium": {
        "threshold": 4,
        "foods": [
            ("Ragi (nachni)", ["veg", "egg", "vegan"], "budget"),
            ("Sesame seeds (til) & amaranth leaves", ["veg", "egg", "vegan"], "budget"),
            ("Curd (dahi) & milk", ["veg", "egg"], "moderate"),
            ("Calcium-set tofu & paneer", ["veg", "egg"], "premium"),
            ("Fortified soy/almond milk", ["veg", "egg", "vegan"], "premium"),
        ],
        "lab_test": "Serum Calcium + Alkaline Phosphatase (ALP) + Vitamin D",
        "lab_note": "Blood calcium stays tightly regulated; doctors often evaluate it alongside Vitamin D and bone markers.",
        "question": "Am I meeting my daily calcium requirements for my life stage through diet alone?"
    },
    "Vitamin B12": {
        "threshold": 4,
        "foods": [
            ("Buttermilk (chaas) & curd", ["veg", "egg"], "budget"),
            ("Milk & paneer", ["veg", "egg"], "moderate"),
            ("B12-fortified cereals or nutritional yeast", ["veg", "egg", "vegan"], "premium"),
            ("Eggs", ["egg", "nonveg"], "budget"),
            ("Fish & poultry", ["nonveg"], "moderate"),
        ],
        "lab_test": "Serum Vitamin B12 (and Methylmalonic Acid if borderline)",
        "lab_note": "Borderline B12 (200–300 pg/mL) can still cause fatigue or tingling in vegetarian diets.",
        "question": "Could my fatigue or nerve tingling be linked to borderline Vitamin B12 levels?"
    },
    "Vitamin A": {
        "threshold": 3,
        "foods": [
            ("Carrots & pumpkin (kaddu)", ["veg", "egg", "vegan"], "budget"),
            ("Spinach & bathua leaves", ["veg", "egg", "vegan"], "budget"),
            ("Sweet potato & ripe papaya", ["veg", "egg", "vegan"], "budget"),
            ("Milk & egg yolk", ["veg", "egg"], "moderate"),
        ],
        "lab_test": "Clinical eye/dietary review (Serum Retinol if indicated)",
        "lab_note": "Usually assessed clinically and via dietary intake unless severe night-vision symptoms exist.",
        "question": "Could difficulty seeing in dim light be related to my dietary Vitamin A intake?"
    },
    "Vitamin C": {
        "threshold": 3,
        "foods": [
            ("Amla (Indian gooseberry) & guava", ["veg", "egg", "vegan"], "budget"),
            ("Lemon & tomato", ["veg", "egg", "vegan"], "budget"),
            ("Oranges & green capsicum", ["veg", "egg", "vegan"], "moderate"),
            ("Red/yellow bell peppers & berries", ["veg", "egg", "vegan"], "premium"),
        ],
        "lab_test": "Clinical dietary review (Plasma Ascorbic Acid rarely needed)",
        "lab_note": "Vitamin C also boosts plant-based iron absorption when eaten with meals.",
        "question": "Are my gum or healing symptoms linked to low fresh fruit/vegetable intake?"
    },
    "Vitamin E": {
        "threshold": 3,
        "foods": [
            ("Peanuts & cold-pressed groundnut oil", ["veg", "egg", "vegan"], "budget"),
            ("Sunflower seeds", ["veg", "egg", "vegan"], "moderate"),
            ("Almonds & hazelnuts", ["veg", "egg", "vegan"], "premium"),
        ],
        "lab_test": "Clinical assessment (Serum Alpha-Tocopherol rarely required)",
        "lab_note": "Mostly addressed via healthy dietary fats and seeds.",
        "question": "Could dry skin be improved by adding more healthy fats and nuts to my diet?"
    },
    "Vitamin K": {
        "threshold": 3,
        "foods": [
            ("Spinach, cabbage & fenugreek (methi)", ["veg", "egg", "vegan"], "budget"),
            ("Mustard greens (sarson)", ["veg", "egg", "vegan"], "budget"),
            ("Broccoli", ["veg", "egg", "vegan"], "premium"),
        ],
        "lab_test": "Prothrombin Time (PT/INR) only if bruising/bleeding",
        "lab_note": "Leafy greens supply Vitamin K1 naturally.",
        "question": "Is my leafy green intake adequate for normal clotting and bone support?"
    },
    "Vitamin B6": {
        "threshold": 3,
        "foods": [
            ("Banana & potato", ["veg", "egg", "vegan"], "budget"),
            ("Whole wheat & roasted chana", ["veg", "egg", "vegan"], "budget"),
            ("Chickpeas", ["veg", "egg", "vegan"], "moderate"),
            ("Poultry & fish", ["nonveg"], "moderate"),
        ],
        "lab_test": "Clinical B-complex evaluation",
        "lab_note": "Often overlaps with other B-vitamin gaps when mouth ulcers or lip cracks occur.",
        "question": "Could recurring mouth ulcers or cracked lip corners point to a B-vitamin gap?"
    },
    "Magnesium": {
        "threshold": 3,
        "foods": [
            ("Roasted peanuts, bajra & whole dal", ["veg", "egg", "vegan"], "budget"),
            ("Spinach & banana", ["veg", "egg", "vegan"], "budget"),
            ("Pumpkin seeds & cashews", ["veg", "egg", "vegan"], "moderate"),
            ("Almonds & dark chocolate (70%+)", ["veg", "egg", "vegan"], "premium"),
        ],
        "lab_test": "Serum Magnesium (note: mostly stored inside cells)",
        "lab_note": "Normal serum magnesium does not always rule out low tissue magnesium.",
        "question": "Could dietary magnesium or hydration help with my muscle cramps or sleep quality?"
    },
    "Zinc": {
        "threshold": 3,
        "foods": [
            ("Roasted chana, moong dal & peanuts", ["veg", "egg", "vegan"], "budget"),
            ("Sesame seeds (til) & whole grains", ["veg", "egg", "vegan"], "budget"),
            ("Eggs", ["egg", "nonveg"], "budget"),
            ("Pumpkin seeds & cashews", ["veg", "egg", "vegan"], "moderate"),
            ("Seafood & lean meat", ["nonveg"], "premium"),
        ],
        "lab_test": "Serum Zinc (fasting morning sample preferred)",
        "lab_note": "Phytates in unsoaked grains/legumes can reduce zinc absorption; sprouting helps.",
        "question": "Would checking Serum Zinc make sense given my hair thinning or slow wound healing?"
    },
    "Iodine": {
        "threshold": 3,
        "foods": [
            ("Iodised table salt (stored airtight)", ["veg", "egg", "vegan"], "budget"),
            ("Eggs", ["egg", "nonveg"], "budget"),
            ("Milk & curd", ["veg", "egg"], "moderate"),
            ("Marine fish & seafood", ["nonveg"], "premium"),
        ],
        "lab_test": "Thyroid Profile (TSH, Free T3, Free T4)",
        "lab_note": "Iodine status is typically evaluated alongside thyroid function.",
        "question": "Should we check my thyroid panel (TSH) alongside reviewing iodised salt use?"
    },
    "Protein": {
        "threshold": 3,
        "foods": [
            ("Whole dals, chana & soy chunks", ["veg", "egg", "vegan"], "budget"),
            ("Roasted peanuts", ["veg", "egg", "vegan"], "budget"),
            ("Eggs", ["egg", "nonveg"], "budget"),
            ("Curd, milk & rajma", ["veg", "egg"], "moderate"),
            ("Paneer & tofu", ["veg", "egg"], "premium"),
            ("Chicken & fish", ["nonveg"], "moderate"),
        ],
        "lab_test": "Serum Albumin / Total Protein (if intake is very low)",
        "lab_note": "Combining cereals (roti/rice) with pulses (dal) creates a complete amino acid profile.",
        "question": "How much daily protein should I target for my weight and life stage?"
    },
    "Omega-3": {
        "threshold": 3,
        "foods": [
            ("Roasted flaxseeds (alsi) & mustard oil", ["veg", "egg", "vegan"], "budget"),
            ("Mackerel (bangda) & sardines (mathi)", ["nonveg"], "budget"),
            ("Chia seeds", ["veg", "egg", "vegan"], "moderate"),
            ("Walnuts", ["veg", "egg", "vegan"], "premium"),
            ("Salmon & rohu", ["nonveg"], "premium"),
        ],
        "lab_test": "Dietary fat review (Omega-3 Index is specialized)",
        "lab_note": "Ground flaxseed (alsi) is one of the most affordable Indian plant sources of ALA Omega-3.",
        "question": "How can I optimize plant-based or marine Omega-3s in my daily meals?"
    }
}

STAGE_POINTS = {
    "Teenager (15–19)": {"Iron": 2, "Calcium": 2},
    "Adult (20–44)": {},
    "Pregnant": {"Iron": 2, "Calcium": 2},
    "Perimenopause / menopause": {"Calcium": 2}
}

# ICMR-NIN 2020 Reference Daily Allowances (Women)
ICMR_RDA = {
    "Teenager (15–19)": {"Iron (mg)": 30, "Calcium (mg)": 1050, "Protein (g)": 46, "Vitamin C (mg)": 65},
    "Adult (20–44)": {"Iron (mg)": 29, "Calcium (mg)": 1000, "Protein (g)": 46, "Vitamin C (mg)": 65},
    "Pregnant": {"Iron (mg)": 27, "Calcium (mg)": 1000, "Protein (g)": 55, "Vitamin C (mg)": 80},
    "Perimenopause / menopause": {"Iron (mg)": 19, "Calcium (mg)": 1200, "Protein (g)": 46, "Vitamin C (mg)": 65},
}

# Built-in Indian Everyday Thali Foods (per standard serving)
THALI_FOODS = {
    "2 Ragi Rotis (60g flour)": {"Iron (mg)": 2.8, "Calcium (mg)": 218, "Protein (g)": 4.4, "Vitamin C (mg)": 0},
    "2 Whole Wheat Rotis (60g flour)": {"Iron (mg)": 2.4, "Calcium (mg)": 24, "Protein (g)": 6.3, "Vitamin C (mg)": 0},
    "1 Bowl Cooked Dal / Lentils (150g)": {"Iron (mg)": 2.5, "Calcium (mg)": 28, "Protein (g)": 8.5, "Vitamin C (mg)": 1},
    "1 Bowl Palak / Spinach Sabzi (100g)": {"Iron (mg)": 2.9, "Calcium (mg)": 99, "Protein (g)": 2.9, "Vitamin C (mg)": 28},
    "1 Cup Curd / Dahi (150g)": {"Iron (mg)": 0.2, "Calcium (mg)": 180, "Protein (g)": 5.2, "Vitamin C (mg)": 1},
    "1 Bowl Rajma / Chana (150g)": {"Iron (mg)": 3.2, "Calcium (mg)": 55, "Protein (g)": 9.5, "Vitamin C (mg)": 2},
    "Paneer / Tofu Bhurji (75g)": {"Iron (mg)": 1.5, "Calcium (mg)": 260, "Protein (g)": 13.5, "Vitamin C (mg)": 0},
    "2 Boiled Eggs": {"Iron (mg)": 1.8, "Calcium (mg)": 50, "Protein (g)": 12.6, "Vitamin C (mg)": 0},
    "1 Medium Guava or Amla (100g)": {"Iron (mg)": 0.3, "Calcium (mg)": 18, "Protein (g)": 1.5, "Vitamin C (mg)": 210},
    "1 Tbsp Roasted Sesame / Til (15g)": {"Iron (mg)": 2.1, "Calcium (mg)": 145, "Protein (g)": 2.7, "Vitamin C (mg)": 0},
    "Handful Roasted Peanuts / Chana (30g)": {"Iron (mg)": 1.4, "Calcium (mg)": 22, "Protein (g)": 7.2, "Vitamin C (mg)": 0},
}

SYMPTOMS = {
    "Energy & blood": {
        "Persistent tiredness": {"Iron": 2, "Vitamin B12": 1},
        "Pale skin": {"Iron": 2},
        "Pins and needles": {"Vitamin B12": 2},
        "Unusual breathlessness on exertion": {"Iron": 2},
        "Feeling cold frequently": {"Iron": 1}
    },
    "Bones & muscles": {
        "Frequent muscle cramps": {"Magnesium": 1, "Calcium": 1},
        "Bone discomfort": {"Vitamin D": 1, "Calcium": 1},
        "Muscle weakness": {"Protein": 1, "Vitamin D": 1},
        "Low appetite": {"Zinc": 1}
    },
    "Skin, hair & nails": {
        "Hair thinning": {"Iron": 1, "Zinc": 1, "Protein": 1},
        "Brittle nails": {"Iron": 1},
        "Slow wound healing": {"Zinc": 1, "Vitamin C": 1},
        "Dry or flaky skin": {"Vitamin E": 1}
    },
    "Eyes & mouth": {
        "Difficulty seeing in dim light": {"Vitamin A": 2},
        "Bleeding gums": {"Vitamin C": 2},
        "Mouth ulcers": {"Vitamin B12": 1, "Vitamin B6": 1},
        "Cracked corners of lips": {"Vitamin B6": 1}
    },
    "Other": {
        "Frequent infections": {"Zinc": 1},
        "Low mood or poor sleep": {"Magnesium": 1},
        "Constipation": {"Magnesium": 1}
    }
}

# ----------------------------- Helper Logic --------------------------
def risk_band(score, threshold):
    if score >= threshold:
        return "Review recommended", "high"
    if score >= threshold - 1 and score > 0:
        return "Monitor", "moderate"
    return "No flag from selected answers", "low"

def check_red_flags(stage, flow, selected):
    """Clinical safety guardrails for high-priority symptom clusters."""
    alerts = []
    s = set(selected)
    if flow == "Heavy bleeding" and "Unusual breathlessness on exertion" in s and "Persistent tiredness" in s:
        alerts.append("Heavy menstrual bleeding combined with breathlessness and persistent fatigue can be associated with significant anemia. Please consult a doctor promptly rather than relying on diet changes alone.")
    elif "Unusual breathlessness on exertion" in s and "Pale skin" in s:
        alerts.append("Unusual breathlessness alongside pale skin warrants timely medical evaluation to rule out moderate-to-severe anemia.")
    if "Pins and needles" in s and ("Mouth ulcers" in s or "Persistent tiredness" in s):
        alerts.append("Neurological sensations like 'pins and needles' should be evaluated by a clinician to prevent potential nerve irritation from prolonged B12 deficiency.")
    if stage == "Pregnant" and ("Unusual breathlessness on exertion" in s or "Difficulty seeing in dim light" in s):
        alerts.append("During pregnancy, breathlessness or vision changes should be reviewed promptly with your obstetrician.")
    return alerts

def score_answers(stage, flow, selected):
    scores = {n: 0 for n in NUTRIENTS}
    reasons = {n: [] for n in NUTRIENTS}
    def add(mapping, reason):
        for nutrient, points in mapping.items():
            if nutrient in scores:
                scores[nutrient] += points
                reasons[nutrient].append(reason)
    add(STAGE_POINTS[stage], stage)
    if stage != "Pregnant" and flow == "Heavy bleeding":
        add({"Iron": 3}, "Self-reported heavy menstrual bleeding")
    for symptom in selected:
        for group in SYMPTOMS.values():
            if symptom in group:
                add(group[symptom], symptom)
                break
    return scores, reasons

def filter_foods(nutrient_name, diet_code, budget_code):
    """Filter food sources cleanly by dietary preference and selected budget tier."""
    items = NUTRIENTS[nutrient_name]["foods"]
    allowed_tiers = {
        "all": {"budget", "moderate", "premium"},
        "budget": {"budget"},
        "moderate": {"budget", "moderate"},
        "premium": {"budget", "moderate", "premium"},
    }[budget_code]

    filtered = [
        name for name, tags, tier in items
        if (diet_code == "all" or diet_code in tags) and (tier in allowed_tiers)
    ]
    # Fallback to all diet-compatible options if strict tier leaves nothing
    if not filtered:
        filtered = [name for name, tags, _ in items if diet_code == "all" or diet_code in tags]
    return filtered

def find_food_data(df):
    if df is None or df.empty:
        return None, "No dataset uploaded."
    work = df.copy()
    work.columns = [str(c).strip().lower().replace("_", " ").replace("-", " ") for c in work.columns]
    food_col = next((c for c in work.columns if c in ["food", "food name", "name", "item", "description", "dish"]), None)
    if not food_col:
        return None, "Could not identify a food-name column."
    aliases = {
        "Iron": ["iron", "iron mg", "iron (mg)"],
        "Calcium": ["calcium", "calcium mg", "calcium (mg)"],
        "Vitamin C": ["vitamin c", "vitamin c mg", "ascorbic acid"],
        "Vitamin A": ["vitamin a", "vitamin a mcg", "retinol"],
        "Vitamin B12": ["vitamin b12", "b12", "vitamin b12 mcg"],
        "Protein": ["protein", "protein g", "protein (g)"],
        "Magnesium": ["magnesium", "magnesium mg"],
        "Zinc": ["zinc", "zinc mg"],
    }
    found = {}
    for nutrient, names in aliases.items():
        col = next((c for c in work.columns if c in names), None)
        if col:
            found[nutrient] = col
            work[col] = pd.to_numeric(work[col], errors="coerce")
    if not found:
        return None, "Food-name column found, but no recognised nutrient columns were detected."
    return (work, food_col, found), None

def make_pdf(stage, flow, diet_label, budget_label, scores, reasons, selected, red_flags):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
    except ImportError:
        return None
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="PinkTitle", parent=styles["Title"], textColor=colors.HexColor("#8e2f5a")))
    styles.add(ParagraphStyle(name="SubHead", parent=styles["Heading2"], textColor=colors.HexColor("#432634"), spaceBefore=10))
    story = [
        Paragraph("Nutrient Gap Check for Women — Clinical Prep Summary", styles["PinkTitle"]),
        Paragraph(f"Generated: {date.today().isoformat()} | Diet: {diet_label} | Budget Filter: {budget_label}", styles["Normal"]),
        Spacer(1, 6),
        Paragraph("Educational screening summary — not a medical diagnosis or validated clinical risk score.", styles["BodyText"]),
        Spacer(1, 8),
        Paragraph(f"<b>Life stage:</b> {stage} | <b>Period flow:</b> {flow}", styles["BodyText"]),
        Paragraph("<b>Selected symptoms:</b> " + (", ".join(selected) if selected else "None"), styles["BodyText"]),
        Spacer(1, 10)
    ]
    if red_flags:
        story.append(Paragraph("<b>Priority Clinical Triage Notes:</b>", styles["SubHead"]))
        for rf in red_flags:
            story.append(Paragraph(f"• {rf}", styles["BodyText"]))
        story.append(Spacer(1, 8))

    story.append(Paragraph("1. Flagged Nutrients & Suggested Lab Panels", styles["SubHead"]))
    data = [["Nutrient", "Score", "Screening Band", "Suggested Lab Test (Discuss with Doctor)"]]
    flagged_nutrients = []
    for nutrient, score in sorted(scores.items(), key=lambda x: x[1], reverse=True):
        band, code = risk_band(score, NUTRIENTS[nutrient]["threshold"])
        if score > 0:
            data.append([nutrient, str(score), band, NUTRIENTS[nutrient]["lab_test"]])
            if code in ("high", "moderate"):
                flagged_nutrients.append(nutrient)
    if len(data) == 1:
        data.append(["No nutrient flags", "-", "-", "-"])

    table = Table(data, colWidths=[28*mm, 15*mm, 38*mm, 95*mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8e2f5a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#eadfe0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fbf3f6")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8)
    ]))
    story.append(table)

    if flagged_nutrients:
        story.append(Spacer(1, 10))
        story.append(Paragraph("2. Tailored Questions to Ask Your Doctor", styles["SubHead"]))
        for n in flagged_nutrients[:4]:
            story.append(Paragraph(f"• <b>{n}:</b> {NUTRIENTS[n]['question']}", styles["BodyText"]))

    story += [
        Spacer(1, 12),
        Paragraph("<i>Disclaimer: Seek a qualified healthcare professional for persistent symptoms. Deficiencies require clinical assessment and laboratory confirmation. Do not start high-dose supplements based solely on this report.</i>", styles["BodyText"])
    ]
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

# ----------------------- Added clinical workflow helpers -----------------------
DB_PATH = Path("nutrient_gap_history.db")

# Lab results are compared with the reference interval printed by the user's own lab.
# Defaults are illustrative UI starting points only; users should replace them with
# the interval on their report. They are NOT universal diagnostic cut-offs.
LAB_TESTS = {
    "Hemoglobin (g/dL)": (12.0, 16.0),
    "Ferritin (ng/mL)": (15.0, 150.0),
    "Vitamin B12 (pg/mL)": (200.0, 900.0),
    "25-OH Vitamin D (ng/mL)": (20.0, 100.0),
    "Calcium (mg/dL)": (8.5, 10.5),
}

MEAL_IDEAS = {
    "Breakfast": ["Ragi dosa with sambar", "Vegetable poha with peanuts", "Idli with sambar"],
    "Mid-morning": ["Guava or amla", "Seasonal fruit"],
    "Lunch": ["Rice/roti with dal and spinach sabzi", "Roti with rajma/chana and salad"],
    "Evening": ["Roasted chana", "Peanuts and fruit"],
    "Dinner": ["Roti with paneer/tofu bhurji", "Vegetable khichdi with curd"],
}

def init_history_db():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            stage TEXT, flow TEXT, diet TEXT,
            symptoms TEXT, scores TEXT, labs TEXT, menstrual_notes TEXT
        )""")

def save_assessment(stage, flow, diet, symptoms, scores, labs, menstrual_notes):
    import json
    init_history_db()
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "INSERT INTO assessments (created_at, stage, flow, diet, symptoms, scores, labs, menstrual_notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="minutes"), stage, flow, diet,
             json.dumps(symptoms), json.dumps(scores), json.dumps(labs), menstrual_notes)
        )

def load_history():
    init_history_db()
    with sqlite3.connect(DB_PATH) as con:
        return pd.read_sql_query("SELECT * FROM assessments ORDER BY created_at DESC", con)

def interpret_labs(lab_values):
    rows = []
    for name, item in lab_values.items():
        value, low, high = item
        if value is None:
            continue
        if value < low:
            status = "Below entered range"
        elif value > high:
            status = "Above entered range"
        else:
            status = "Within entered range"
        rows.append({"Test": name, "Your result": value, "Reference low": low,
                     "Reference high": high, "Screening comparison": status})
    return pd.DataFrame(rows)

# ----------------------------- User interface -----------------------------
st.markdown('<span class="pill">🌸 Women-centred nutrition screening · Educational prototype</span>', unsafe_allow_html=True)
st.title("Nutrient Gap Check for Women")
st.markdown("A simple space to organise symptoms, menstrual history and available lab results before a healthcare visit.")
st.caption("This tool does not diagnose deficiencies, interpret results clinically or recommend treatment. A clinician must review findings.")

with st.sidebar:
    st.header("Project information")
    st.write("Transparent, rule-based screening with Indian food suggestions and a private local assessment history.")
    st.divider()
    st.subheader("Optional food dataset")
    uploaded = st.file_uploader("Upload CSV (.csv)", type=["csv"])
    st.caption("Built-in Indian food examples work without an upload.")

food_table = None
if uploaded is not None:
    try:
        raw = pd.read_csv(uploaded)
        parsed, err = find_food_data(raw)
        if not err:
            food_table, food_col, nutrient_cols = parsed
            st.sidebar.success(f"Loaded {len(food_table):,} foods.")
        else:
            st.sidebar.warning(err)
    except Exception as exc:
        st.sidebar.error(f"Could not read CSV: {exc}")

st.subheader("1 · Basic details")
c1, c2 = st.columns(2)
with c1:
    stage = st.selectbox("Life stage", list(STAGE_POINTS))
    flow = st.selectbox("Current menstrual pattern", ["No periods right now", "Light", "Normal", "Heavy bleeding"])
with c2:
    diet_map = {"All foods": "all", "Vegetarian": "veg", "Eggetarian": "egg", "Vegan": "vegan"}
    diet_label = st.selectbox("Dietary preference", list(diet_map))
    budget_map = {"All budgets": "all", "Budget-friendly": "budget", "Moderate": "moderate", "Flexible": "premium"}
    budget_label = st.selectbox("Food budget", list(budget_map))

with st.expander("Optional · Add a little more menstrual history", expanded=False):
    st.caption("These questions help organise the history for a clinician; they do not diagnose heavy menstrual bleeding.")
    mc1, mc2 = st.columns(2)
    with mc1:
        period_days = st.selectbox("Usual duration of bleeding", ["Not applicable", "1–3 days", "4–7 days", "More than 7 days"])
        product_change = st.selectbox("How often do you need to change a fully soaked pad/tampon?", ["Not applicable", "Every 3+ hours", "Every 1–2 hours", "About hourly or more often"])
    with mc2:
        clots = st.selectbox("Large blood clots (if any)", ["Not sure / none", "Occasionally", "Frequently"])
        impact = st.selectbox("Does bleeding affect daily activities?", ["No", "Sometimes", "Often"])
    menstrual_notes = f"Duration: {period_days}; Product change: {product_change}; Clots: {clots}; Daily impact: {impact}"
    possible_heavy_pattern = (period_days == "More than 7 days" or product_change in ["Every 1–2 hours", "About hourly or more often"] or clots == "Frequently" or impact == "Often")
    if possible_heavy_pattern:
        st.warning("Some answers may warrant discussion with a healthcare professional, especially if this is new, persistent or affecting daily life.")

st.subheader("2 · Symptoms")
st.caption("Select only symptoms you have actually experienced. These are non-specific and can have many causes.")
selected = []
cols = st.columns(2)
for idx, (group, symptoms) in enumerate(SYMPTOMS.items()):
    with cols[idx % 2]:
        with st.expander(group, expanded=(idx == 0)):
            for symptom in symptoms:
                if st.checkbox(symptom, key="sym_" + symptom):
                    selected.append(symptom)

st.subheader("3 · Existing laboratory results (optional)")
st.caption("Enter values from a recent report only. Use the reference interval and units printed by that laboratory.")
lab_values = {}
with st.expander("Add blood-test values", expanded=False):
    st.info("The default intervals are illustrative placeholders. Replace both limits with the reference interval on your own report. Different labs, ages, pregnancy status and clinical contexts may use different ranges.")
    test_date = st.date_input("Date of report", value=date.today())
    for name, (default_low, default_high) in LAB_TESTS.items():
        with st.container(border=True):
            st.markdown(f"**{name}**")
            a, b, c = st.columns(3)
            with a:
                value = st.number_input("Your value", min_value=0.0, max_value=100000.0, value=0.0, step=0.1, key=f"lab_value_{name}")
            with b:
                low = st.number_input("Report's lower limit", min_value=0.0, max_value=100000.0, value=float(default_low), step=0.1, key=f"lab_low_{name}")
            with c:
                high = st.number_input("Report's upper limit", min_value=0.0, max_value=100000.0, value=float(default_high), step=0.1, key=f"lab_high_{name}")
            if value > 0:
                if high <= low:
                    st.error("Upper reference limit must be greater than lower limit.")
                else:
                    lab_values[name] = (float(value), float(low), float(high))

st.divider()
left, right = st.columns([1, 4])
with left:
    run = st.button("Create my summary", type="primary", use_container_width=True)
with right:
    if st.button("Start over"):
        for key in list(st.session_state.keys()):
            if key.startswith("sym_") or key.startswith("screening_") or key.startswith("lab_"):
                del st.session_state[key]
        st.rerun()

if run:
    scores, reasons = score_answers(stage, flow, selected)
    red_flags = check_red_flags(stage, flow, selected)
    if possible_heavy_pattern and flow != "No periods right now":
        red_flags.append("Your menstrual-history answers include one or more features worth discussing with a healthcare professional. Seek urgent care for fainting, severe weakness, chest pain or severe breathlessness.")
    st.session_state.update({
        "screening_done": True, "screening_stage": stage, "screening_flow": flow,
        "screening_diet": diet_label, "screening_diet_code": diet_map[diet_label],
        "screening_budget": budget_label, "screening_budget_code": budget_map[budget_label],
        "screening_selected": selected, "screening_scores": scores,
        "screening_reasons": reasons, "screening_red_flags": red_flags,
        "screening_labs": lab_values, "screening_menstrual_notes": menstrual_notes,
        "screening_test_date": str(test_date)
    })
    save_assessment(stage, flow, diet_label, selected, scores, lab_values, menstrual_notes)

# ----------------------------- Results -------------------------------
if st.session_state.get("screening_done"):
    scores = st.session_state["screening_scores"]
    reasons = st.session_state["screening_reasons"]
    selected_saved = st.session_state["screening_selected"]
    red_flags = st.session_state["screening_red_flags"]
    saved_stage = st.session_state["screening_stage"]
    saved_diet_code = st.session_state["screening_diet_code"]
    saved_budget_code = st.session_state["screening_budget_code"]

    st.divider()
    st.header("Your health summary")
    for alert in red_flags:
        st.warning("**Please discuss this with a healthcare professional:** " + alert)

    flagged = [n for n, s in scores.items() if risk_band(s, NUTRIENTS[n]["threshold"])[1] == "high"]
    monitored = [n for n, s in scores.items() if risk_band(s, NUTRIENTS[n]["threshold"])[1] == "moderate"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Symptoms selected", len(selected_saved))
    m2.metric("Nutrients to review", len(flagged))
    m3.metric("Nutrients to monitor", len(monitored))

    tab1, tab2, tab3, tab4 = st.tabs(["Screening", "Lab results", "Food ideas", "My history"])
    with tab1:
        if flagged:
            st.info("Some answers reached this prototype's review threshold. This is a prompt for discussion, not a diagnosis.")
        elif monitored:
            st.info("Some answers reached a monitoring threshold. Seek advice if symptoms persist.")
        else:
            st.success("No nutrient category reached this prototype's thresholds. This does not rule out a deficiency or other condition.")
        results = pd.DataFrame([{"Nutrient": n, "Score": s, "Threshold": NUTRIENTS[n]["threshold"], "Band": risk_band(s, NUTRIENTS[n]["threshold"])[0], "Contributing selections": ", ".join(reasons[n])} for n, s in scores.items()]).sort_values("Score", ascending=False)
        active_results = results[results.Score > 0]
        if not active_results.empty:
            fig = px.bar(active_results.sort_values("Score"), x="Score", y="Nutrient", color="Band", orientation="h", title="Rule-based screening signals")
            fig.update_layout(plot_bgcolor="#fff", paper_bgcolor="#fff", font_color="#432634", showlegend=False, height=300)
            st.plotly_chart(fig, use_container_width=True)
        for _, row in active_results.iterrows():
            n = row["Nutrient"]
            with st.expander(f"{n} · {row['Band']}"):
                st.write("**Answers contributing to this signal:**", row["Contributing selections"])
                st.write("**Food sources matching your preferences:**", ", ".join(filter_foods(n, saved_diet_code, saved_budget_code)))
                st.write("**Possible tests to discuss (not automatically required):**", NUTRIENTS[n]["lab_test"])
                st.caption(NUTRIENTS[n]["lab_note"])
                st.write("**Question for your clinician:**", NUTRIENTS[n]["question"])
        if not active_results.empty:
            st.download_button("Download screening CSV", results.to_csv(index=False).encode("utf-8"), "screening_summary.csv", "text/csv")

    with tab2:
        st.subheader("Lab report comparison")
        lab_df = interpret_labs(st.session_state.get("screening_labs", {}))
        if lab_df.empty:
            st.info("No laboratory values were entered. You can add them in the optional section above and create a new summary.")
        else:
            st.dataframe(lab_df, use_container_width=True, hide_index=True)
            for _, row in lab_df.iterrows():
                if row["Screening comparison"] != "Within entered range":
                    st.warning(f"{row['Test']}: {row['Screening comparison']}. Please review the original report with a qualified clinician; this comparison is not a diagnosis.")
                else:
                    st.success(f"{row['Test']}: within the reference interval you entered.")
            st.caption("Values are compared only with the limits entered by the user. The app does not validate the report, account for all clinical factors or recommend treatment.")
            st.write("Report date:", st.session_state.get("screening_test_date", "Not provided"))

    with tab3:
        st.subheader("Simple Indian meal ideas")
        st.caption("These are general food ideas, not a prescribed therapeutic diet. Adjust for allergies, medical conditions and clinician advice.")
        for meal, ideas in MEAL_IDEAS.items():
            st.markdown(f"**{meal}** · " + "  |  ".join(ideas))
        st.info("Pairing vitamin-C-rich foods such as guava, amla or lemon with plant sources of iron may improve non-haem iron absorption. Avoid starting supplements based only on this screening.")
        st.subheader(f"Daily plate estimate · {saved_stage}")
        default_picks = ["2 Ragi Rotis (60g flour)", "1 Bowl Cooked Dal / Lentils (150g)", "1 Cup Curd / Dahi (150g)", "1 Medium Guava or Amla (100g)"]
        chosen_foods = st.multiselect("Choose foods you eat in a typical day", list(THALI_FOODS), default=default_picks)
        rda_targets = ICMR_RDA[saved_stage]
        totals = {k: 0.0 for k in rda_targets}
        for item in chosen_foods:
            for k in totals:
                totals[k] += THALI_FOODS[item][k]
        rda_rows = [{"Nutrient": k, "Your plate": round(totals[k], 1), "Reference target": target, "% of target": round(totals[k] / target * 100, 1)} for k, target in rda_targets.items()]
        rda_df = pd.DataFrame(rda_rows)
        fig = px.bar(rda_df, x="% of target", y="Nutrient", orientation="h", title="Approximate daily intake from selected foods")
        fig.add_vline(x=100, line_dash="dash", annotation_text="100% reference target")
        fig.update_layout(plot_bgcolor="#fff", paper_bgcolor="#fff", font_color="#432634", height=300)
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(rda_df, use_container_width=True, hide_index=True)
        st.caption("Food values and RDA comparisons are estimates; actual intake varies with portions, recipes and food composition.")
        if food_table is not None:
            st.subheader("Uploaded food dataset")
            nutrient_choice = st.selectbox("Explore nutrient", list(nutrient_cols))
            colname = nutrient_cols[nutrient_choice]
            display = food_table[[food_col, colname]].dropna().sort_values(colname, ascending=False).head(10)
            st.dataframe(display, use_container_width=True, hide_index=True)

    with tab4:
        st.subheader("Previous assessments on this device")
        history = load_history()
        if history.empty:
            st.info("Your saved assessments will appear here after you create a summary.")
        else:
            display_history = history[["created_at", "stage", "flow", "diet", "symptoms"]].copy()
            display_history.columns = ["Date", "Life stage", "Menstrual pattern", "Diet", "Symptoms"]
            st.dataframe(display_history, use_container_width=True, hide_index=True)
            st.caption("History is stored in a local SQLite file on the machine running Streamlit. It is not encrypted or suitable for real patient records; do not enter identifying or sensitive information in this prototype.")

    st.divider()
    st.subheader("Doctor-visit preparation")
    st.write("Bring your original laboratory reports and discuss persistent symptoms with a qualified healthcare professional.")
    st.download_button("Download doctor-visit summary (CSV)", pd.DataFrame({"Selected symptoms": [", ".join(selected_saved)], "Life stage": [saved_stage], "Menstrual pattern": [st.session_state['screening_flow']], "Lab comparisons": ["; ".join(f"{r['Test']}: {r['Screening comparison']}" for _, r in interpret_labs(st.session_state.get('screening_labs', {})).iterrows())]}).to_csv(index=False).encode("utf-8"), "doctor_visit_summary.csv", "text/csv")

st.divider()
with st.expander("How this prototype works and safety notes"):
    st.markdown("""
    - **Transparent logic:** symptom signals are generated using predefined rules, not AI.
    - **Laboratory comparison:** values are compared with reference limits entered from the user's own laboratory report; the app does not diagnose.
    - **Menstrual history:** structured questions help users organise information for a consultation.
    - **History:** assessments are saved locally in SQLite for demonstration only.
    - **Food guidance:** meal ideas and nutrient estimates are educational and should be adapted to individual needs.
    - **Clinical review:** thresholds and content require review by a qualified clinician before any real-world clinical use.
    - **Privacy:** this prototype is not designed for identifiable patient data or secure medical-record storage.
    """)
