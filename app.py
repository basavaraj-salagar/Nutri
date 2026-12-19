"""
NutriTrack - AI-Based Food Recognition & Nutrition Tracking System
Main Flask Application with SQLite integration, AI food recognition, and personal analytics.
"""

import os
import io
import csv
import json
import time
import uuid
import tempfile
from datetime import date, timedelta
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, jsonify, send_from_directory, session, Response
)
from werkzeug.utils import secure_filename

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import database
import ai_service
import food_vision
import portion_estimator
import usda_service
import jake_assistant

# Initialize Flask App
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "nutritrack_dev_secret_key")

# Context processor to inject user context into all templates
@app.context_processor
def inject_user_context():
    user_id = session.get("user_id")
    current_user = None
    user_pref = {"dark_mode": 0, "unit_system": "metric", "email_reminders": 1}
    today_iso = date.today().isoformat()
    today_display = date.today().strftime("%A, %b %d, %Y")
    nav_notifications = []

    if user_id:
        current_user = database.get_user_by_id(user_id)
        user_pref = database.get_user_preferences(user_id)

    try:
        uid_for_stats = user_id or 1
        sum_today = database.get_daily_summary(today_iso, user_id=uid_for_stats)
        if not sum_today.get("logs"):
            nav_notifications.append({
                "title": "No meals logged today yet",
                "desc": "Upload a food photo or log a meal to track today's intake.",
                "url": url_for("upload_view"),
            })
        else:
            if sum_today.get("is_surplus"):
                nav_notifications.append({
                    "title": f"Calorie target exceeded (+{int(sum_today['surplus_calories'])} kcal)",
                    "desc": "Review your daily summary and balance upcoming meals.",
                    "url": url_for("summary_view"),
                })
            else:
                nav_notifications.append({
                    "title": f"{int(sum_today['remaining_calories'])} kcal remaining today",
                    "desc": f"Protein progress: {sum_today['protein_pct']}% of target.",
                    "url": url_for("dashboard_view"),
                })
    except Exception:
        pass

    return {
        "current_user": current_user,
        "is_logged_in": current_user is not None,
        "user_pref": user_pref,
        "today_date": today_iso,
        "today_display": today_display,
        "nav_notifications": nav_notifications,
        "jake_llm_configured": bool(os.environ.get("GEMINI_API_KEY")),
    }


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login_view", next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def _is_serverless_env():
    serverless_vars = (
        "VERCEL", "VERCEL_ENV", "VERCEL_URL", "VERCEL_REGION",
        "AWS_LAMBDA_FUNCTION_NAME", "AWS_EXECUTION_ENV", "LAMBDA_TASK_ROOT"
    )
    if any(k in os.environ for k in serverless_vars):
        return True
    try:
        test_path = os.path.join(app.root_path, ".write_test")
        with open(test_path, "w") as f:
            f.write("1")
        os.remove(test_path)
        return False
    except Exception:
        return True

if _is_serverless_env():
    UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), "nutritrack_uploads")
else:
    UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "avif", "jfif", "bmp"}
try:
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
except Exception:
    UPLOAD_FOLDER = tempfile.gettempdir()

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB max upload


