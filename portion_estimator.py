"""
NutriTrack Smart Portion Estimation Module (Module 3)
Estimates visible food area, uses detected or user-provided plate/reference
calibration, applies food-specific areal density priors with uncertainty bounds,
and explicitly requests manual weight entry whenever visual scale or depth
information is insufficient.
"""

import math
from typing import Dict, List, Optional

import food_knowledge


# Standard reference object areas (cm^2)
REFERENCE_PRESETS: Dict[str, Dict] = {
    "auto": {
        "label": "Auto-detected Plate / Bowl",
        "area_cm2": 530.9,  # Default fallback only when a plate circle IS detected
        "diameter_cm": 26.0,
        "note": "Assumes a standard ~26 cm dinner plate when a plate boundary is visually detected.",
    },
    "dinner_plate_26": {
        "label": "Standard Dinner Plate (26 cm / 10 in)",
        "area_cm2": math.pi * (13.0 ** 2),
        "diameter_cm": 26.0,
        "note": "Calibrated against 26 cm dinner plate.",
    },
    "medium_plate_20": {
        "label": "Medium / Quarter Plate (20 cm / 8 in)",
        "area_cm2": math.pi * (10.0 ** 2),
        "diameter_cm": 20.0,
        "note": "Calibrated against 20 cm side/quarter plate.",
    },
    "thali_plate_32": {
        "label": "Indian Thali Plate (32 cm / 12.5 in)",
        "area_cm2": math.pi * (16.0 ** 2),
        "diameter_cm": 32.0,
        "note": "Calibrated against 32 cm Indian thali platter.",
    },
    "bowl_12": {
        "label": "Standard Bowl / Katori (12 cm)",
        "area_cm2": math.pi * (6.0 ** 2),
        "diameter_cm": 12.0,
        "note": "Calibrated against 12 cm standard bowl/katori.",
    },
    "credit_card": {
        "label": "Reference Card (8.56 x 5.4 cm)",
        "area_cm2": 46.22,
        "diameter_cm": None,
        "note": "Calibrated against a standard ISO ID/bank card.",
    },
    "none": {
        "label": "No Reference Scale Available",
        "area_cm2": None,
        "diameter_cm": None,
        "note": "No physical scale reference selected; visual pixel area alone cannot measure weight.",
    },
}


def resolve_reference_area_cm2(
    reference_type: str = "auto",
    custom_diameter_cm: Optional[float] = None,
    plate_detected: bool = False,
    plate_area_ratio: Optional[float] = None,
) -> Dict:
    """
    Determines the physical reference area (cm^2) and pixel coverage ratio
    for calibrating visible food regions.
    """
    ref_type = (reference_type or "auto").strip().lower()

    if ref_type == "custom_cm" and custom_diameter_cm and custom_diameter_cm > 2.0:
        d = float(custom_diameter_cm)
        area_cm2 = math.pi * ((d / 2.0) ** 2)
        return {
            "calibrated": bool(plate_detected and plate_area_ratio),
            "reference_type": "custom_cm",
            "reference_label": f"Custom Plate/Bowl ({d:.1f} cm diameter)",
            "reference_area_cm2": round(area_cm2, 1),
            "plate_area_ratio": plate_area_ratio,
            "calibration_note": (
                f"Calibrated to user-specified {d:.1f} cm plate/bowl boundary."
                if plate_detected
                else f"User specified {d:.1f} cm plate, but no clear circular plate boundary was detected in the photo."
            ),
        }

    if ref_type == "none":
        return {
            "calibrated": False,
            "reference_type": "none",
            "reference_label": REFERENCE_PRESETS["none"]["label"],
            "reference_area_cm2": None,
            "plate_area_ratio": plate_area_ratio,
            "calibration_note": REFERENCE_PRESETS["none"]["note"],
        }

    preset = REFERENCE_PRESETS.get(ref_type, REFERENCE_PRESETS["auto"])
    if ref_type == "auto" and not plate_detected:
        return {
            "calibrated": False,
            "reference_type": "auto",
            "reference_label": "No plate or reference object detected",
            "reference_area_cm2": None,
            "plate_area_ratio": None,
            "calibration_note": (
                "No clear plate, bowl, or reference object was detected to establish scale. "
                "Image pixel area alone cannot accurately determine food weight."
            ),
        }

    return {
        "calibrated": bool(plate_detected and plate_area_ratio and preset["area_cm2"]),
        "reference_type": ref_type,
        "reference_label": preset["label"],
        "reference_area_cm2": round(float(preset["area_cm2"]), 1) if preset["area_cm2"] else None,
        "plate_area_ratio": plate_area_ratio,
        "calibration_note": preset["note"],
    }


