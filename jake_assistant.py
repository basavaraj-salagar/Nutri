"""
NutriTrack Jake AI Assistant Backend Module
Provides bilingual (English + Kannada / ಕನ್ನಡ) nutrition assistance backed by
real SQLite user profile, daily meal summary, food database search, and optional
Gemini API integration (when GEMINI_API_KEY is configured in environment).
Never fabricates external AI connectivity or clinical/medical advice.
"""

import json
import logging
import os
import re
from datetime import date
from typing import Dict, List

import requests

import database
import food_knowledge

logger = logging.getLogger(__name__)


_DEFAULT_EN_CHIPS = ["How are my calories today?", "Show my recent meals", "Suggest a meal", "Explain my food analysis"]
_DEFAULT_KN_CHIPS = [
    "ಇಂದಿನ ಕ್ಯಾಲೊರಿ ಎಷ್ಟು? (Calories)",
    "ನಾನು ಇಂದು ಏನು ತಿಂದೆ? (Meals)",
    "ಊಟದ ಸಲಹೆ ಕೊಡು (Suggest meal)",
    "ನನ್ನ ಆಹಾರ ವಿಶ್ಲೇಷಣೆ (Analysis)",
]

# Common Kannada dish names -> catalog lookup keywords
_KANNADA_FOOD_MAP = {
    "ಮಸಾಲೆ ದೋಸೆ": "masala dosa",
    "ದೋಸೆ": "dosa",
    "ಇಡ್ಲಿ": "idli",
    "ರಾಗಿ ಮುದ್ದೆ": "ragi mudde",
    "ಮುದ್ದೆ": "ragi mudde",
    "ಜೋಳದ ರೊಟ್ಟಿ": "jolada rotti",
    "ಜೋಳದ": "jolada rotti",
    "ಚಿಕನ್ ಬಿರಿಯಾನಿ": "chicken biryani",
    "ಬಿರಿಯಾನಿ": "biryani",
    "ಅನ್ನ": "white rice",
    "ಮೊಸರನ್ನ": "curd rice",
    "ಚಪಾತಿ": "chapati",
    "ರೊಟ್ಟಿ": "roti",
    "ಪೂರಿ": "puri",
    "ವಡೆ": "medu vada",
    "ಸಾಂಬಾರ್": "sambar",
    "ಮೊಟ್ಟೆ": "boiled egg",
    "ಚಿಕನ್": "chicken",
    "ಪನೀರ್": "paneer",
    "ದಾಲ್": "dal",
    "ಹಾಲು": "milk",
    "ಮೊಸರು": "yogurt",
    "ಸೇಬು": "apple",
    "ಬಾಳೆಹಣ್ಣು": "banana",
    "ಪಲಾವ್": "pulao",
    "ಪೊಂಗಲ್": "pongal",
    "ಉಪ್ಪಿಟ್ಟು": "upma",
    "ಪೋಹಾ": "poha",
    "ಅವಲಕ್ಕಿ": "poha",
    "ಪರೋಟ": "paratha",
}


def _chips_for(is_kn: bool) -> List[str]:
    return list(_DEFAULT_KN_CHIPS if is_kn else _DEFAULT_EN_CHIPS)


def _detect_kannada(text: str) -> bool:
    """Checks if input contains Kannada Unicode characters (U+0C80..U+0CFF)."""
    return any("\u0c80" <= ch <= "\u0cff" for ch in (text or ""))


def _detect_kanglish(text: str) -> bool:
    """Detects Romanized Kannada (mixed Kannada + English) conversational phrases."""
    lower = (text or "").lower()
    kanglish_tokens = (
        "naanu", "nanna", "ivattu", "evattu", "estu", "eshtu", "thindiddini",
        "tindiddini", "thinde", "tinde", "heli", "helu", "kodu", "kodi",
        "oota", "thindi", "tindi", "madtira", "madbeku", "enu", "beku",
    )
    return any(re.search(rf"\b{tok}\b", lower) for tok in kanglish_tokens)


def _extract_food_query(message: str) -> str:
    """Extracts likely food name from an English, Kannada, or Kanglish user question."""
    raw = (message or "").strip()
    lower = raw.lower()
    # Map Kannada dish terms first (longest match first)
    for kn_term, en_term in sorted(_KANNADA_FOOD_MAP.items(), key=lambda kv: -len(kv[0])):
        if kn_term in raw:
            return en_term

    patterns = [
        r"(?:calories|nutrition|protein|carbs|fat|macro|macros|info|about|analysis|analyze)\s+(?:in|of|for|on)?\s*([a-z\s]+)",
        r"how many calories in\s+([a-z\s]+)",
        r"([a-z\s]+?)\s+(?:calories|nutrition|protein|analysis|ವಿಶ್ಲೇಷಣೆ|ಕ್ಯಾಲೊರಿ|ಕ್ಯಾಲೋರಿ|ಪೋಷಕಾಂಶ|ಪ್ರೋಟೀನ್)",
    ]
    for pat in patterns:
        m = re.search(pat, lower)
        if m:
            candidate = re.sub(r"[?!.,()]+$", "", m.group(1)).strip()
            if candidate and candidate not in ("my", "today", "todays", "today's", "food", "meal", "this", "one", "the", "a"):
                return candidate
    # Check direct food_knowledge aliases (avoid matching inside unrelated words)
    for alias in sorted(food_knowledge._NAME_INDEX.keys(), key=len, reverse=True):
        if len(alias) >= 4 and re.search(rf"\b{re.escape(alias)}\b", lower):
            return alias
    return ""