def allowed_file(filename):
    """Checks whether uploaded file has a supported image extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.errorhandler(413)
def request_entity_too_large(error):
    """Handles oversized image uploads (>16 MB) gracefully."""
    msg = "Image file is too large (maximum allowed size is 16 MB). Please upload a smaller or compressed photo."
    if request.path.startswith("/api/") or request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": False, "error": {"code": "IMAGE_TOO_LARGE", "message": msg}}), 413
    flash(msg, "error")
    return redirect(url_for("upload_view"))


def _save_uploaded_image(file_storage):
    """Saves an uploaded image with a unique timestamped secure filename."""
    safe_name = secure_filename(file_storage.filename or "meal.jpg")
    if "." not in safe_name:
        safe_name = f"{safe_name}.jpg"
    unique_name = f"{int(time.time())}_{uuid.uuid4().hex[:6]}_{safe_name}"
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file_storage.save(save_path)
    return unique_name, save_path


def _save_draft_analysis(payload):
    """Persists a temporary draft AI analysis JSON so interactive dashboard & reloads work."""
    draft_id = uuid.uuid4().hex[:12]
    draft_dir = os.path.join(app.config["UPLOAD_FOLDER"], "_drafts")
    os.makedirs(draft_dir, exist_ok=True)
    draft_path = os.path.join(draft_dir, f"{draft_id}.json")
    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, default=str)
    return draft_id


def _load_draft_analysis(draft_id):
    """Loads a saved draft analysis JSON by ID."""
    safe_id = re_sub_alnum(draft_id)
    draft_path = os.path.join(app.config["UPLOAD_FOLDER"], "_drafts", f"{safe_id}.json")
    if not os.path.exists(draft_path):
        return None
    with open(draft_path, "r", encoding="utf-8") as f:
        return json.load(f)


def re_sub_alnum(val):
    return "".join(c for c in str(val or "") if c.isalnum())


# Initialize database tables on app startup
try:
    database.init_db()
except Exception as e:
    print(f"Database initialization note: {e}")


# -------------------------------------------------------------------------
# Step 1: User Profile & Goals
# -------------------------------------------------------------------------
@app.route("/profile", methods=["GET", "POST"])
def profile_view():
    """
    Step 1: User Profile
    Displays user data, handles BMR/TDEE calculations, and updates SQLite.
    """
    user_id = session.get("user_id", 1)
    if request.method == "POST":
        name = request.form.get("name", "User")
        age = request.form.get("age", 25)
        gender = request.form.get("gender", "male")
        height_cm = request.form.get("height_cm", 175)
        weight_kg = request.form.get("weight_kg", 70)
        activity_level = request.form.get("activity_level", "moderately_active")
        goal = request.form.get("goal", "maintenance")
        diet_preference = request.form.get("diet_preference", "all")
        allergies = request.form.get("allergies", "")

        try:
            age_val = int(age)
            height_val = float(height_cm)
            weight_val = float(weight_kg)
            if not (10 <= age_val <= 120) or not (50 <= height_val <= 250) or not (20 <= weight_val <= 300):
                flash("⚠️ Please enter valid age (10-120), height (50-250 cm), and weight (20-300 kg).", "warning")
                return redirect(url_for("profile_view"))

            database.save_profile(
                name=name.strip() or "User",
                age=age_val,
                gender=gender,
                height_cm=height_val,
                weight_kg=weight_val,
                activity_level=activity_level,
                goal=goal,
                diet_preference=diet_preference,
                user_id=user_id,
                allergies=allergies
            )
            flash("✅ Profile and daily nutrition targets updated successfully!", "success")
        except (ValueError, TypeError):
            flash("❌ Invalid numeric input in profile fields.", "error")
        except Exception as e:
            app.logger.exception("Profile save failed: %s", type(e).__name__)
            flash("❌ Error updating profile.", "error")

        return redirect(url_for("profile_view"))

    profile = database.get_profile(user_id=user_id)
    return render_template("profile.html", profile=profile, active_page="profile")


# -------------------------------------------------------------------------
# Step 2: Upload Meal & Enter Ingredients
# -------------------------------------------------------------------------
@app.route("/upload", methods=["GET", "POST"])
def upload_view():
    """
    Step 2: Upload Meal
    Accepts meal photo or text ingredients and passes to AI Food Recognition.
    """
    if request.method == "POST":
        input_type = request.form.get("input_type", "text")
        meal_type = request.form.get("meal_type", "Lunch")
        image_filename = None

        if input_type == "image":
            # Image upload mode -> Full AI Computer Vision + Segmentation + USDA Pipeline
            if "meal_image" not in request.files:
                flash("No image file provided in upload.", "error")
                return redirect(request.url)

            file = request.files["meal_image"]
            if file.filename == "":
                flash("No image file selected.", "warning")
                return redirect(request.url)

            if not allowed_file(file.filename):
                flash("Invalid image format. Supported formats: JPG, JPEG, PNG, WEBP, AVIF, JFIF, BMP.", "error")
                return redirect(request.url)

            try:
                unique_name, save_path = _save_uploaded_image(file)
                food_hint = request.form.get("food_hint", "").strip()
                reference_type = request.form.get("reference_type", "auto").strip()
                custom_diam_raw = request.form.get("custom_diameter_cm", "").strip()
                try:
                    custom_diam = float(custom_diam_raw) if custom_diam_raw else None
                except ValueError:
                    custom_diam = None

                pipeline_res = ai_service.run_photo_analysis_pipeline(
                    filepath=save_path,
                    original_filename=file.filename,
                    upload_folder=app.config["UPLOAD_FOLDER"],
                    food_hint=food_hint,
                    reference_type=reference_type,
                    custom_diameter_cm=custom_diam,
                )
                pipeline_res["meal_type"] = meal_type
                pipeline_res["today_date"] = date.today().isoformat()
                pipeline_res["image_filename"] = unique_name
                draft_id = _save_draft_analysis(pipeline_res)
            except Exception as exc:
                app.logger.exception("Photo analysis upload error: %s", type(exc).__name__)
                flash("❌ Could not process uploaded image. Please try another JPG, PNG, or WEBP photo.", "error")
                return redirect(url_for("upload_view"))

            return render_template(
                "analysis_dashboard.html",
                analysis=pipeline_res,
                draft_id=draft_id,
                meal_type=meal_type,
                today_date=date.today().isoformat(),
                reference_presets=portion_estimator.REFERENCE_PRESETS,
                active_page="upload",
            )

        else:
            # Text ingredients mode (kept intact)
            ingredients_text = request.form.get("ingredients_text", "").strip()
            if not ingredients_text:
                flash("Please enter at least one food ingredient.", "warning")
                return redirect(request.url)

            detected_items = ai_service.analyze_text_ingredients(ingredients_text)
            today_date = date.today().isoformat()
            return render_template(
                "review.html",
                detected_items=detected_items,
                meal_type=meal_type,
                image_filename=image_filename,
                today_date=today_date,
                active_page="review"
            )

    return render_template(
        "upload.html",
        reference_presets=portion_estimator.REFERENCE_PRESETS,
        active_page="upload"
    )


@app.route("/api/analyze-food-photo", methods=["POST"])
def api_analyze_food_photo():
    """
    JSON API endpoint for staged AI food photo analysis:
    Image Upload -> Validation -> AI Recognition -> Segmentation ->
    Portion Estimation -> USDA Lookup -> Nutrition Calculation.
    """
    if "meal_image" not in request.files:
        return jsonify({"success": False, "error": {"code": "NO_FILE", "message": "No image file provided."}}), 400

    file = request.files["meal_image"]
    if not file or file.filename == "":
        return jsonify({"success": False, "error": {"code": "EMPTY_FILENAME", "message": "Please select an image file."}}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": {"code": "INVALID_FORMAT", "message": "Invalid format. Supported formats: JPG, JPEG, PNG, WEBP, AVIF, JFIF, BMP."},
        }), 400

    try:
        unique_name, save_path = _save_uploaded_image(file)
        meal_type = request.form.get("meal_type", "Lunch")
        food_hint = request.form.get("food_hint", "").strip()
        reference_type = request.form.get("reference_type", "auto").strip()
        custom_diam_raw = request.form.get("custom_diameter_cm", "").strip()
        try:
            custom_diam = float(custom_diam_raw) if custom_diam_raw else None
        except ValueError:
            custom_diam = None

        pipeline_res = ai_service.run_photo_analysis_pipeline(
            filepath=save_path,
            original_filename=file.filename,
            upload_folder=app.config["UPLOAD_FOLDER"],
            food_hint=food_hint,
            reference_type=reference_type,
            custom_diameter_cm=custom_diam,
        )
        pipeline_res["meal_type"] = meal_type
        pipeline_res["today_date"] = date.today().isoformat()
        pipeline_res["image_filename"] = unique_name
        draft_id = _save_draft_analysis(pipeline_res)
    except Exception as exc:
        app.logger.exception("API analyze-food-photo error: %s", type(exc).__name__)
        return jsonify({
            "success": False,
            "error": {"code": "ANALYSIS_ERROR", "message": "Unable to analyze this image right now. Please try another photo or manual entry."},
        }), 500

    return jsonify({
        "success": pipeline_res.get("success", False),
        "draft_id": draft_id,
        "redirect_url": url_for("analysis_draft_view", draft_id=draft_id),
        "analysis": pipeline_res,
    })


@app.route("/analysis/draft/<draft_id>", methods=["GET"])
def analysis_draft_view(draft_id):
    """Renders the interactive Food Analysis Dashboard from a saved analysis draft."""
    pipeline_res = _load_draft_analysis(draft_id)
    if not pipeline_res:
        flash("Analysis session expired or not found. Please upload your photo again.", "warning")
        return redirect(url_for("upload_view"))

    return render_template(
        "analysis_dashboard.html",
        analysis=pipeline_res,
        draft_id=draft_id,
        meal_type=pipeline_res.get("meal_type", "Lunch"),
        today_date=pipeline_res.get("today_date", date.today().isoformat()),
        reference_presets=portion_estimator.REFERENCE_PRESETS,
        active_page="upload",
    )


@app.route("/api/usda/search", methods=["GET", "POST"])
def api_usda_search():
    """Live USDA FoodData Central search endpoint for selecting food & preparation method."""
    data = request.get_json(silent=True) or {}
    q = request.args.get("q") or data.get("q") or ""
    res = usda_service.search_usda_foods(q, page_size=8)
    return jsonify(res)


@app.route("/api/analysis/recalculate-item", methods=["POST"])
def api_recalculate_item():
    """
    Recalculates an individual food item's metadata, USDA match, and nutrients
    when the user corrects the food name, picks a different USDA record/prep method,
    edits portion grams, or updates plate reference calibration.
    """
    data = request.get_json(silent=True) or {}
    food_name = str(data.get("food_name", "")).strip()
    if not food_name:
        return jsonify({"success": False, "error": "Food name is required."}), 400

    grams_raw = data.get("grams")
    try:
        override_grams = float(grams_raw) if grams_raw not in (None, "") else None
    except (ValueError, TypeError):
        override_grams = None

    selected_fdc_id = data.get("selected_fdc_id")
    region_data = data.get("region_data") or {}
    plate_info = data.get("plate_info")
    try:
        image_area_px = int(data.get("image_area_px") or 100000)
    except (ValueError, TypeError):
        image_area_px = 100000
    reference_type = data.get("reference_type", "auto")
    custom_diam_raw = data.get("custom_diameter_cm")
    try:
        custom_diam = float(custom_diam_raw) if custom_diam_raw not in (None, "") else None
    except (ValueError, TypeError):
        custom_diam = None

    calibration = portion_estimator.resolve_reference_area_cm2(
        reference_type=reference_type,
        custom_diameter_cm=custom_diam,
        plate_detected=plate_info is not None,
        plate_area_ratio=plate_info.get("plate_area_ratio") if plate_info else None,
    )

    item_analysis = ai_service.build_item_analysis(
        food_name=food_name,
        region_data=region_data,
        calibration=calibration,
        plate_info=plate_info,
        image_area_px=image_area_px,
        override_grams=override_grams,
        selected_fdc_id=selected_fdc_id,
    )
    return jsonify({"success": True, "item": item_analysis, "calibration": calibration})


@app.route("/api/analysis/recalculate-totals", methods=["POST"])
def api_recalculate_totals():
    """Computes meal-level totals from edited item payloads safely."""
    data = request.get_json(silent=True) or {}
    items = data.get("items") or []
    if not isinstance(items, list):
        return jsonify({"success": False, "error": "items must be a list."}), 400
    items = [item for item in items if isinstance(item, dict)]
    totals = ai_service.compute_meal_totals(items)
    return jsonify({"success": True, "totals": totals})


@app.route("/api/analysis/save", methods=["POST"])
def api_save_analysis():
    """Saves the user-confirmed AI food analysis & meal items into SQLite history."""
    data = request.get_json(silent=True) or {}
    items = data.get("items") or []
    if not items:
        return jsonify({"success": False, "error": "Add at least one food item before saving."}), 400

    user_id = session.get("user_id", 1)
    meal_date = data.get("meal_date") or date.today().isoformat()
    meal_type = data.get("meal_type") or "Lunch"
    image_path = data.get("image_path")
    annotated_image_path = data.get("annotated_image_path")
    reference_type = data.get("reference_type") or "auto"
    plate_detected = bool(data.get("plate_detected"))
    recognized_foods = data.get("recognized_foods") or []
    workflow_status = data.get("workflow_status") or []
    notes = data.get("notes") or ""

    # Mark final workflow stage completed
    for st in workflow_status:
        if st.get("key") == "save":
            st["status"] = "completed"
            st["detail"] = "Saved to SQLite analysis & meal history."
        elif st.get("key") == "confirmation":
            st["status"] = "completed"

    analysis_id, logged_ids = database.save_ai_meal_analysis(
        user_id=user_id,
        meal_date=meal_date,
        meal_type=meal_type,
        image_path=image_path,
        annotated_image_path=annotated_image_path,
        reference_type=reference_type,
        plate_detected=plate_detected,
        recognized_foods=recognized_foods,
        items=items,
        workflow_status=workflow_status,
        notes=notes,
        also_log_to_diary=True,
    )

    return jsonify({
        "success": True,
        "analysis_id": analysis_id,
        "logged_ids": logged_ids,
        "redirect_url": url_for("analysis_report_view", analysis_id=analysis_id),
    })


@app.route("/analysis/<int:analysis_id>", methods=["GET"])
def analysis_report_view(analysis_id):
    """Displays a saved AI food analysis report from SQLite history (scoped to active user)."""
    user_id = session.get("user_id", 1)
    analysis = database.get_ai_meal_analysis_by_id(analysis_id, user_id=user_id)
    if not analysis:
        flash("Saved AI meal analysis not found or access denied.", "error")
        return redirect(url_for("history_view"))

    return render_template(
        "analysis_report.html",
        analysis=analysis,
        active_page="history",
    )


@app.route("/api/analyze-ingredients", methods=["POST"])
def api_analyze_ingredients():
    """
    Analyzes structured ingredients from the recipe builder,
    calculates nutrition totals and individual ingredient breakdowns.
    """
    data = request.get_json(silent=True) or request.form
    dish_name = data.get("dish_name", "").strip()
    cooking_method = data.get("cooking_method", "pan_cooked")
    try:
        portion_multiplier = float(data.get("portion_multiplier", 1.0))
    except (ValueError, TypeError):
        portion_multiplier = 1.0

    raw_ingredients = data.get("ingredients", [])
    if isinstance(raw_ingredients, str):
        try:
            import json
            raw_ingredients = json.loads(raw_ingredients)
        except Exception:
            raw_ingredients = []
    if not isinstance(raw_ingredients, list):
        return jsonify({"success": False, "error": "ingredients must be a list."}), 400
    raw_ingredients = [ing for ing in raw_ingredients if isinstance(ing, dict)]

    analysis = ai_service.analyze_structured_ingredients(
        dish_name=dish_name,
        ingredients_list=raw_ingredients,
        cooking_method=cooking_method,
        portion_multiplier=portion_multiplier
    )
    return jsonify({"success": True, "data": analysis})


@app.route("/api/save-analyzed-meal", methods=["POST"])
def api_save_analyzed_meal():
    """
    Saves an analyzed recipe/dish directly into SQLite meal_logs table.
    """
    data = request.get_json(silent=True) or request.form
    meal_date = data.get("meal_date") or date.today().isoformat()
    meal_type = data.get("meal_type") or "Lunch"
    dish_name = data.get("dish_name", "Analyzed Meal").strip()
    image_path = data.get("image_path", None)

    try:
        total_calories = float(data.get("calories", 0.0))
        total_protein = float(data.get("protein", 0.0))
        total_carbs = float(data.get("carbs", 0.0))
        total_fat = float(data.get("fat", 0.0))
        serving_description = data.get("serving_description", "1 portion")
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid nutrition numbers."}), 400

    user_id = session.get("user_id", 1)
    log_id = database.log_meal_item(
        meal_date=meal_date,
        meal_type=meal_type,
        food_name=dish_name,
        quantity=1.0,
        unit=serving_description,
        calories=total_calories,
        protein=total_protein,
        carbs=total_carbs,
        fat=total_fat,
        image_path=image_path,
        user_id=user_id
    )

    if request.is_json:
        return jsonify({
            "success": True,
            "message": f"🎉 Saved {dish_name} ({total_calories} kcal) to your {meal_type} diary!",
            "log_id": log_id,
            "redirect_url": url_for("summary_view", date=meal_date)
        })

    flash(f"🎉 Saved {dish_name} ({total_calories} kcal) to your {meal_type} diary!", "success")
    return redirect(url_for("summary_view", date=meal_date))


# -------------------------------------------------------------------------
# Step 3 & 5: AI Recognition Review & Save Meal to Diary
# -------------------------------------------------------------------------
@app.route("/save-meal", methods=["POST"])
def save_meal_view():
    """
    Step 5: User Reviews & Log Meals
    Saves confirmed items with adjusted portions to SQLite meal_logs table.
    """
    try:
        total_items = int(request.form.get("total_items", 0))
        meal_date = request.form.get("meal_date", date.today().isoformat())
        meal_type = request.form.get("confirmed_meal_type", "Lunch")
        image_path = request.form.get("image_path", None)

        saved_count = 0
        user_id = session.get("user_id", 1)
        for i in range(total_items):
            food_name = request.form.get(f"food_name_{i}")
            if not food_name:
                continue

            quantity = float(request.form.get(f"quantity_{i}", 1.0))
            unit = request.form.get(f"unit_{i}", "serving")
            calories = float(request.form.get(f"calories_{i}", 0.0))
            protein = float(request.form.get(f"protein_{i}", 0.0))
            carbs = float(request.form.get(f"carbs_{i}", 0.0))
            fat = float(request.form.get(f"fat_{i}", 0.0))

            database.log_meal_item(
                meal_date=meal_date,
                meal_type=meal_type,
                food_name=food_name,
                quantity=quantity,
                unit=unit,
                calories=calories,
                protein=protein,
                carbs=carbs,
                fat=fat,
                image_path=image_path,
                user_id=user_id
            )
            saved_count += 1

        flash(f"🎉 Successfully logged {saved_count} items for {meal_type} on {meal_date}!", "success")
    except Exception as e:
        flash(f"❌ Error saving meal: {str(e)}", "error")

    return redirect(url_for("summary_view", date=meal_date))


# -------------------------------------------------------------------------
# Step 4: Nutrition Database
# -------------------------------------------------------------------------
@app.route("/database", methods=["GET"])
def database_view():
    """
    Step 4: Nutrition Database
    Lists food items, supports real-time search, and category filtering.
    """
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "All")

    if query:
        foods = database.search_foods(query)
    elif category and category != "All":
        foods = database.get_all_foods(category_filter=category)
    else:
        foods = database.get_all_foods()

    return render_template(
        "database.html",
        foods=foods,
        search_query=query,
        selected_category=category,
        active_page="database"
    )


@app.route("/database/add", methods=["POST"])
def add_food_view():
    """
    Step 4: Add Custom Food
    Inserts a custom food into SQLite foods table.
    """
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "Dishes")
    serving_size = request.form.get("serving_size", 100)
    serving_unit = request.form.get("serving_unit", "g")
    calories = request.form.get("calories", 0)
    protein = request.form.get("protein", 0)
    carbs = request.form.get("carbs", 0)
    fat = request.form.get("fat", 0)
    diet_type = request.form.get("diet_type", "all")

    if not name:
        flash("Food name cannot be empty.", "warning")
        return redirect(url_for("database_view"))

    try:
        serving_size_val = float(serving_size)
        calories_val = float(calories)
        protein_val = float(protein)
        carbs_val = float(carbs)
        fat_val = float(fat)
        if serving_size_val <= 0 or min(calories_val, protein_val, carbs_val, fat_val) < 0:
            flash("Serving size must be > 0 and nutrition values cannot be negative.", "warning")
            return redirect(url_for("database_view"))
    except (ValueError, TypeError):
        flash("Please enter valid numeric values for serving size and nutrients.", "error")
        return redirect(url_for("database_view"))

    success = database.add_custom_food(
        name=name,
        category=category,
        serving_size=serving_size_val,
        serving_unit=serving_unit,
        calories=calories_val,
        protein=protein_val,
        carbs=carbs_val,
        fat=fat_val,
        diet_type=diet_type
    )

    if success:
        flash(f"✅ '{name}' was added to the Nutrition Database!", "success")
    else:
        flash(f"⚠️ A food item named '{name}' already exists in the database.", "warning")

    return redirect(url_for("database_view"))


@app.route("/database/quick-log", methods=["POST"])
def quick_log_view():
    """
    Quick log a food directly from the database table into today's diary.
    """
    food_id = request.form.get("food_id")
    meal_type = request.form.get("meal_type", "Snack")
    try:
        quantity = float(request.form.get("quantity", 1.0))
    except (ValueError, TypeError):
        quantity = 0.0
    if quantity <= 0:
        flash("Quantity must be greater than zero.", "warning")
        return redirect(url_for("database_view"))
    today_date = date.today().isoformat()

    food = database.get_food_by_id(food_id)
    if food:
        cal = round(food["calories"] * quantity, 1)
        pro = round(food["protein"] * quantity, 1)
        carb = round(food["carbs"] * quantity, 1)
        fat = round(food["fat"] * quantity, 1)

        user_id = session.get("user_id", 1)
        database.log_meal_item(
            meal_date=today_date,
            meal_type=meal_type,
            food_name=food["name"],
            quantity=quantity,
            unit=food["serving_unit"],
            calories=cal,
            protein=pro,
            carbs=carb,
            fat=fat,
            image_path=food["image_url"],
            user_id=user_id
        )
        flash(f"✅ Added {quantity} &times; {food['name']} to {meal_type}!", "success")
    else:
        flash("Food item not found.", "error")

    return redirect(url_for("summary_view", date=today_date))


# -------------------------------------------------------------------------
# Veg & Non-Veg Meals Menu (Meals & Dinner Specials)
# -------------------------------------------------------------------------
@app.route("/meals", methods=["GET"])
def meals_view():
    """
    Renders the complete Meals & Dinner Specials Menu featuring:
    - 🥗 Veg Meals
    - 🍗 Non-Veg Meals
    - 🌙 Dinner Specials
    - 🍽️ All Meals
    """
    veg_meals = database.get_meals(diet_filter="vegetarian")
    non_veg_meals = database.get_meals(diet_filter="non-veg")
    all_meals = database.get_meals()

    dinner_names = {
        'Palak Paneer', 'Dal Makhani', 'Butter Chicken', 'Chicken Korma',
        'Moong Dal Khichdi', 'Tandoori Roti Basket (3 pcs)', 'Methi Thepla (3 pcs)',
        'Grilled Fish with Steamed Veggies', 'Paneer Butter Masala', 'Veg Biryani', 'Chicken Biryani'
    }
    dinner_meals = [m for m in all_meals if m["name"] in dinner_names or "dinner" in m["category"].lower()]

    today_date = date.today().isoformat()
    user_id = session.get("user_id", 1)
    daily_summary = database.get_daily_summary(today_date, user_id=user_id)

    return render_template(
        "meals.html",
        veg_meals=veg_meals,
        non_veg_meals=non_veg_meals,
        dinner_meals=dinner_meals,
        all_meals=all_meals,
        today_date=today_date,
        daily_summary=daily_summary,
        active_page="meals"
    )


# -------------------------------------------------------------------------
# Snacks Menu (Veg, Non-Veg, All Snacks)
# -------------------------------------------------------------------------
@app.route("/snacks", methods=["GET"])
def snacks_view():
    """
    Renders the complete Snacks Menu featuring:
    - 🥗 Veg Snacks (15 items)
    - 🍗 Non-Veg Snacks (12 items)
    - 🍿 All Snacks (27 items)
    """
    veg_snacks = database.get_snacks(diet_filter="vegetarian")
    non_veg_snacks = database.get_snacks(diet_filter="non-veg")
    all_snacks = database.get_snacks()
    today_date = date.today().isoformat()
    user_id = session.get("user_id", 1)
    daily_summary = database.get_daily_summary(today_date, user_id=user_id)

    return render_template(
        "snacks.html",
        veg_snacks=veg_snacks,
        non_veg_snacks=non_veg_snacks,
        all_snacks=all_snacks,
        today_date=today_date,
        daily_summary=daily_summary,
        active_page="snacks"
    )


@app.route("/api/add-snack", methods=["POST"])
def add_snack_api():
    """
    Adds a selected snack to the user's daily diary.
    Supports both AJAX JSON requests and standard form submissions.
    """
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json
    data = request.get_json(silent=True) or request.form
    user_id = session.get("user_id", 1)

    food_id = data.get("food_id")
    try:
        quantity = float(data.get("quantity", 1.0))
    except (ValueError, TypeError):
        quantity = 0.0
    if quantity <= 0:
        if is_ajax:
            return jsonify({"success": False, "message": "Quantity must be greater than zero."}), 400
        flash("Quantity must be greater than zero.", "warning")
        return redirect(url_for("snacks_view"))

    meal_date = data.get("meal_date", date.today().isoformat())
    meal_type = data.get("meal_type", "Snack")

    food = database.get_food_by_id(food_id)
    if not food:
        if is_ajax:
            return jsonify({"success": False, "message": "Snack item not found."}), 404
        flash("Snack item not found.", "error")
        return redirect(url_for("snacks_view"))

    cal = round(food["calories"] * quantity, 1)
    pro = round(food["protein"] * quantity, 1)
    carb = round(food["carbs"] * quantity, 1)
    fat = round(food["fat"] * quantity, 1)

    log_id = database.log_meal_item(
        meal_date=meal_date,
        meal_type=meal_type,
        food_name=food["name"],
        quantity=quantity,
        unit=food["serving_unit"],
        calories=cal,
        protein=pro,
        carbs=carb,
        fat=fat,
        image_path=food["image_url"],
        user_id=user_id
    )

    updated_summary = database.get_daily_summary(meal_date, user_id=user_id)
    success_msg = f"Added {quantity}x {food['name']} ({cal} kcal) to today's {meal_type}!"

    if is_ajax:
        return jsonify({
            "success": True,
            "message": success_msg,
            "log_id": log_id,
            "item_name": food["name"],
            "calories": cal,
            "summary": {
                "total_calories": updated_summary["total_calories"],
                "total_protein": updated_summary["total_protein"],
                "total_carbs": updated_summary["total_carbs"],
                "total_fat": updated_summary["total_fat"],
                "remaining_calories": updated_summary["remaining_calories"]
            }
        })

    flash(f"✅ {success_msg}", "success")
    return redirect(url_for("summary_view", date=meal_date))


# -------------------------------------------------------------------------
# Landing & Step 6: Personalized Summary & Recommendations
# -------------------------------------------------------------------------
@app.route("/")
def index_view():
    """
    Root route:
    If user is authenticated, redirect to /dashboard.
    If not, show the SaaS marketing landing page.
    """
    if "user_id" in session:
        return redirect(url_for("dashboard_view"))
    return render_template("landing.html", active_page="landing")


@app.route("/landing")
def landing_view():
    """SaaS marketing landing page."""
    return render_template("landing.html", active_page="landing")


@app.route("/summary", methods=["GET"])
def summary_view():
    """
    Step 6: Personalized Summary & Recommendations
    Displays daily calorie/macro breakdown, logged meals, and AI suggestions.
    """
    user_id = session.get("user_id", 1)
    selected_date = request.args.get("date", date.today().isoformat())
    profile = database.get_profile(user_id=user_id)
    summary = database.get_daily_summary(selected_date, user_id=user_id)
    suggestions = database.get_personalized_suggestions(selected_date, user_id=user_id)

    return render_template(
        "summary.html",
        profile=profile,
        summary=summary,
        suggestions=suggestions,
        selected_date=selected_date,
        active_page="summary"
    )


@app.route("/delete-log/<int:log_id>", methods=["POST"])
def delete_meal_log_view(log_id):
    """
    Deletes a logged meal entry from SQLite.
    """
    user_id = session.get("user_id", 1)
    meal_date = request.form.get("date", date.today().isoformat())
    database.delete_log(log_id, user_id=user_id)
    flash("🗑️ Meal entry removed from your diary.", "success")
    return redirect(url_for("summary_view", date=meal_date))


@app.route("/edit-log/<int:log_id>", methods=["POST"])
def edit_meal_log_view(log_id):
    """
    Updates a logged meal's portion/quantity and updates daily nutrition totals.
    """
    user_id = session.get("user_id", 1)
    meal_date = request.form.get("date", date.today().isoformat())
    try:
        new_quantity = float(request.form.get("quantity", 1.0))
        if new_quantity <= 0:
            flash("Portion quantity must be greater than zero.", "warning")
        else:
            success = database.update_meal_log_quantity(log_id, new_quantity, user_id=user_id)
            if success:
                flash(f"✏️ Meal portion updated to {new_quantity} serving(s).", "success")
            else:
                flash("Meal entry not found.", "error")
    except ValueError:
        flash("Invalid quantity entered.", "error")

    return redirect(url_for("summary_view", date=meal_date))


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    """Serves uploaded meal photos reliably while blocking internal draft JSON artifacts."""
    norm = (filename or "").replace("\\", "/").lstrip("/")
    if norm.startswith("_drafts") or "/_drafts/" in norm or norm.lower().endswith(".json"):
        return jsonify({"error": "Not found"}), 404
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# -------------------------------------------------------------------------
# JSON API (for dynamic search or frontend integration)
# -------------------------------------------------------------------------
@app.route("/api/search", methods=["GET"])
def api_search_foods():
    """Returns JSON list of matching foods for autocomplete."""
    q = request.args.get("q", "")
    foods = database.search_foods(q)
    results = [
        {
            "id": f["id"],
            "name": f["name"],
            "category": f["category"],
            "calories": f["calories"],
            "protein": f["protein"],
            "carbs": f["carbs"],
            "fat": f["fat"],
            "serving": f"{f['serving_size']} {f['serving_unit']}"
        }
        for f in foods
    ]
    return jsonify(results)


# -------------------------------------------------------------------------
# Food Delivery System Routes
# -------------------------------------------------------------------------
@app.route("/delivery", methods=["GET"])
def delivery_view():
    """
    Renders the NutriTrack Food Delivery Hub:
    Browse healthy meals and snacks with prices and nutrition,
    manage your delivery cart, and place orders.
    """
    category = request.args.get("cat", "all")
    query = request.args.get("q", "").strip()

    user_id = session.get("user_id", 1)
    foods = database.get_delivery_foods(
        category_filter=category if category != "all" else None,
        search_query=query if query else None
    )
    profile = database.get_profile(user_id=user_id)

    return render_template(
        "delivery.html",
        foods=foods,
        profile=profile,
        selected_category=category,
        search_query=query,
        active_page="delivery"
    )


@app.route("/checkout", methods=["POST"])
def checkout_view():
    """
    Processes delivery checkout:
    Validates cart items, records order into SQLite orders & order_items,
    optionally auto-logs to today's diary, and redirects to live order tracking.
    """
    import json

    customer_name = request.form.get("customer_name", "Valued Customer").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    delivery_slot = request.form.get("delivery_slot", "Instant Delivery (30-40 mins)")
    payment_method = request.form.get("payment_method", "Cash on Delivery")
    auto_log = request.form.get("auto_log", "off") == "on"

    cart_raw = request.form.get("cart_data", "[]")
    try:
        cart_items = json.loads(cart_raw)
    except Exception:
        cart_items = []

    if not cart_items:
        flash("Your delivery cart is empty! Please add items before checking out.", "warning")
        return redirect(url_for("delivery_view"))

    if not address or not phone:
        flash("Please provide your delivery address and phone number.", "warning")
        return redirect(url_for("delivery_view"))

    user_id = session.get("user_id", 1)
    order_id, order_num = database.create_delivery_order(
        customer_name=customer_name,
        phone=phone,
        delivery_address=address,
        delivery_slot=delivery_slot,
        payment_method=payment_method,
        cart_items=cart_items,
        auto_log_to_diary=auto_log,
        user_id=user_id
    )

    if auto_log:
        flash(f"🎉 Order {order_num} confirmed! Meal items were automatically logged to today's diary.", "success")
    else:
        flash(f"🎉 Order {order_num} placed successfully! Tracking your delivery below.", "success")

    return redirect(url_for("track_order_view", order_id=order_id))


@app.route("/track/<int:order_id>", methods=["GET"])
def track_order_view(order_id):
    """
    Live delivery order tracking page with visual pipeline status,
    assigned rider info, delivery address, and nutrition summary.
    """
    order_data = database.get_order_details(order_id)
    if not order_data or order_data["order"]["user_id"] != session.get("user_id", 1):
        flash("Order not found.", "error")
        return redirect(url_for("delivery_view"))

    return render_template(
        "track_order.html",
        order=order_data["order"],
        items=order_data["items"],
        active_page="delivery"
    )


@app.route("/orders", methods=["GET"])
def orders_history_view():
    """
    Lists customer delivery order history with status, items, and re-track options.
    """
    orders = database.get_orders_for_user(session.get("user_id", 1))
    return render_template(
        "orders.html",
        orders=orders,
        active_page="delivery"
    )


@app.route("/api/orders/<int:order_id>/status", methods=["POST"])
def api_update_order_status(order_id):
    """
    API endpoint to advance or test delivery status transitions:
    Confirmed -> Preparing with Fresh Ingredients -> Out for Delivery -> Delivered
    """
    data = request.get_json(silent=True) or request.form
    new_status = data.get("status")
    valid_statuses = [
        "Confirmed",
        "Preparing with Fresh Ingredients",
        "Out for Delivery",
        "Delivered"
    ]
    order_data = database.get_order_details(order_id)
    if not order_data or order_data["order"]["user_id"] != session.get("user_id", 1):
        return jsonify({"success": False, "error": "Order not found."}), 404
    if new_status in valid_statuses:
        database.update_order_status(order_id, new_status)
        return jsonify({"success": True, "status": new_status})
    return jsonify({"success": False, "error": "Invalid status."}), 400


# -------------------------------------------------------------------------
# Authentication Routes (Register, Login, Logout, Forgot Password)
# -------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register_view():
    """User registration page."""
    if "user_id" in session:
        return redirect(url_for("dashboard_view"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        diet_preference = request.form.get("diet_preference", "all")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return render_template("auth/register.html", active_page="register")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return render_template("auth/register.html", active_page="register")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("auth/register.html", active_page="register")

        user_id, error = database.register_user(name, email, password, diet_preference)
        if error:
            flash(error, "error")
            return render_template("auth/register.html", active_page="register")

        session["user_id"] = user_id
        session["user_name"] = name
        session["user_email"] = email
        flash(f"🎉 Welcome to NutriTrack, {name}! Your account has been created.", "success")
        return redirect(url_for("dashboard_view"))

    return render_template("auth/register.html", active_page="register")


@app.route("/login", methods=["GET", "POST"])
def login_view():
    """User login page."""
    if "user_id" in session:
        return redirect(url_for("dashboard_view"))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        user = database.authenticate_user(email, password)
        if user:
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            flash(f"Welcome back, {user['name']}! 👋", "success")
            next_url = request.args.get("next") or ""
            if not (next_url.startswith("/") and not next_url.startswith("//") and "\\" not in next_url):
                next_url = url_for("dashboard_view")
            return redirect(next_url)
        else:
            flash("Invalid email or password. Please try again.", "error")

    return render_template("auth/login.html", active_page="login")


@app.route("/demo-login")
def demo_login_view():
    """Demo login removed; redirects to standard account login or active dashboard."""
    flash("Demo account login has been removed. Please log in or create an account.", "info")
    return redirect(url_for("login_view"))


@app.route("/logout")
def logout_view():
    """Logs the user out and clears the session."""
    session.clear()
    flash("You have been logged out. Stay healthy!", "info")
    return redirect(url_for("landing_view"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password_view():
    """Forgot password interface."""
    # Resetting by email alone would let anyone take over any account, and no
    # email service is configured to send a verified reset link, so this page
    # never changes passwords.
    if request.method == "POST":
        flash(
            "Self-service password reset is not available yet. If you are logged in, "
            "change your password in Settings. Otherwise, contact support.",
            "error",
        )
    return render_template("auth/forgot_password.html", active_page="forgot_password")


# -------------------------------------------------------------------------
# Main Dashboard (Section 5)
# -------------------------------------------------------------------------
@app.route("/dashboard")
def dashboard_view():
    """
    Main SaaS Dashboard:
    - Calories consumed vs target
    - Protein, carbs, and fat breakdown
    - Daily progress bars
    - Today's meals timeline
    - Weekly nutrition Chart.js
    - Quick actions and smart recommendations
    """
    user_id = session.get("user_id", 1)
    selected_date = request.args.get("date", date.today().isoformat())
    profile = database.get_profile(user_id=user_id)
    summary = database.get_daily_summary(selected_date, user_id=user_id)
    today_logs = database.get_logs_for_date(selected_date, user_id=user_id)
    recent_history = database.get_meal_history(user_id=user_id)[:12]
    recent_analyses = database.get_ai_meal_analyses(user_id=user_id, limit=6)
    suggestions = database.get_personalized_suggestions(selected_date, user_id=user_id)
    analytics = database.get_nutrition_analytics(user_id=user_id, days=7)
    water = database.get_water_intake(selected_date, user_id=user_id)

    return render_template(
        "dashboard.html",
        profile=profile,
        summary=summary,
        today_logs=today_logs,
        recent_history=recent_history,
        recent_analyses=recent_analyses,
        suggestions=suggestions,
        analytics=analytics,
        water=water,
        selected_date=selected_date,
        reference_presets=portion_estimator.REFERENCE_PRESETS,
        active_page="dashboard"
    )


# -------------------------------------------------------------------------
# Ingredient-Based Meal Suggestions (Section 7)
# -------------------------------------------------------------------------
@app.route("/meal-ideas")
@app.route("/suggestions")
def meal_ideas_view():
    """Ingredient-based recipe generator page."""
    user_id = session.get("user_id", 1)
    profile = database.get_profile(user_id=user_id)
    recipes = database.get_recipes()
    saved = database.get_saved_recipes_for_user(user_id)
    saved_ids = [r["id"] for r in saved]

    return render_template(
        "meal_ideas.html",
        recipes=recipes,
        saved_ids=saved_ids,
        profile=profile,
        active_page="meal_ideas"
    )


@app.route("/api/suggest-meals", methods=["POST"])
def api_suggest_meals():
    """
    API endpoint that matches user's available ingredients with the recipe database.
    """
    data = request.get_json(silent=True) or request.form
    ingredients = data.get("ingredients", [])
    if isinstance(ingredients, str):
        ingredients = [i.strip() for i in ingredients.split(",") if i.strip()]

    diet_type = data.get("diet_type", "all")
    category = data.get("category", "All")
    max_time = data.get("max_time", 60)

    ranked_recipes = database.match_recipes_by_ingredients(
        user_ingredients=ingredients,
        diet_type=diet_type,
        category=category,
        max_time=max_time
    )

    user_id = session.get("user_id", 1)
    saved = database.get_saved_recipes_for_user(user_id)
    saved_ids = [r["id"] for r in saved]
    for r in ranked_recipes:
        r["is_saved"] = r["id"] in saved_ids

    return jsonify({"success": True, "recipes": ranked_recipes})


@app.route("/api/save-recipe", methods=["POST"])
def api_save_recipe():
    """Toggles saving a recipe for the current user."""
    user_id = session.get("user_id", 1)
    data = request.get_json(silent=True) or request.form
    recipe_id = data.get("recipe_id")

    if not recipe_id:
        return jsonify({"success": False, "error": "Missing recipe_id"}), 400

    try:
        recipe_id = int(recipe_id)
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid recipe_id"}), 400
    if database.is_recipe_saved(user_id, recipe_id):
        database.unsave_recipe_for_user(user_id, recipe_id)
        saved = False
        msg = "Recipe removed from your saved collection."
    else:
        database.save_recipe_for_user(user_id, recipe_id)
        saved = True
        msg = "⭐ Recipe saved to your collection!"

    return jsonify({"success": True, "saved": saved, "message": msg})


@app.route("/saved-recipes")
def saved_recipes_view():
    """Displays user's saved recipes."""
    user_id = session.get("user_id", 1)
    saved = database.get_saved_recipes_for_user(user_id)
    return render_template(
        "saved_recipes.html",
        recipes=saved,
        active_page="meal_ideas"
    )