def estimate_portion_for_region(
    food_name: str,
    region_area_ratio: float,
    image_area_px: int,
    region_pixels: int,
    calibration: Dict,
    plate_pixels: Optional[int] = None,
    confidence: float = 0.0,
) -> Dict:
    """
    Estimates portion size in grams for a segmented food region ONLY when
    sufficient visual scale and recognition confidence exist.
    Never treats raw image pixel area alone as accurate food weight.
    """
    meta = food_knowledge.get_culinary_metadata(food_name)
    d_min, d_typ, d_max = meta.get("areal_density", (0.55, 0.78, 1.05))
    typical_g = float(meta.get("typical_serving_g", 180.0))

    limitations: List[str] = [
        "2D photographs cannot directly measure food height, stacking depth, or hidden density.",
        "Added oil, butter, ghee, or sauces cannot be reliably weighed from surface area alone.",
    ]

    area_pct_image = round(region_area_ratio * 100.0, 1)
    area_pct_plate = None
    visible_area_cm2 = None

    if plate_pixels and plate_pixels > 0:
        area_pct_plate = round(min(100.0, (region_pixels / float(plate_pixels)) * 100.0), 1)

    # Strict check: Can we estimate weight from visual area?
    has_scale = bool(calibration.get("calibrated") and calibration.get("reference_area_cm2") and plate_pixels and plate_pixels > 0)
    usable_area = 0.015 <= region_area_ratio <= 0.90

    if not has_scale:
        limitations.insert(0, "No calibrated reference object or plate boundary was available to convert pixels to cm².")
        return {
            "estimated_grams": None,
            "recommended_input_grams": round(typical_g, 0),
            "min_grams": None,
            "max_grams": None,
            "visible_area_cm2": None,
            "area_pct_image": area_pct_image,
            "area_pct_plate": area_pct_plate,
            "portion_confident": False,
            "requires_manual_weight": True,
            "method": "manual_required",
            "status_message": (
                f"Cannot confidently estimate weight of '{food_name}' from this image alone "
                f"(visible area: {area_pct_image}% of frame, no scale calibration). "
                f"Please enter or confirm the weight in grams manually (typical serving ~{int(typical_g)}g)."
            ),
            "limitations": limitations,
        }

    if not usable_area:
        limitations.insert(0, f"Detected region covers {area_pct_image}% of frame, which is too extreme/ambiguous for area-based scaling.")
        return {
            "estimated_grams": None,
            "recommended_input_grams": round(typical_g, 0),
            "min_grams": None,
            "max_grams": None,
            "visible_area_cm2": None,
            "area_pct_image": area_pct_image,
            "area_pct_plate": area_pct_plate,
            "portion_confident": False,
            "requires_manual_weight": True,
            "method": "manual_required",
            "status_message": (
                f"Visual region area ({area_pct_image}% of image) is ambiguous for '{food_name}'. "
                "Please enter the portion weight in grams manually."
            ),
            "limitations": limitations,
        }

    if confidence < 0.35:
        limitations.insert(0, "Food recognition confidence is low, so food density assumptions may be wrong.")
        return {
            "estimated_grams": None,
            "recommended_input_grams": round(typical_g, 0),
            "min_grams": None,
            "max_grams": None,
            "visible_area_cm2": round((region_pixels / float(plate_pixels)) * float(calibration["reference_area_cm2"]), 1),
            "area_pct_image": area_pct_image,
            "area_pct_plate": area_pct_plate,
            "portion_confident": False,
            "requires_manual_weight": True,
            "method": "manual_required",
            "status_message": (
                "Recognition confidence is low; please confirm the food name and enter the weight in grams manually."
            ),
            "limitations": limitations,
        }

    # Calibrated area estimation
    ref_area_cm2 = float(calibration["reference_area_cm2"])
    plate_fraction = min(1.0, region_pixels / float(plate_pixels))
    visible_area_cm2 = round(plate_fraction * ref_area_cm2, 1)

    est_g = round(max(15.0, min(1200.0, visible_area_cm2 * d_typ)), 0)
    min_g = round(max(10.0, visible_area_cm2 * d_min * 0.85), 0)
    max_g = round(min(1500.0, visible_area_cm2 * d_max * 1.15), 0)

    limitations.append("Camera tilt perspective can distort apparent food-to-plate area ratios by ±15–30%.")

    return {
        "estimated_grams": est_g,
        "recommended_input_grams": est_g,
        "min_grams": min_g,
        "max_grams": max_g,
        "visible_area_cm2": visible_area_cm2,
        "area_pct_image": area_pct_image,
        "area_pct_plate": area_pct_plate,
        "portion_confident": True,
        "requires_manual_weight": False,
        "method": "calibrated_plate_area",
        "status_message": (
            f"Estimated ~{int(est_g)}g (uncertainty range {int(min_g)}–{int(max_g)}g) "
            f"from ~{visible_area_cm2} cm² visible area calibrated against {calibration['reference_label']}."
        ),
        "limitations": limitations,
    }
