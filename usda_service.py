"""
NutriTrack USDA FoodData Central Integration Service (Module 4)
Queries the USDA FoodData Central REST API using the USDA_API_KEY environment
variable (defaulting to USDA's public DEMO_KEY when unset), caches results
in SQLite, handles missing nutrients safely (never substituting None with 0),
and scales nutrients accurately to confirmed portion weights in grams.
"""

import json
import os
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional

import requests

import database
import food_knowledge

USDA_BASE_URL = "https://api.nal.usda.gov/fdc/v1"
CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days

# Nutrient IDs & Numbers used by USDA FoodData Central
NUTRIENT_MAP = {
    "calories": {"ids": {1008, 2047, 2048}, "numbers": {"208", "957", "958"}, "unit": "kcal", "label": "Calories"},
    "protein": {"ids": {1003}, "numbers": {"203"}, "unit": "g", "label": "Protein"},
    "carbs": {"ids": {1005}, "numbers": {"205"}, "unit": "g", "label": "Carbohydrates"},
    "fat": {"ids": {1004}, "numbers": {"204"}, "unit": "g", "label": "Total Fat"},
    "fiber": {"ids": {1079}, "numbers": {"291"}, "unit": "g", "label": "Dietary Fiber"},
    "sugar": {"ids": {2000, 1063}, "numbers": {"269"}, "unit": "g", "label": "Total Sugars"},
    "saturated_fat": {"ids": {1258}, "numbers": {"606"}, "unit": "g", "label": "Saturated Fat"},
    "sodium": {"ids": {1093}, "numbers": {"307"}, "unit": "mg", "label": "Sodium"},
    "potassium": {"ids": {1092}, "numbers": {"306"}, "unit": "mg", "label": "Potassium"},
    "calcium": {"ids": {1087}, "numbers": {"301"}, "unit": "mg", "label": "Calcium"},
    "iron": {"ids": {1089}, "numbers": {"303"}, "unit": "mg", "label": "Iron"},
    "cholesterol": {"ids": {1253}, "numbers": {"601"}, "unit": "mg", "label": "Cholesterol"},
    "vitamin_c": {"ids": {1162}, "numbers": {"401"}, "unit": "mg", "label": "Vitamin C"},
    "vitamin_a": {"ids": {1106}, "numbers": {"320"}, "unit": "mcg", "label": "Vitamin A (RAE)"},
}


def get_usda_api_key() -> str:
    """Returns USDA_API_KEY from environment, or USDA's public DEMO_KEY."""
    key = os.environ.get("USDA_API_KEY", "").strip()
    return key if key else "DEMO_KEY"


def is_using_demo_key() -> bool:
    """Indicates whether the default rate-limited DEMO_KEY is being used."""
    return get_usda_api_key() == "DEMO_KEY"