# -------------------------------------------------------------------------
# Meal Details & Meal History (Section 8)
# -------------------------------------------------------------------------
@app.route("/meal/<int:log_id>")
def meal_details_view(log_id):
    """Detailed view of a specific logged meal (scoped to active user)."""
    user_id = session.get("user_id", 1)
    meal = database.get_meal_details_full(log_id, user_id=user_id)
    if not meal:
        flash("Meal log not found or access denied.", "error")
        return redirect(url_for("history_view"))

    return render_template(
        "meal_details.html",
        meal=meal,
        active_page="history"
    )


@app.route("/history")
def history_view():
    """
    Meal History page with:
    - Search by food name
    - Filter by date range
    - Filter by meal category
    - Itemized cards, edit & delete options
    """
    user_id = session.get("user_id", 1)
    search_q = request.args.get("q", "").strip()
    start_d = request.args.get("start_date", "")
    end_d = request.args.get("end_date", "")
    meal_type = request.args.get("meal_type", "All")

    meals = database.get_meal_history(
        user_id=user_id,
        search_query=search_q if search_q else None,
        start_date=start_d if start_d else None,
        end_date=end_d if end_d else None,
        meal_type=meal_type if meal_type != "All" else None
    )

    total_cals = round(sum(m["calories"] for m in meals), 1)
    total_pro = round(sum(m["protein"] for m in meals), 1)
    total_carb = round(sum(m["carbs"] for m in meals), 1)
    total_fat = round(sum(m["fat"] for m in meals), 1)
    ai_analyses = database.get_ai_meal_analyses(user_id=user_id, limit=25)

    return render_template(
        "history.html",
        meals=meals,
        ai_analyses=ai_analyses,
        total_cals=total_cals,
        total_pro=total_pro,
        total_carb=total_carb,
        total_fat=total_fat,
        search_query=search_q,
        start_date=start_d,
        end_date=end_d,
        meal_type=meal_type,
        active_page="history"
    )


