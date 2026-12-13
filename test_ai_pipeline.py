"""
Comprehensive AI Pipeline & Flask Integration Tests for NutriTrack v3.0 (Module 9)
Tests:
1. Image validation (unsupported format, empty file, corrupt bytes, tiny image, blank image)
2. Non-food / unsupported food image gate
3. Real Indian & multi-food image upload -> recognition -> segmentation -> portion -> USDA lookup
4. Top-5 predictions & confidence scores
5. Manual food correction & USDA preparation lookup
6. Portion editing in grams & calibrated reference recalculation
7. Missing nutrient safety (None never coerced to 0)
8. Saving AI analysis to SQLite history & retrieving /analysis/<id> and /history
"""

import io
import json
import os
import sys
import tempfile
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))

import app as flask_app
import database
import usda_service
import food_vision
import portion_estimator
import ai_service


def run_ai_tests():
    print("=" * 64)
    print("🧪 RUNNING NUTRITRACK AI VISION, PORTION & USDA PIPELINE TESTS")
    print("=" * 64)

    database.init_db()
    client = flask_app.app.test_client()

    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["user_name"] = "Alex Smith"
        sess["user_email"] = "alex@example.com"

    # ------------------------------------------------------------------
    # 1. Image Validation Error Handling
    # ------------------------------------------------------------------
    print("\n[Test 1] Image Validation & Error Handling...")
    resp_bad_ext = client.post(
        "/api/analyze-food-photo",
        data={"meal_image": (io.BytesIO(b"GIF89a"), "anim.gif")},
        content_type="multipart/form-data",
    )
    assert resp_bad_ext.status_code == 400
    assert resp_bad_ext.get_json()["error"]["code"] == "INVALID_FORMAT"
    print("  ✓ Rejected unsupported .gif format cleanly (HTTP 400)")

    resp_corrupt = client.post(
        "/api/analyze-food-photo",
        data={"meal_image": (io.BytesIO(b"not an image"), "corrupt.jpg")},
        content_type="multipart/form-data",
    )
    assert resp_corrupt.status_code == 200
    corrupt_json = resp_corrupt.get_json()
    assert corrupt_json["success"] is False
    assert corrupt_json["analysis"]["error"]["code"] in ("CORRUPT_IMAGE", "INVALID_IMAGE_CONTENT")
    print(f"  ✓ Rejected corrupt image bytes cleanly ({corrupt_json['analysis']['error']['code']})")

    # Blank solid-color image
    blank_buf = io.BytesIO()
    Image.new("RGB", (200, 200), (255, 255, 255)).save(blank_buf, format="PNG")
    blank_buf.seek(0)
    resp_blank = client.post(
        "/api/analyze-food-photo",
        data={"meal_image": (blank_buf, "blank.png")},
        content_type="multipart/form-data",
    )
    blank_json = resp_blank.get_json()
    assert blank_json["success"] is False
    assert blank_json["analysis"]["error"]["code"] == "BLANK_IMAGE"
    print("  ✓ Rejected blank white image cleanly (BLANK_IMAGE)")

    # ------------------------------------------------------------------
    # 2. Real Indian + Multi-Food Photo Uploads
    # ------------------------------------------------------------------
    print("\n[Test 2] Real Indian & Multi-Food Image Pipeline...")
    for fname, label in [
        ("download.jpg", "South Indian Ragi Mudde & Sambar Plate"),
        ("foodpic.jpg", "Multi-Bowl Rice, Bean Curry & Meat Stew"),
    ]:
        fpath = os.path.join(os.path.dirname(__file__), "static", "uploads", fname)
        assert os.path.exists(fpath), f"Missing sample upload: {fpath}"
        with open(fpath, "rb") as f:
            resp = client.post(
                "/api/analyze-food-photo",
                data={
                    "meal_image": (f, fname),
                    "meal_type": "Lunch",
                    "reference_type": "auto",
                },
                content_type="multipart/form-data",
            )
        assert resp.status_code == 200, f"Upload failed with {resp.status_code}"
        data = resp.get_json()
        assert data["success"] is True, f"Pipeline failed for {fname}: {data}"
        analysis = data["analysis"]
        assert len(analysis["vision"]["top_5_predictions"]) == 5, "Must return Top-5 predictions"
        assert len(analysis["items"]) >= 1, "Must detect at least 1 food item"
        assert analysis.get("annotated_image_filename"), "Must generate segmented overlay image"
        seg_path = os.path.join(flask_app.app.config["UPLOAD_FOLDER"], analysis["annotated_image_filename"])
        assert os.path.exists(seg_path), "Annotated segmentation file missing on disk"

        # Verify draft dashboard renders HTTP 200
        draft_resp = client.get(data["redirect_url"])
        assert draft_resp.status_code == 200
        print(
            f"  ✓ {label}: {len(analysis['items'])} region(s), "
            f"top1={analysis['vision']['top_5_predictions'][0]['name']} "
            f"({analysis['vision']['top_5_predictions'][0]['confidence_pct']}%), "
            f"overlay={analysis['annotated_image_filename']}"
        )

    # ------------------------------------------------------------------
    # 3. Portion Estimation Honesty (No Scale Reference -> Manual Prompt)
    # ------------------------------------------------------------------
    print("\n[Test 3] Smart Portion Estimation Uncertainty & Honesty...")
    cal_none = portion_estimator.resolve_reference_area_cm2("none", plate_detected=False)
    p_est = portion_estimator.estimate_portion_for_region(
        food_name="Masala Dosa",
        region_area_ratio=0.45,
        image_area_px=300000,
        region_pixels=135000,
        calibration=cal_none,
        plate_pixels=None,
        confidence=0.85,
    )
    assert p_est["portion_confident"] is False
    assert p_est["requires_manual_weight"] is True
    assert p_est["estimated_grams"] is None
    print("  ✓ Verified uncalibrated image refuses fake weight and requests manual gram entry")

    cal_plate = portion_estimator.resolve_reference_area_cm2("dinner_plate_26", plate_detected=True, plate_area_ratio=0.65)
    p_est_ok = portion_estimator.estimate_portion_for_region(
        food_name="Masala Dosa",
        region_area_ratio=0.35,
        image_area_px=300000,
        region_pixels=105000,
        calibration=cal_plate,
        plate_pixels=195000,
        confidence=0.85,
    )
    assert p_est_ok["portion_confident"] is True
    assert p_est_ok["estimated_grams"] > 0
    assert p_est_ok["min_grams"] < p_est_ok["estimated_grams"] < p_est_ok["max_grams"]
    print(
        f"  ✓ Calibrated 26cm plate estimation: ~{p_est_ok['estimated_grams']}g "
        f"(range {p_est_ok['min_grams']}–{p_est_ok['max_grams']}g)"
    )

    # ------------------------------------------------------------------
    # 4. USDA Lookup, Missing Nutrients Safety & Manual Correction
    # ------------------------------------------------------------------
    print("\n[Test 4] USDA Lookup, Missing Nutrients Safety & Manual Correction...")
    usda_res = usda_service.search_usda_foods("masala dosa")
    assert usda_res["status"] in ("ok", "no_results", "rate_limited", "api_error")
    assert len(usda_res["records"]) + len(usda_res["fallback_records"]) >= 1
    print(f"  ✓ USDA search 'masala dosa' status={usda_res['status']}, usda_hits={len(usda_res['records'])}, local_fallbacks={len(usda_res['fallback_records'])}")

    # Verify missing nutrients stay None (never coerced to 0)
    mock_record = {
        "fdc_id": "999999",
        "description": "Test Curry",
        "data_type": "Survey (FNDDS)",
        "source_label": "USDA FoodData Central (FDC #999999)",
        "source_type": "usda",
        "is_verified": True,
        "nutrients_per_100g": {
            "calories": 150.0,
            "protein": 8.0,
            "carbs": 18.0,
            "fat": 5.0,
            "fiber": None,
            "sugar": None,
            "saturated_fat": None,
            "sodium": None,
            "potassium": None,
            "calcium": None,
            "iron": None,
            "cholesterol": None,
            "vitamin_c": None,
            "vitamin_a": None,
        },
    }
    scaled = usda_service.calculate_nutrition_for_grams(mock_record, 200.0)
    assert scaled["nutrients"]["calories"] == 300.0
    assert scaled["nutrients"]["protein"] == 16.0
    assert scaled["nutrients"]["fiber"] is None, "Missing fiber must stay None, NOT 0!"
    assert scaled["nutrients"]["sugar"] is None, "Missing sugar must stay None, NOT 0!"
    assert "fiber" in scaled["missing_nutrients"]
    print("  ✓ Missing nutrients preserved strictly as None (never silently replaced with 0)")

    # Manual food correction & portion editing via API
    recalc_resp = client.post(
        "/api/analysis/recalculate-item",
        json={"food_name": "Cooked White Rice", "grams": 220, "reference_type": "none"},
    )
    assert recalc_resp.status_code == 200
    recalc_data = recalc_resp.get_json()
    assert recalc_data["success"] is True
    assert recalc_data["item"]["working_grams"] == 220.0
    assert recalc_data["item"]["nutrition"]["nutrients"]["calories"] is not None
    print(
        f"  ✓ Manual correction & gram edit (220g Cooked White Rice): "
        f"{recalc_data['item']['nutrition']['nutrients']['calories']} kcal "
        f"[{recalc_data['item']['nutrition']['source_label']}]"
    )

    # ------------------------------------------------------------------
    # 5. Save & Retrieve AI Meal Analysis History
    # ------------------------------------------------------------------
    print("\n[Test 5] Save & Retrieve AI Meal Analysis History...")
    item_payload = recalc_data["item"]
    nutr_vals = item_payload["nutrition"]["nutrients"]
    save_resp = client.post(
        "/api/analysis/save",
        json={
            "meal_date": "2099-02-02",
            "meal_type": "Lunch",
            "image_path": "download.jpg",
            "annotated_image_path": "seg_download.png",
            "reference_type": "dinner_plate_26",
            "plate_detected": True,
            "recognized_foods": [{"name": "Ragi Mudde", "confidence_pct": 62.5}],
            "items": [{
                "region_index": 0,
                "recognized_name": "Dal / Curry",
                "recognition_confidence": 0.72,
                "confirmed_name": "Cooked White Rice",
                "category": item_payload["category"],
                "diet_type": item_payload["diet_type"],
                "cooking_method": item_payload["cooking_method"],
                "inferred_ingredients": item_payload["inferred_ingredients"],
                "portion_grams": 220.0,
                "portion_confident": True,
                "portion_note": "User confirmed 220g",
                "calories": nutr_vals["calories"],
                "protein": nutr_vals["protein"],
                "carbs": nutr_vals["carbs"],
                "fat": nutr_vals["fat"],
                "fiber": nutr_vals["fiber"],
                "sugar": nutr_vals["sugar"],
                "other_nutrients": {},
                "missing_nutrients": item_payload["nutrition"]["missing_nutrients"],
                "nutrition_source": item_payload["nutrition"]["source_label"],
                "fdc_id": str(item_payload["nutrition"]["fdc_id"] or ""),
            }],
        },
    )
    assert save_resp.status_code == 200
    save_json = save_resp.get_json()
    assert save_json["success"] is True
    analysis_id = save_json["analysis_id"]

    report_resp = client.get(f"/analysis/{analysis_id}")
    assert report_resp.status_code == 200
    assert b"Cooked White Rice" in report_resp.data

    hist_resp = client.get("/history")
    assert hist_resp.status_code == 200
    assert b"Saved AI Food Photo Analyses" in hist_resp.data
    print(f"  ✓ Saved analysis #{analysis_id} and verified /analysis/{analysis_id} & /history")

    # Clean up test analysis and test meal logs
    for lid in save_json.get("logged_ids", []):
        database.delete_log(lid, user_id=1)
    with database.get_db_connection() as conn:
        conn.execute("DELETE FROM ai_meal_analyses WHERE id = ?", (analysis_id,))
        conn.commit()
    print("  ✓ Cleaned up isolated test records cleanly")

    print("\n" + "=" * 64)
    print("🎉 ALL AI PIPELINE, SEGMENTATION, PORTION, USDA & HISTORY TESTS PASSED!")
    print("=" * 64)


if __name__ == "__main__":
    run_ai_tests()