def _ensure_cache_table() -> None:
    """Ensures the usda_cache SQLite table exists."""
    conn = database.get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usda_cache (
            cache_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            cached_at REAL NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def _get_cached(cache_key: str) -> Optional[Any]:
    """Fetches a fresh cached USDA response if available."""
    try:
        _ensure_cache_table()
        conn = database.get_db_connection()
        row = conn.execute(
            "SELECT payload_json, cached_at FROM usda_cache WHERE cache_key = ?",
            (cache_key,)
        ).fetchone()
        conn.close()
        if not row:
            return None
        if (time.time() - float(row["cached_at"])) > CACHE_TTL_SECONDS:
            return None
        return json.loads(row["payload_json"])
    except Exception:
        return None


def _set_cached(cache_key: str, payload: Any) -> None:
    """Saves a USDA response to the SQLite cache."""
    try:
        _ensure_cache_table()
        conn = database.get_db_connection()
        conn.execute(
            "INSERT OR REPLACE INTO usda_cache (cache_key, payload_json, cached_at) VALUES (?, ?, ?)",
            (cache_key, json.dumps(payload), time.time())
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def _extract_nutrients_per_100g(food_payload: Dict) -> Dict[str, Optional[float]]:
    """
    Extracts nutrients per 100g from either a USDA search hit or food detail JSON.
    CRITICAL: Missing nutrients remain None — never silently coerced to 0.
    """
    extracted: Dict[str, Optional[float]] = {k: None for k in NUTRIENT_MAP}
    raw_nutrients = food_payload.get("foodNutrients") or []

    # Check if Foundation/SR/Survey values are already per 100g (USDA standard).
    # Branded foods from /search or /food/{id} in FDC are also normalized per 100g/100ml,
    # unless labelNutrients is used directly. We strictly read foodNutrients (per 100g).
    for item in raw_nutrients:
        if not isinstance(item, dict):
            continue

        # Support both /search shape and /food/{fdcId} nested 'nutrient' shape
        nested = item.get("nutrient") or {}
        nid = item.get("nutrientId") or nested.get("id")
        nnum = str(item.get("nutrientNumber") or nested.get("number") or "").strip()
        nname = str(item.get("nutrientName") or nested.get("name") or "").lower()
        unit = str(item.get("unitName") or nested.get("unitName") or "").upper()
        val = item.get("value")
        if val is None:
            val = item.get("amount")

        if val is None:
            continue
        try:
            numeric_val = float(val)
        except (ValueError, TypeError):
            continue

        for key, spec in NUTRIENT_MAP.items():
            matched = (nid in spec["ids"]) or (nnum in spec["numbers"])
            if not matched:
                continue

            if key == "calories":
                # Only accept KCAL directly (skip kJ values so we don't confuse units)
                if unit and unit != "KCAL":
                    continue
                # Prefer primary Energy (1008 / 208) over Atwater variants if already found
                if extracted[key] is None or nid == 1008 or nnum == "208":
                    extracted[key] = round(numeric_val, 2)
            else:
                if extracted[key] is None:
                    extracted[key] = round(numeric_val, 3)

        # Fallback name matching if IDs differ across data types
        if extracted["fiber"] is None and "fiber, total dietary" in nname:
            extracted["fiber"] = round(numeric_val, 3)
        if extracted["sugar"] is None and "sugars, total" in nname:
            extracted["sugar"] = round(numeric_val, 3)

    return extracted


def _normalize_usda_record(food_item: Dict) -> Dict:
    """Normalizes a raw USDA FoodData Central item into NutriTrack's structured format."""
    fdc_id = food_item.get("fdcId")
    description = food_item.get("description", "Unknown Food").strip()
    data_type = food_item.get("dataType", "USDA")
    brand = food_item.get("brandOwner") or food_item.get("brandName") or ""
    category = food_item.get("foodCategory") or ""
    if isinstance(category, dict):
        category = category.get("description", "")

    nutrients_100g = _extract_nutrients_per_100g(food_item)
    portions = []
    for p in food_item.get("foodMeasures") or food_item.get("foodPortions") or []:
        gram_w = p.get("gramWeight")
        label = p.get("disseminationText") or p.get("modifier") or p.get("portionDescription")
        if gram_w and label:
            portions.append({"label": str(label), "grams": float(gram_w)})

    return {
        "fdc_id": fdc_id,
        "description": description,
        "data_type": data_type,
        "brand": brand,
        "category": category,
        "source_label": f"USDA FoodData Central (FDC #{fdc_id} • {data_type})",
        "source_type": "usda",
        "is_verified": True,
        "nutrients_per_100g": nutrients_100g,
        "portions": portions[:6],
    }


def _build_local_fallback_records(query: str) -> List[Dict]:
    """
    Searches NutriTrack's local SQLite food_database ONLY as a clearly labeled
    fallback when USDA has no record or is offline/rate-limited.
    Missing micronutrients remain None (never faked as 0).
    """
    matches = database.search_foods(query) or []
    if not matches:
        meta = food_knowledge.get_culinary_metadata(query)
        for alias in meta.get("usda_queries", []):
            for token in alias.split():
                if len(token) >= 4:
                    matches = database.search_foods(token) or []
                    if matches:
                        break
            if matches:
                break
    records = []
    for row in matches[:5]:
        base_unit = str(row["serving_unit"] or "g")
        gram_match = re.search(r"(\d+(?:\.\d+)?)\s*g", base_unit, re.IGNORECASE)
        if gram_match:
            base_grams = float(gram_match.group(1))
        else:
            s_size = float(row["serving_size"] or 100.0)
            base_grams = s_size if s_size >= 15.0 else 100.0

        scale = 100.0 / base_grams if base_grams > 0 else 1.0
        nutrients_100g: Dict[str, Optional[float]] = {k: None for k in NUTRIENT_MAP}
        nutrients_100g["calories"] = round(float(row["calories"]) * scale, 2)
        nutrients_100g["protein"] = round(float(row["protein"]) * scale, 2)
        nutrients_100g["carbs"] = round(float(row["carbs"]) * scale, 2)
        nutrients_100g["fat"] = round(float(row["fat"]) * scale, 2)
        # Local table stores fiber; keep None if not meaningfully measured or return exact value
        nutrients_100g["fiber"] = round(float(row["fiber"]) * scale, 2) if row["fiber"] is not None else None

        records.append({
            "fdc_id": f"LOCAL-{row['id']}",
            "description": row["name"],
            "data_type": "NutriTrack Local DB",
            "brand": "",
            "category": row["category"],
            "source_label": f"NutriTrack Local Verified Catalog (ID #{row['id']})",
            "source_type": "local_db",
            "is_verified": True,
            "nutrients_per_100g": nutrients_100g,
            "portions": [{"label": f"{row['serving_size']} {row['serving_unit']}", "grams": base_grams}],
        })
    return records


def search_usda_foods(query: str, page_size: int = 8) -> Dict:
    """
    Searches USDA FoodData Central for matching food records.
    Tries the primary query and, if needed, culinary search aliases from food_knowledge.
    Returns:
      {
        "success": bool,
        "status": "ok" | "no_results" | "rate_limited" | "api_error" | "invalid_key",
        "query": str,
        "records": [...],
        "fallback_records": [...],
        "message": str,
        "using_demo_key": bool
      }
    """
    clean_query = (query or "").strip()
    if not clean_query:
        return {
            "success": False,
            "status": "no_results",
            "query": "",
            "records": [],
            "fallback_records": [],
            "message": "Please enter a food name to search USDA FoodData Central.",
            "using_demo_key": is_using_demo_key(),
        }

    meta = food_knowledge.get_culinary_metadata(clean_query)
    candidate_queries = [clean_query]
    for alias in meta.get("usda_queries", []):
        if alias.lower() != clean_query.lower() and alias not in candidate_queries:
            candidate_queries.append(alias)

    api_key = get_usda_api_key()
    all_records: List[Dict] = []
    seen_fdc_ids = set()
    api_status = "ok"
    api_message = ""

    for q in candidate_queries[:2]:
        cache_key = f"search::{q.lower()}::{page_size}"
        cached = _get_cached(cache_key)
        if cached is not None:
            for r in cached:
                if r["fdc_id"] not in seen_fdc_ids:
                    seen_fdc_ids.add(r["fdc_id"])
                    all_records.append(r)
            if all_records:
                break
            continue

        try:
            resp = requests.post(
                f"{USDA_BASE_URL}/foods/search",
                params={"api_key": api_key},
                json={
                    "query": q,
                    "pageSize": page_size,
                    "dataType": ["Foundation", "SR Legacy", "Survey (FNDDS)", "Branded"],
                },
                timeout=10,
            )
            if resp.status_code == 429:
                api_status = "rate_limited"
                api_message = (
                    "USDA FoodData Central API rate limit reached (HTTP 429). "
                    "Configure a personal USDA_API_KEY environment variable for higher limits."
                )
                break
            if resp.status_code in (401, 403):
                api_status = "invalid_key"
                api_message = "USDA FoodData Central API key was rejected (HTTP 401/403). Check USDA_API_KEY."
                break
            resp.raise_for_status()
            data = resp.json()
            foods = data.get("foods") or []
            normalized = [_normalize_usda_record(f) for f in foods]
            # Sort non-branded (Foundation / SR Legacy / Survey) ahead of Branded for better accuracy
            priority = {"Foundation": 0, "SR Legacy": 1, "Survey (FNDDS)": 2, "Branded": 3}
            normalized.sort(key=lambda r: priority.get(r["data_type"], 4))

            _set_cached(cache_key, normalized)
            for r in normalized:
                if r["fdc_id"] not in seen_fdc_ids:
                    seen_fdc_ids.add(r["fdc_id"])
                    all_records.append(r)
            if all_records:
                break

        except requests.Timeout:
            api_status = "api_error"
            api_message = "USDA FoodData Central request timed out. Falling back to local catalog if available."
            break
        except requests.RequestException as exc:
            api_status = "api_error"
            api_message = f"Unable to connect to USDA FoodData Central ({exc.__class__.__name__})."
            break

    fallback_records = _build_local_fallback_records(clean_query)

    if not all_records and api_status == "ok":
        api_status = "no_results"
        api_message = (
            f"No exact USDA FoodData Central record found for '{clean_query}'. "
            "Try searching a broader ingredient name, choose a local catalog match, or enter values manually."
        )

    return {
        "success": len(all_records) > 0,
        "status": api_status,
        "query": clean_query,
        "records": all_records[:page_size],
        "fallback_records": fallback_records,
        "message": api_message or f"Found {len(all_records)} USDA FoodData Central record(s) for '{clean_query}'.",
        "using_demo_key": is_using_demo_key(),
    }


def get_usda_food_detail(fdc_id: Any) -> Optional[Dict]:
    """
    Retrieves complete nutrient details for a specific USDA FDC ID (or LOCAL-<id>).
    """
    fdc_str = str(fdc_id).strip()
    if fdc_str.startswith("LOCAL-"):
        try:
            local_id = int(fdc_str.replace("LOCAL-", ""))
            row = database.get_food_by_id(local_id)
            if row:
                return _build_local_fallback_records(row["name"])[0]
        except Exception:
            return None

    cache_key = f"detail::{fdc_str}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            f"{USDA_BASE_URL}/food/{fdc_str}",
            params={"api_key": get_usda_api_key()},
            timeout=10,
        )
        if resp.status_code != 200:
            return None
        record = _normalize_usda_record(resp.json())
        _set_cached(cache_key, record)
        return record
    except Exception:
        return None


def calculate_nutrition_for_grams(record: Optional[Dict], grams: Optional[float]) -> Dict:
    """
    Scales a nutrition record's per-100g values to the confirmed portion grams.
    CRITICAL: Any nutrient missing (None) in the record remains None and is
    explicitly listed in `missing_nutrients` — NEVER silently replaced with 0.
    """
    if record is None or grams is None or grams <= 0:
        return {
            "grams": grams,
            "nutrients": {k: None for k in NUTRIENT_MAP},
            "missing_nutrients": list(NUTRIENT_MAP.keys()),
            "source_label": record["source_label"] if record else "No nutrition record selected",
            "source_type": record["source_type"] if record else "none",
            "is_verified": bool(record and record.get("is_verified")),
            "fdc_id": record.get("fdc_id") if record else None,
            "matched_description": record.get("description") if record else None,
        }

    factor = float(grams) / 100.0
    per_100g = record.get("nutrients_per_100g", {})
    scaled: Dict[str, Optional[float]] = {}
    missing: List[str] = []

    for key in NUTRIENT_MAP:
        val = per_100g.get(key)
        if val is None:
            scaled[key] = None
            missing.append(key)
        else:
            precision = 1 if key in ("calories", "sodium", "potassium", "calcium") else 2
            scaled[key] = round(float(val) * factor, precision)

    return {
        "grams": round(float(grams), 1),
        "nutrients": scaled,
        "missing_nutrients": missing,
        "source_label": record.get("source_label", "USDA FoodData Central"),
        "source_type": record.get("source_type", "usda"),
        "is_verified": bool(record.get("is_verified", True)),
        "fdc_id": record.get("fdc_id"),
        "matched_description": record.get("description"),
    }