@app.route("/api/delete-meal/<int:log_id>", methods=["POST"])
def api_delete_meal(log_id):
    """Deletes a meal log item."""
    user_id = session.get("user_id", 1)
    database.delete_log(log_id, user_id=user_id)
    if request.is_json:
        return jsonify({"success": True, "message": "Meal log deleted."})
    flash("🗑️ Meal entry removed.", "info")
    return redirect(url_for("history_view"))


@app.route("/api/edit-meal/<int:log_id>", methods=["POST"])
def api_edit_meal(log_id):
    """Edits a saved meal log."""
    user_id = session.get("user_id", 1)
    data = request.get_json(silent=True) or request.form
    food_name = (data.get("food_name") or "").strip()
    if not food_name:
        if request.is_json:
            return jsonify({"success": False, "error": "Food name is required."}), 400
        flash("Food name cannot be empty.", "warning")
        return redirect(url_for("history_view"))

    try:
        quantity = float(data.get("quantity", 1.0))
        calories = float(data.get("calories", 0.0))
        protein = float(data.get("protein", 0.0))
        carbs = float(data.get("carbs", 0.0))
        fat = float(data.get("fat", 0.0))
        if quantity <= 0 or min(calories, protein, carbs, fat) < 0:
            raise ValueError("Out of bounds")
    except (ValueError, TypeError):
        if request.is_json:
            return jsonify({"success": False, "error": "Invalid numeric meal values."}), 400
        flash("Invalid numeric quantity or macro values.", "error")
        return redirect(url_for("history_view"))

    updated = database.update_meal_log_full(log_id, food_name, quantity, calories, protein, carbs, fat, user_id=user_id)
    if not updated:
        if request.is_json:
            return jsonify({"success": False, "error": "Meal entry not found."}), 404
        flash("Meal entry not found or access denied.", "error")
        return redirect(url_for("history_view"))

    if request.is_json:
        return jsonify({"success": True, "message": "Meal updated successfully."})
    flash("💾 Meal updated successfully.", "success")
    return redirect(url_for("history_view"))