def _build_local_reply(message: str, lang: str, user_id: int) -> Dict:
    """
    Generates an honest, database-backed reply in English, Kannada, or both.
    Uses real SQLite summary, logged meals, profile targets, and food database values.
    """
    today = date.today().isoformat()
    profile_row = database.get_profile(user_id=user_id)
    profile = dict(profile_row) if profile_row else {}
    summary = database.get_daily_summary(today, user_id=user_id)
    suggestions = database.get_personalized_suggestions(today, user_id=user_id)
    today_logs = [dict(r) for r in (summary.get("logs") or [])]

    is_kn = lang == "kn" or _detect_kannada(message)
    is_kanglish = (not is_kn) and _detect_kanglish(message)
    lower = (message or "").lower().strip()

    cal_done = round(summary.get("total_calories", 0), 1)
    cal_target = round(summary.get("target_calories", 2000), 1)
    cal_left = round(summary.get("remaining_calories", 0), 1)
    pro_done = round(summary.get("total_protein", 0), 1)
    pro_target = round(summary.get("target_protein", 120), 1)
    carb_done = round(summary.get("total_carbs", 0), 1)
    fat_done = round(summary.get("total_fat", 0), 1)

    # 1. Greeting
    if re.search(r"\b(hello|hi|hey|namaste)\b", lower) or any(w in lower for w in ("ನಮಸ್ಕಾರ", "ಹಲೋ")):
        if is_kn:
            reply = (
                f"ನಮಸ್ಕಾರ {profile.get('name', 'User')}! ನಾನು Jake (ನಿಮ್ಮ NutriTrack ಸಹಾಯಕ).\n"
                f"• ಇಂದಿನ ಲಾಗ್: {len(today_logs)} ಊಟ(ಗಳು) — {cal_done} / {cal_target} kcal ({pro_done}g Protein)\n"
                "ಕ್ಯಾಲೊರಿ (Calories), ಇತ್ತೀಚಿನ ಊಟ (Meals), ಆಹಾರ ವಿಶ್ಲೇಷಣೆ (Food Analysis), ಅಥವಾ ಊಟದ ಸಲಹೆ (Meal Ideas) ಕೇಳಿ!"
            )
        else:
            reply = (
                f"Hi {profile.get('name', 'there')}! I'm Jake, your NutriTrack assistant. "
                f"Today you've logged {len(today_logs)} meal(s) totaling {cal_done} of {cal_target} estimated kcal ({pro_done}g protein). "
                "Ask me about today's calories, recent meals, protein intake, food nutrition, or meal ideas!"
            )
        return {
            "matched_local": True,
            "reply": reply,
            "suggestions": _chips_for(is_kn),
        }

    # 1b. Food Logging Assistance (English, Kannada & Kanglish)
    has_log_verb = (
        re.search(r"^\s*(log|add|save|track)\b", lower) is not None
        or any(w in lower for w in ("log it", "log meal", "add meal", "add to diary", "log madu", "add madu", "ಸೇರಿಸು", "ಲಾಗ್ ಮಾಡು", "ಉಳಿಸು", "ದಾಖಲಿಸು"))
    )
    if has_log_verb:
        qty_match = re.search(r"(\d+(?:\.\d+)?)", lower)
        qty = float(qty_match.group(1)) if qty_match else 1.0
        qty = max(0.25, min(20.0, qty))

        meal_cat = "Lunch"
        if any(w in lower for w in ("breakfast", "ಬೆಳಗಿನ", "ತಿಂಡಿ")):
            meal_cat = "Breakfast"
        elif any(w in lower for w in ("dinner", "ರಾತ್ರಿ")):
            meal_cat = "Dinner"
        elif any(w in lower for w in ("snack", "ಸ್ನ್ಯಾಕ್ಸ್", "ಸಂಜೆ")):
            meal_cat = "Snack"

        food_term = _extract_food_query(message)
        if not food_term:
            cleaned = re.sub(
                r"\b(log|add|save|track|please|for|to|my|diary|meal|breakfast|lunch|dinner|snacks?|ate|had|i|it|madu)\b",
                " ",
                lower,
            )
            cleaned = re.sub(r"[\d.]+", " ", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            food_term = cleaned

        matches = database.search_foods(food_term) if food_term else []
        if not matches:
            reply = (
                "🍽️ ಆ ಆಹಾರವನ್ನು ಲಾಗ್ ಮಾಡಲು ಹೆಸರು ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ (Could not find that exact food in the catalog). ದಯವಿಟ್ಟು '2 ಇಡ್ಲಿ ಸೇರಿಸು' ಅಥವಾ Quick Meal Entry ಬಳಸಿ."
                if is_kn
                else "🍽️ I couldn't find that exact food in your catalog to log automatically. Try e.g. 'Log 2 idli for breakfast' or use Quick Meal Entry on the Dashboard."
            )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        food_row = matches[0]
        cal = round(float(food_row["calories"]) * qty, 1)
        pro = round(float(food_row["protein"]) * qty, 1)
        carb = round(float(food_row["carbs"]) * qty, 1)
        fat = round(float(food_row["fat"]) * qty, 1)

        # Duplicate submission guard: avoid double-counting identical logs within 15 seconds
        conn = database.get_db_connection()
        dup_row = conn.execute(
            """
            SELECT id FROM meal_logs
            WHERE user_id = ? AND meal_date = ? AND meal_type = ?
              AND LOWER(food_name) = LOWER(?) AND ABS(quantity - ?) < 0.01
              AND logged_at >= datetime('now', '-15 seconds')
            ORDER BY id DESC LIMIT 1
            """,
            (user_id, today, meal_cat, food_row["name"], qty),
        ).fetchone()
        conn.close()

        if dup_row:
            reply = (
                f"ℹ️ '{food_row['name']}' ಈಗಾಗಲೇ ಕೆಲವು ಸೆಕೆಂಡುಗಳ ಹಿಂದೆ ಡೈರಿಗೆ ಸೇರಿಸಲಾಗಿದೆ (Duplicate prevented). ಇಂದಿನ ಒಟ್ಟು: {cal_done} / {cal_target} kcal."
                if is_kn
                else f"ℹ️ '{food_row['name']}' was already logged seconds ago (duplicate entry prevented). Current today's total: {cal_done} / {cal_target} kcal."
            )
            return {
                "matched_local": True,
                "logged_meal": False,
                "today_calories": cal_done,
                "target_calories": cal_target,
                "reply": reply,
                "suggestions": _chips_for(is_kn),
            }

        database.log_meal_item(
            meal_date=today,
            meal_type=meal_cat,
            food_name=food_row["name"],
            quantity=qty,
            unit=food_row["serving_unit"],
            calories=cal,
            protein=pro,
            carbs=carb,
            fat=fat,
            image_path=food_row["image_url"] if "image_url" in food_row.keys() else None,
            user_id=user_id,
        )
        updated_summary = database.get_daily_summary(today, user_id=user_id)
        new_total = round(updated_summary.get("total_calories", cal_done + cal), 1)
        if is_kn:
            reply = (
                f"✅ ಡೈರಿಗೆ ಸೇರಿಸಲಾಗಿದೆ / Logged to {meal_cat}:\n"
                f"• {qty:g} × {food_row['name']} ({food_row['serving_unit']})\n"
                f"• ಕ್ಯಾಲೊರಿ (Calories): {cal} kcal | ಪ್ರೋಟೀನ್ (Protein): {pro}g | ಕಾರ್ಬ್ಸ್: {carb}g | ಕೊಬ್ಬು: {fat}g\n"
                f"ಇಂದಿನ ಒಟ್ಟು (Today's Total): {new_total} / {cal_target} kcal (Catalog Est.)"
            )
        else:
            reply = (
                f"✅ Logged to your {meal_cat} diary ({today}):\n"
                f"• {qty:g} × {food_row['name']} ({food_row['serving_unit']})\n"
                f"• Calories: {cal} kcal | Protein: {pro}g | Carbs: {carb}g | Fat: {fat}g\n"
                f"Today's new estimated total: {new_total} / {cal_target} kcal."
            )
        return {
            "matched_local": True,
            "logged_meal": True,
            "today_calories": new_total,
            "target_calories": cal_target,
            "reply": reply,
            "suggestions": _chips_for(is_kn),
        }

    # 2. Category-specific meal history (Breakfast / Lunch / Dinner / Snacks — English & Kannada)
    cat_matched = None
    cat_pairs = (
        (("breakfast", "ಬೆಳಗಿನ ತಿಂಡಿ", "ಬೆಳಗಿನ", "ಬ್ರೇಕ್‌ಫಾಸ್ಟ್"), "Breakfast"),
        (("lunch", "ಮಧ್ಯಾಹ್ನದ ಊಟ", "ಮಧ್ಯಾಹ್ನ"), "Lunch"),
        (("dinner", "ರಾತ್ರಿ ಊಟ", "ರಾತ್ರಿ"), "Dinner"),
        (("snacks", "snack", "ಸ್ನ್ಯಾಕ್ಸ್", "ಸಂಜೆ ತಿಂಡಿ"), "Snack"),
    )
    has_history_cue = any(w in lower for w in ("eat", "ate", "had", "history", "log", "logged", "show", "today", "what", "thind", "tind", "ತಿಂದೆ", "ತಿಂದಿದ್ದೇನೆ", "ತೋರಿಸು", "ಇಂದು", "ಇವತ್ತು"))
    if has_history_cue:
        for terms, cat_label in cat_pairs:
            if any(t in lower for t in terms):
                cat_matched = cat_label
                break
    if cat_matched:
        asked_today = any(w in lower for w in ("today", "ivattu", "evattu", "ಇಂದು", "ಇವತ್ತು"))
        if asked_today:
            cat_rows = [r for r in today_logs if (r.get("meal_type") or "").lower().startswith(cat_matched.lower()[:5])]
        else:
            cat_rows = database.get_meal_history(user_id=user_id, meal_type=cat_matched)[:5]

        if not cat_rows:
            if is_kn:
                reply = f"📋 ನಿಮ್ಮ {cat_matched} ದಾಖಲೆಗಳು ಖಾಲಿಯಾಗಿವೆ (No {cat_matched} logged yet). Food Scanner ಅಥವಾ Quick Meal Entry ಬಳಸಿ."
            elif is_kanglish:
                reply = f"📋 Nimma {cat_matched} history khali ide (no {cat_matched} entries logged yet). Food Scanner athva Manual Entry inda meal save madi."
            else:
                reply = f"📋 You have no saved {cat_matched} entries" + (f" for today ({today}) yet." if asked_today else " yet.")
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        lines = [
            f"• [{r.get('meal_date', today)}] {r['food_name']} ({round(r.get('calories', 0), 1)} kcal, {round(r.get('protein', 0), 1)}g P est.)"
            for r in cat_rows
        ]
        if is_kn:
            header = f"📋 ನಿಮ್ಮ {cat_matched} ಊಟಗಳು" + (" (ಇಂದು / Today):" if asked_today else ":")
        else:
            header = f"📋 Your {cat_matched} records" + (" today:" if asked_today else ":")
        return {"matched_local": True, "reply": f"{header}\n" + "\n".join(lines), "suggestions": _chips_for(is_kn)}

    # 2b. Saved AI Food Analysis & Nutrition Reports (English & Kannada)
    if any(p in lower for p in (
        "nutrition report", "saved report", "analysis report", "my report", "explain my nutrition report",
        "food analysis", "photo analysis", "last analysis", "explain analysis", "analysis",
        "ವಿಶ್ಲೇಷಣೆ", "ಆಹಾರ ವಿಶ್ಲೇಷಣೆ", "ಫೋಟೋ ವಿಶ್ಲೇಷಣೆ", "ಪೋಷಣಾ ವರದಿ", "ವರದಿ", "ವಿಶ್ಲೇಷಣಾ",
    )):
        reports = database.get_ai_meal_analyses(user_id=user_id, limit=3)
        if not reports:
            if is_kn:
                reply = (
                    "📄 ಇನ್ನೂ ಯಾವುದೇ AI ಫೋಟೋ ಆಹಾರ ವಿಶ್ಲೇಷಣೆ (Food Analysis) ಉಳಿಸಿಲ್ಲ.\n"
                    f"• ಇಂದಿನ ಒಟ್ಟು: {cal_done} / {cal_target} kcal | ಪ್ರೋಟೀನ್ (Protein): {pro_done}g / {pro_target}g ({len(today_logs)} ಊಟಗಳು).\n"
                    "ಫೋಟೋ ವಿಶ್ಲೇಷಣೆ ನೋಡಲು Food Scanner ನಲ್ಲಿ ಆಹಾರದ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ!"
                )
            else:
                reply = (
                    "📄 You don't have any saved AI photo nutrition reports yet.\n"
                    f"• Today's logged intake: {cal_done} / {cal_target} kcal | Protein: {pro_done}g / {pro_target}g ({len(today_logs)} meal(s)).\n"
                    "Upload a meal photo in Food Scanner to generate and save a full USDA analysis report!"
                )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        rep_lines = []
        for rep in reports:
            foods_txt = ", ".join(rep.get("confirmed_foods") or ["Analyzed Meal"])
            cal_val = rep.get("total_calories")
            cal_txt = f"{round(cal_val, 1)} kcal" if cal_val is not None else "N/A kcal"
            grams_txt = f"{round(rep['total_portion_grams'], 1)}g" if rep.get("total_portion_grams") is not None else "manual g"
            srcs = ", ".join(rep.get("nutrition_sources") or ["Recorded"])
            rep_lines.append(f"• [{rep.get('meal_date', '')}] {foods_txt} — {cal_txt} ({grams_txt}) [{srcs}]")
        if is_kn:
            header = "📄 ನಿಮ್ಮ ಇತ್ತೀಚಿನ AI ಆಹಾರ ವಿಶ್ಲೇಷಣೆ (Recent AI Food Analysis — ಅಂದಾಜು / Est.):"
        else:
            header = "📄 Your latest saved AI Food Analysis reports (estimated values):"
        return {
            "matched_local": True,
            "reply": header + "\n" + "\n".join(rep_lines),
            "suggestions": _chips_for(is_kn),
        }

    # 2c. Water intake check (English & Kannada)
    if any(w in lower for w in ("water", "hydration", "ನೀರು", "ಗ್ಲಾಸ್")):
        water = database.get_water_intake(today, user_id=user_id)
        if is_kn:
            reply = (
                f"💧 ಇಂದಿನ ನೀರಿನ ಪ್ರಮಾಣ / Today's Water ({today}):\n"
                f"• {water['glasses']} / {water['target_glasses']} ಗ್ಲಾಸ್ ({water['amount_ml']} ml — {water['pct']}%)"
            )
        else:
            reply = (
                f"💧 Today's Water Intake ({today}):\n"
                f"• {water['glasses']} / {water['target_glasses']} glasses ({water['amount_ml']} ml — {water['pct']}% of daily goal)"
            )
        return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

    # 2d. Recent meals / "What did I eat today?"
    recent_meal_phrases = (
        "what did i eat", "what have i eaten", "recent meal", "recent meals",
        "my meal", "my meals", "meals today", "today's meals", "today meals",
        "meal history", "show meals", "food logged", "ate today",
        "thindiddini", "tindiddini", "enu thinde", "enu tinde",
        "ಇಂದು ಏನು ತಿಂದೆ", "ಇವತ್ತು ಏನು ತಿಂದೆ", "ಏನು ತಿಂದೆ", "ಏನು ತಿಂದಿದ್ದೇನೆ",
        "ಇತ್ತೀಚಿನ ಊಟ", "ಇಂದಿನ ಊಟ", "ನನ್ನ ಊಟ", "ಊಟ ತೋರಿಸು",
    )
    if any(p in lower for p in recent_meal_phrases):
        asked_today_only = ("today" in lower or "ಇಂದು" in lower or "ಇಂದಿನ" in lower or "ಇವತ್ತು" in lower) and "recent" not in lower and "ಇತ್ತೀಚಿನ" not in lower
        recent_history = database.get_meal_history(user_id=user_id)[:5]
        rows_to_show = today_logs if asked_today_only else recent_history

        if not rows_to_show:
            if asked_today_only:
                if is_kn:
                    reply = (
                        f"📋 ಇಂದು ({today}) ಇನ್ನೂ ಯಾವುದೇ ಊಟ ಉಳಿಸಿಲ್ಲ (0 meals logged today).\n"
                        "ದಾಖಲಾದ ಕ್ಯಾಲೊರಿ: 0 kcal. ಊಟ ಸೇರಿಸಲು Food Scanner ಅಥವಾ Quick Meal Entry ಬಳಸಿ."
                    )
                else:
                    reply = (
                        f"📋 You haven't logged any meals for today ({today}) yet.\n"
                        "Use Food Scanner or Quick Meal Entry to add your food — I never invent meal records."
                    )
            else:
                if is_kn:
                    reply = (
                        "📋 ನಿಮ್ಮ ಖಾತೆಯಲ್ಲಿ ಇನ್ನೂ ಯಾವುದೇ ಊಟದ ದಾಖಲೆಗಳಿಲ್ಲ (No saved meals yet).\n"
                        "ಫೋಟೋ ಸ್ಕ್ಯಾನ್ ಮಾಡಿ ಅಥವಾ Quick Meal Entry ಮೂಲಕ ಊಟ ಸೇರಿಸಿ."
                    )
                else:
                    reply = (
                        "📋 You don't have any saved meals yet.\n"
                        "Analyze a food photo in Food Scanner or log a meal manually to start tracking!"
                    )
            return {
                "matched_local": True,
                "reply": reply,
                "suggestions": _chips_for(is_kn),
            }

        lines = []
        for item in rows_to_show:
            qty_str = f"{round(item['quantity'], 1)} {item['unit']}" if item.get("unit") else f"{item.get('quantity', '')}"
            date_prefix = f"[{item['meal_date']}] " if not asked_today_only and item.get("meal_date") else ""
            lines.append(
                f"• {date_prefix}{item['food_name']} ({item.get('meal_type', 'Meal')}, {qty_str}) — "
                f"{round(item.get('calories', 0), 1)} kcal, {round(item.get('protein', 0), 1)}g P"
            )

        if is_kn:
            header = f"📋 ಇಂದಿನ ಊಟಗಳು / Today's Meals ({today}):" if asked_today_only else "📋 ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಊಟಗಳು / Recent Meals:"
            footer = f"\nಗಮನಿಸಿ (Note): ಇವು ಅಂದಾಜು ಪೋಷಕಾಂಶಗಳು ({cal_done} kcal ಇಂದು ಲಾಗ್ ಆಗಿದೆ)."
        else:
            header = f"📋 Meals you logged today ({today}):" if asked_today_only else "📋 Your recent saved meals:"
            footer = f"\nNote: Nutrition values above are estimated totals from your saved NutriTrack records ({cal_done} kcal logged today)."
        return {
            "matched_local": True,
            "reply": f"{header}\n" + "\n".join(lines) + footer,
            "suggestions": _chips_for(is_kn),
        }

    # 3. Food nutrition lookup
    food_q = _extract_food_query(message)
    if food_q:
        matches = database.search_foods(food_q)
        if matches:
            f = matches[0]
            if is_kn:
                reply = (
                    f"🍽️ {f['name']} ({f['serving_size']} {f['serving_unit']} — ಅಂದಾಜು / Est.):\n"
                    f"• ಕ್ಯಾಲೊರಿ (Calories): {f['calories']} kcal\n"
                    f"• ಪ್ರೋಟೀನ್ (Protein): {f['protein']}g | ಕಾರ್ಬ್ಸ್ (Carbs): {f['carbs']}g | ಕೊಬ್ಬು (Fat): {f['fat']}g\n"
                    "ಗಮನಿಸಿ (Note): ಪ್ರಮಾಣ ಮತ್ತು ಅಡುಗೆ ಎಣ್ಣೆಯ ಮೇಲೆ ಮೌಲ್ಯ ಬದಲಾಗಬಹುದು."
                )
            else:
                reply = (
                    f"🍽️ {f['name']} ({f['serving_size']} {f['serving_unit']} — catalog estimate):\n"
                    f"• Calories: {f['calories']} kcal\n"
                    f"• Protein: {f['protein']}g | Carbs: {f['carbs']}g | Fat: {f['fat']}g\n"
                    "Note: Actual values depend on portion weight and oil/preparation; upload a photo in Food Scanner for USDA FoodData Central lookup."
                )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        meta = food_knowledge.get_culinary_metadata(food_q)
        if meta and meta.get("name"):
            if is_kn:
                reply = (
                    f"'{meta['name']}' ಸ್ಥಳೀಯ ಪಟ್ಟಿಯಲ್ಲಿ ಸಿಗಲಿಲ್ಲ. Food Scanner ನಲ್ಲಿ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ USDA ಹುಡುಕಾಟ ಬಳಸಿ."
                )
            else:
                reply = (
                    f"I don't have an exact local catalog entry for '{meta['name']}', so I won't guess fake numbers. "
                    "Use the Food Scanner upload or USDA search on the Dashboard to look up verified USDA FoodData Central nutrition!"
                )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

    # 4. Daily progress / calories / protein query
    has_suggestion_verb = any(w in lower for w in ("suggest", "idea", "recommend", "madtira", "madbeku", "ಸಲಹೆ", "ತಿನ್ನಲಿ"))
    if not has_suggestion_verb and any(w in lower for w in (
        "today", "ivattu", "evattu", "progress", "calorie", "calories", "protein",
        "carb", "carbs", "fat", "macro", "macros", "remaining", "target", "status", "intake",
        "ಇಂದು", "ಇಂದಿನ", "ಇವತ್ತು", "ಕ್ಯಾಲೊರಿ", "ಕ್ಯಾಲೋರಿ", "ಕ್ಯಾಲರಿ", "ಕ್ಯಾಲೊರಿಗಳನ್ನು", "ಪ್ರೋಟೀನ್", "ಪ್ರೋಟಿನ್", "ಎಷ್ಟು",
    )):
        if not today_logs:
            if is_kn:
                reply = (
                    f"📊 ಇಂದಿನ ಲೆಕ್ಕ / Today's Summary ({today}):\n"
                    "ಇಂದು ಇನ್ನೂ ಯಾವುದೇ ಊಟ ಉಳಿಸಿಲ್ಲ (0 meals logged).\n"
                    f"• ಕ್ಯಾಲೊರಿ (Calories): 0 / {cal_target} kcal\n"
                    f"• ಪ್ರೋಟೀನ್ (Protein): 0g / {pro_target}g\n"
                    "ಊಟ ಸೇರಿಸಲು Food Scanner ಅಥವಾ Quick Meal Entry ಬಳಸಿ."
                )
            else:
                reply = (
                    f"📊 Your real intake for {today}:\n"
                    f"No meals have been logged today yet (0 saved meals).\n"
                    f"• Estimated Calories: 0 / {cal_target} kcal target\n"
                    f"• Estimated Protein: 0g / {pro_target}g target\n"
                    "Log a meal or analyze a food photo to see your live daily breakdown."
                )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        if is_kn:
            status_line = (
                f"{cal_left} kcal ಬಾಕಿ (left)"
                if cal_left >= 0
                else f"{abs(cal_left)} kcal ಹೆಚ್ಚು (over)"
            )
            reply = (
                f"📊 ಇಂದಿನ ಪೋಷಣಾ ಸಾರಾಂಶ / Today's Intake ({today}, {len(today_logs)} ಊಟ):\n"
                f"• ಕ್ಯಾಲೊರಿ (Calories): {cal_done} / {cal_target} kcal ({status_line})\n"
                f"• ಪ್ರೋಟೀನ್ (Protein): {pro_done}g / {pro_target}g\n"
                f"• ಕಾರ್ಬ್ಸ್ (Carbs): {carb_done}g | ಕೊಬ್ಬು (Fat): {fat_done}g\n"
                "ಗಮನಿಸಿ: ಇವು ಅಂದಾಜು ಮೌಲ್ಯಗಳು (Estimates only)."
            )
        else:
            rem_line = (
                f"{cal_left} kcal remaining"
                if cal_left >= 0
                else f"{abs(cal_left)} kcal over daily target"
            )
            reply = (
                f"📊 Your estimated intake for {today} ({len(today_logs)} logged meal(s)):\n"
                f"• Calories: {cal_done} / {cal_target} kcal ({rem_line})\n"
                f"• Protein: {pro_done}g / {pro_target}g\n"
                f"• Carbs: {carb_done}g | Fat: {fat_done}g\n"
                "Note: Saved nutrition figures and daily targets are estimates, not medical measurements."
            )
        return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

    # 5. Meal suggestions
    if any(w in lower for w in ("suggest", "idea", "recommend", "meal", "dinner", "lunch", "breakfast", "snack", "oota", "thindi", "tindi", "ಸಲಹೆ", "ಊಟ", "ಊಟದ", "ತಿಂಡಿ", "ತಿನ್ನಲಿ", "ತಿನ್ನಬಹುದು")):
        top_sugg = suggestions[:3]
        if not top_sugg:
            if is_kn:
                reply = (
                    f"🥗 ನೀವು ಇಂದಿನ ಕ್ಯಾಲೊರಿ ಗುರಿಯನ್ನು ({cal_done} / {cal_target} kcal) ತಲುಪಿದ್ದೀರಿ.\n"
                    "ಹಗುರವಾದ ತರಕಾರಿ ಸೂಪ್ (Veg Soup), ಮಜ್ಜಿಗೆ (Buttermilk), ಅಥವಾ ಸಲಾಡ್ (Salad) ತೆಗೆದುಕೊಳ್ಳಿ."
                )
            else:
                reply = (
                    f"🥗 You're already near or at your estimated daily calorie target ({cal_done} / {cal_target} kcal logged today).\n"
                    "If you need something light, consider low-calorie whole foods like cucumber salad, buttermilk, or clear vegetable soup."
                )
            return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

        lines = [f"• {s['food']['name']} (~{s['food']['calories']} kcal, {s['food']['protein']}g P est.) — {s['reason']}" for s in top_sugg]
        if is_kn:
            kn_lines = [f"• {s['food']['name']} — ~{s['food']['calories']} kcal | {s['food']['protein']}g ಪ್ರೋಟೀನ್ (Protein)" for s in top_sugg]
            reply = "🥗 ಇಂದಿನ ಊಟದ ಸಲಹೆಗಳು / Today's Meal Ideas (ಅಂದಾಜು / Est.):\n" + "\n".join(kn_lines)
        else:
            reply = "🥗 Personalized meal ideas from your NutriTrack database (catalog estimates):\n" + "\n".join(lines)
        return {"matched_local": True, "reply": reply, "suggestions": _chips_for(is_kn)}

    # 6. No matching local NutriTrack DB intent
    return {"matched_local": False, "reply": "", "suggestions": _chips_for(is_kn)}


def ask_jake(message: str, lang: str = "en", user_id: int = 1) -> Dict:
    """
    Processes a user message for Jake AI Assistant.
    Answers NutriTrack diary/DB questions directly from SQLite and uses Gemini API
    for open-ended questions when GEMINI_API_KEY is configured. Never fabricates AI responses.
    """
    clean_msg = (message or "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    is_kn = lang == "kn" or _detect_kannada(clean_msg)

    if not clean_msg:
        return {
            "success": False,
            "error_code": "empty_message",
            "reply": (
                "ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ಟೈಪ್ ಮಾಡಿ."
                if is_kn
                else "Please enter a question in English or ಕನ್ನಡ (Kannada)."
            ),
            "mode": "validation",
            "ai_configured": bool(gemini_key),
            "llm_configured": bool(gemini_key),
            "suggestions": ["How are my calories today?", "Show my recent meals", "Suggest a meal"],
        }

    # Check real local NutriTrack SQLite data handler first
    today_str = date.today().isoformat()
    live_summary = database.get_daily_summary(today_str, user_id=user_id)
    live_cals = round(live_summary.get("total_calories", 0.0), 1)
    live_target = round(live_summary.get("target_calories", 2000.0), 1)
    live_remaining = round(live_summary.get("remaining_calories", live_target - live_cals), 1)
    local_res = _build_local_reply(clean_msg, lang=lang, user_id=user_id)
    if "today_calories" in local_res:
        live_cals = local_res["today_calories"]
        live_remaining = round(live_target - live_cals, 1)

    # Use Gemini AI when configured and either open-ended question or conversational enrichment
    if gemini_key and not local_res.get("matched_local"):
        try:
            today = date.today().isoformat()
            profile_row = database.get_profile(user_id=user_id)
            profile = dict(profile_row) if profile_row else {}
            summary = database.get_daily_summary(today, user_id=user_id)
            recent = database.get_meal_history(user_id=user_id)[:5]
            recent_txt = ", ".join(
                f"{r['food_name']} ({round(r.get('calories', 0), 1)} kcal on {r.get('meal_date', '')})"
                for r in recent
            ) or "None logged yet"
            target_lang = "Kannada (ಕನ್ನಡ)" if is_kn else "English"
            system_ctx = (
                f"You are Jake, a friendly bilingual nutrition assistant inside NutriTrack. "
                f"Reply concisely in {target_lang}. "
                f"User profile: {profile.get('name')}, goal={profile.get('goal')}, diet={profile.get('diet_preference')}. "
                f"Today's real intake ({today}): {summary.get('total_calories')} / {summary.get('target_calories')} kcal, "
                f"Protein {summary.get('total_protein')}g / {summary.get('target_protein')}g, "
                f"Carbs {summary.get('total_carbs')}g, Fat {summary.get('total_fat')}g. "
                f"Recent saved meals: {recent_txt}. "
                "Label nutrition values as estimates and never make medical claims or invent user records."
            )
            url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": gemini_key,
                },
                json={
                    "contents": [{"parts": [{"text": f"{system_ctx}\n\nUser: {clean_msg}"}]}],
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": 280},
                },
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
                text = (parts[0].get("text") or "").strip() if parts else ""
                if text:
                    return {
                        "success": True,
                        "reply": text,
                        "mode": "gemini_ai",
                        "ai_configured": True,
                        "llm_configured": True,
                        "suggestions": ["How are my calories today?", "Show my recent meals", "Suggest a meal"],
                    }
                logger.warning("Jake Gemini API returned HTTP 200 with empty candidate text.")
            else:
                logger.warning("Jake Gemini API non-200 status=%s", resp.status_code)
        except requests.exceptions.Timeout:
            logger.warning("Jake Gemini API request timed out after 10s.")
        except requests.exceptions.RequestException as exc:
            logger.warning("Jake Gemini API network error: %s", type(exc).__name__)
        except Exception as exc:
            logger.exception("Jake Gemini API unexpected error: %s", type(exc).__name__)

        return {
            "success": False,
            "error_code": "ai_unavailable",
            "reply": (
                "ಜೇಕ್ AI ಸೇವೆ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಸಂಪರ್ಕವನ್ನು ಪರಿಶೀಲಿಸಿ ಮತ್ತು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."
                if is_kn
                else "Jake is temporarily unavailable. Please check the connection and try again."
            ),
            "mode": "gemini_error",
            "ai_configured": True,
            "llm_configured": True,
            "suggestions": ["How are my calories today?", "Show my recent meals", "Suggest a meal"],
        }

    if local_res.get("matched_local"):
        return {
            "success": True,
            "reply": local_res["reply"],
            "mode": "local_db",
            "logged_meal": bool(local_res.get("logged_meal")),
            "today_calories": live_cals,
            "target_calories": live_target,
            "remaining_calories": live_remaining,
            "ai_configured": bool(gemini_key),
            "llm_configured": bool(gemini_key),
            "suggestions": local_res.get("suggestions", []),
        }

    # Open-ended question with GEMINI_API_KEY not configured
    msg_unconfigured = (
        "Jake AI ಸೇವೆ ಇನ್ನೂ ಕಾನ್ಫಿಗರ್ ಆಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಬ್ಯಾಕೆಂಡ್ API ಸೆಟ್ಟಿಂಗ್‌ಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.\n"
        "ನೀವು 'ಇಂದಿನ ಕ್ಯಾಲೊರಿ ಎಷ್ಟು?', 'ಇತ್ತೀಚಿನ ಊಟಗಳು', ಅಥವಾ 'ಊಟದ ಸಲಹೆ ಕೊಡು' ಎಂದು ನಿಮ್ಮ ಡೇಟಾಬೇಸ್‌ನಿಂದ ಕೇಳಬಹುದು."
        if is_kn
        else "Jake AI service is not configured yet. Please check the backend API settings.\n"
             "You can still ask me about your NutriTrack data directly: 'How are my calories today?', 'Show my recent meals', 'What is my protein intake?', or 'Suggest a meal'."
    )
    return {
        "success": True,
        "error_code": "ai_not_configured",
        "reply": msg_unconfigured,
        "mode": "unconfigured",
        "ai_configured": False,
        "llm_configured": False,
        "suggestions": local_res.get("suggestions", []),
    }