# -------------------------------------------------------------------------
# Nutrition Analytics (Section 9)
# -------------------------------------------------------------------------
@app.route("/analytics")
def analytics_view():
    """Nutrition Analytics & Weekly Reports dashboard powered by Chart.js."""
    user_id = session.get("user_id", 1)
    try:
        days = max(1, min(365, int(request.args.get("days", 7))))
    except (ValueError, TypeError):
        days = 7
    analytics = database.get_nutrition_analytics(user_id=user_id, days=days)
    profile = database.get_profile(user_id=user_id)
    cutoff_date = (date.today() - timedelta(days=days - 1)).isoformat()
    all_hist = database.get_meal_history(user_id=user_id) or []
    period_meals = [m for m in all_hist if (m["meal_date"] or "") >= cutoff_date][:25]

    return render_template(
        "analytics.html",
        analytics=analytics,
        profile=profile,
        period_meals=period_meals,
        days=days,
        active_page="analytics"
    )


@app.route("/api/water-intake", methods=["GET", "POST"])
def api_water_intake():
    """Returns or updates real SQLite daily water intake for the active user."""
    user_id = session.get("user_id", 1)
    if request.method == "GET":
        log_date = request.args.get("date") or date.today().isoformat()
        return jsonify({"success": True, "water": database.get_water_intake(log_date, user_id=user_id)})

    data = request.get_json(silent=True) or request.form or {}
    log_date = data.get("date") or date.today().isoformat()
    try:
        delta = int(data.get("delta_glasses", 0))
    except (ValueError, TypeError):
        delta = 0
    set_val = data.get("set_glasses")
    try:
        set_glasses = int(set_val) if set_val not in (None, "") else None
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid glass count."}), 400

    water = database.update_water_intake(
        log_date, user_id=user_id, delta_glasses=delta, set_glasses=set_glasses
    )
    return jsonify({"success": True, "water": water})


@app.route("/api/analytics-data")
def api_analytics_data():
    """Returns analytics data as JSON for dynamic Chart.js rendering."""
    user_id = session.get("user_id", 1)
    try:
        days = max(1, min(365, int(request.args.get("days", 7))))
    except (ValueError, TypeError):
        days = 7
    analytics = database.get_nutrition_analytics(user_id=user_id, days=days)
    return jsonify(analytics)


# -------------------------------------------------------------------------
# Settings, Preferences & Export (Section 12)
# -------------------------------------------------------------------------
@app.route("/settings", methods=["GET", "POST"])
def settings_view():
    """User Settings & Preferences page."""
    user_id = session.get("user_id", 1)
    user = database.get_user_by_id(user_id)
    pref = database.get_user_preferences(user_id)
    profile = database.get_profile(user_id=user_id)

    if request.method == "POST":
        unit_system = request.form.get("unit_system", "metric")
        dark_mode = 1 if request.form.get("dark_mode") else 0
        email_reminders = 1 if request.form.get("email_reminders") else 0

        database.update_user_preferences(
            user_id=user_id,
            dark_mode=dark_mode,
            unit_system=unit_system,
            email_reminders=email_reminders
        )

        # Handle password change if provided
        new_password = request.form.get("new_password", "")
        if new_password:
            current_password = request.form.get("current_password", "")
            if "user_id" not in session or not user:
                flash("Please log in to change your password.", "error")
            elif len(new_password) < 6:
                flash("New password must be at least 6 characters.", "error")
            elif not database.authenticate_user(user["email"], current_password):
                flash("Current password is incorrect. Password was not changed.", "error")
            else:
                database.reset_user_password(user["email"], new_password)
                flash("🔒 Password updated successfully!", "success")

        flash("⚙️ Preferences saved successfully!", "success")
        return redirect(url_for("settings_view"))

    return render_template(
        "settings.html",
        user=user,
        pref=pref,
        profile=profile,
        active_page="settings"
    )


@app.route("/api/toggle-dark-mode", methods=["POST"])
def api_toggle_dark_mode():
    """Quick API toggle for Dark Mode."""
    user_id = session.get("user_id", 1)
    data = request.get_json(silent=True) or request.form
    raw_dm = data.get("dark_mode", 0)
    try:
        dark_mode = 1 if int(raw_dm) else 0
    except (ValueError, TypeError):
        dark_mode = 1 if str(raw_dm).lower() in ("true", "on", "yes") else 0
    database.update_user_preferences(user_id=user_id, dark_mode=dark_mode)
    return jsonify({"success": True, "dark_mode": dark_mode})


@app.route("/export-diary")
def export_diary():
    """Exports user's full or N-day weekly meal history as a CSV or JSON report."""
    user_id = session.get("user_id", 1)
    fmt = request.args.get("format", "csv").lower()
    days_raw = request.args.get("days")
    meals = database.get_meal_history(user_id=user_id)
    filename_prefix = "nutritrack_diary"
    if days_raw:
        try:
            days = max(1, min(365, int(days_raw)))
            cutoff_date = (date.today() - timedelta(days=days - 1)).isoformat()
            meals = [m for m in meals if (m["meal_date"] or "") >= cutoff_date]
            filename_prefix = f"nutritrack_{days}day_report"
        except (ValueError, TypeError):
            pass

    if fmt == "json":
        return Response(
            json.dumps(meals, indent=2, default=str),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment;filename={filename_prefix}.json"}
        )

    # CSV Format
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Meal Type", "Food Name", "Quantity", "Unit", "Calories (kcal)", "Protein (g)", "Carbs (g)", "Fat (g)"])
    for m in meals:
        writer.writerow([
            m["meal_date"], m["meal_type"], m["food_name"],
            m["quantity"], m["unit"], m["calories"],
            m["protein"], m["carbs"], m["fat"]
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={filename_prefix}.csv"}
    )


# -------------------------------------------------------------------------
# About NutriTrack (Section 12)
# -------------------------------------------------------------------------
@app.route("/about")
def about_view():
    """About NutriTrack page."""
    return render_template("about.html", active_page="about")


@app.route("/analyze")
def analyze_redirect():
    """Alias for /upload."""
    return redirect(url_for("upload_view"))


def _apply_jake_cors_headers(response):
    """Applies safe CORS headers for Jake API responses when cross-origin is used."""
    origin = (request.headers.get("Origin") or "").strip()
    if not origin:
        return response
    allowed_env = (os.environ.get("ALLOWED_CORS_ORIGINS") or "").strip()
    if allowed_env == "*":
        response.headers["Access-Control-Allow-Origin"] = "*"
    elif allowed_env:
        allowed_list = {o.strip() for o in allowed_env.split(",") if o.strip()}
        if origin in allowed_list:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
    else:
        host_origin = request.host_url.rstrip("/")
        if origin == host_origin or origin.startswith(("http://localhost", "http://127.0.0.1", "https://localhost", "https://127.0.0.1")):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    return response


@app.route("/api/jake-chat", methods=["POST", "OPTIONS"])
def api_jake_chat():
    """Jake AI bilingual (English + Kannada) nutrition assistant endpoint."""
    if request.method == "OPTIONS":
        return _apply_jake_cors_headers(Response(status=204))

    # Strict session scoping: ignore any user_id spoofed in client payload
    user_id = session.get("user_id", 1)
    lang = "en"
    try:
        if request.is_json:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                resp = jsonify({
                    "success": False,
                    "error_code": "invalid_json",
                    "reply": "Invalid request payload. Please send a valid JSON object.",
                })
                resp.status_code = 400
                return _apply_jake_cors_headers(resp)
        else:
            data = request.form or {}

        raw_message = data.get("message", "")
        raw_lang = data.get("lang", "en")
        lang = raw_lang if raw_lang in ("en", "kn") else "en"
        message = raw_message.strip() if isinstance(raw_message, str) else ""

        if not message:
            resp = jsonify({
                "success": False,
                "error_code": "empty_message",
                "reply": (
                    "ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ಟೈಪ್ ಮಾಡಿ."
                    if lang == "kn"
                    else "Please enter a question in English or ಕನ್ನಡ (Kannada)."
                ),
                "mode": "validation",
                "ai_configured": bool(os.environ.get("GEMINI_API_KEY")),
                "llm_configured": bool(os.environ.get("GEMINI_API_KEY")),
            })
            resp.status_code = 400
            return _apply_jake_cors_headers(resp)

        if len(message) > 1000:
            message = message[:1000]

        result = jake_assistant.ask_jake(message=message, lang=lang, user_id=user_id)
        status = 200 if result.get("success", True) else 503
        resp = jsonify(result)
        resp.status_code = status
        return _apply_jake_cors_headers(resp)
    except Exception as exc:
        app.logger.exception("Jake chat endpoint failed (%s)", type(exc).__name__)
        resp = jsonify({
            "success": False,
            "error_code": "server_error",
            "reply": (
                "ಜೇಕ್ ಸೇವೆ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಸಂಪರ್ಕವನ್ನು ಪರಿಶೀಲಿಸಿ ಮತ್ತು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."
                if lang == "kn"
                else "Jake is temporarily unavailable. Please check the connection and try again."
            ),
            "mode": "error",
        })
        resp.status_code = 500
        return _apply_jake_cors_headers(resp)


# -------------------------------------------------------------------------
# Application Entry Point
# -------------------------------------------------------------------------
if __name__ == "__main__":
    import threading

    def _warm_cv_models():
        try:
            food_vision.preload_all_models()
        except Exception as exc:
            print(f"Background CV model warm-up note: {exc}")

    threading.Thread(target=_warm_cv_models, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    print("=" * 60)
    print("🥗 NutriTrack - AI Food Recognition & Tracking System")
    print(f"🚀 Server running on http://127.0.0.1:{port}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=port, debug=False)
