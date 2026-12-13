# NutriTrack – AI Food Recognition & Nutrition Tracking System

**NutriTrack** is a full-stack Python Flask + SQLite web application combining multi-model Computer Vision food recognition, pixel segmentation, portion estimation, verified USDA FoodData Central nutrition lookup, regional Indian food support, interactive weekly analytics, and a bilingual (**English + Kannada / ಕನ್ನಡ**) AI assistant named **Jake**.

---

## 1. Project Overview

NutriTrack helps users log and analyze meals from uploaded food photos, recipe/ingredient text, quick catalog entries, or natural-language chat/voice commands. Every AI prediction and portion estimate is kept strictly transparent: estimated weights and culinary inferences are clearly distinguished from verified USDA FoodData Central and SQLite catalog records, and unrecognized or non-food images never generate fabricated results.

---

## 2. Features List

### Core Nutrition & AI Pipeline
- **AI Food Image Recognition (`/upload`, `/dashboard`)**:
  - Supports `JPG`, `JPEG`, `PNG`, `WEBP`, `AVIF`, `JFIF`, and `BMP` formats (up to 16 MB), drag-and-drop, camera capture, and `Ctrl+V` clipboard paste.
  - Combines **Food-101 ViT** (`nateraw/food`) and **OpenAI CLIP** (`openai/clip-vit-base-patch32`) with a Food-vs-Non-Food CLIP gate.
  - Displays Top-5 predictions with confidence percentages and supports full manual correction.
- **Multi-Food Segmentation & Smart Portion Estimation**:
  - **DETR** (`facebook/detr-resnet-50`) + **OpenCV HoughCircles / Lab K-means** + **CLIPSeg** (`CIDAS/clipseg-rd64-refined`) isolate separate food items and generate compressed visual overlays (`seg_*.png`, max 1280 px).
  - Supports reference calibration (`auto` 26 cm plate, Indian Thali 32 cm, katori bowl 12 cm, credit card, custom cm) and prompts manual gram entry whenever visual scale calibration is absent or uncertain.
- **Nutrition Analysis (`usda_service.py`)**:
  - Live **USDA FoodData Central** search + 7-day SQLite caching (`usda_cache`) and NutriTrack catalog fallback (`82+` foods).
  - Tracks Calories, Protein, Carbohydrates, Fat, Fiber, Sugar, Saturated Fat, Sodium, Potassium, Calcium, Iron, Cholesterol, and Vitamins A/C.
  - Missing nutrients remain `None` (`N/A`) and are never silently replaced with zero.
- **Indian Food Support**:
  - Built-in SQLite catalog, culinary knowledge, portion priors, and CLIP prompts for **Ragi Mudde**, **Jolada Rotti**, **Idli**, **Masala Dosa**, **Chapati / Roti**, **Cooked White/Brown/Curd Rice**, **Sambar**, **Chicken/Veg Biryani**, **Upma**, **Poha**, plus **70+ additional Indian, Asian, and Western dishes & 27 snacks**.

### Tracking, Assistant & Reporting
- **SaaS Dashboard (`/dashboard`)**: Welcome summary, daily macro progress bars, Chart.js daily & 7-day charts, inline AI food scanner, Quick Meal Entry autocomplete, SQLite water intake tracker (`water_logs`), and recent meals filter.
- **Jake AI Nutrition Assistant (`/api/jake-chat`)**:
  - Bilingual **English + Kannada (ಕನ್ನಡ)** + Kanglish support.
  - Browser voice input (`en-IN` / `kn-IN`) and Text-to-Speech output (`speechSynthesis`).
  - Answers live daily calories, protein progress, recent/category meal history, food nutrition, AI analysis reports, water intake, and **logs meals directly to SQLite** (e.g., `"Log 2 idli for breakfast"` or `"1 ಜೋಳದ ರೊಟ್ಟಿ ಸೇರಿಸು"`).
  - Optional Gemini API (`GEMINI_API_KEY`) fallback for open-ended questions.
- **Weekly Reports & Meal History (`/analytics`, `/history`, `/export-diary`)**:
  - 7-day & 30-day Chart.js analytics, itemized history search/filtering/editing, downloadable **CSV** and **JSON** period reports, and **Print / PDF** view.
- **User Accounts, Meals Catalog & Delivery (`/register`, `/login`, `/meals`, `/snacks`, `/delivery`)**:
  - Salted password hashing (`werkzeug.security`), multi-user session isolation, meal recommendations (`/suggestions`), and food delivery cart with auto-logging & live 4-step order tracking.

---

## 3. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.12, Flask 3.x, Werkzeug |
| **Database** | SQLite (`nutritrack.db`, 17 application tables + indexed queries) |
| **AI & Computer Vision** | PyTorch, Hugging Face `transformers` (`nateraw/food`, `openai/clip-vit-base-patch32`, `facebook/detr-resnet-50`, `CIDAS/clipseg-rd64-refined`), OpenCV (`cv2`), Pillow, NumPy |
| **Nutrition & LLM APIs** | USDA FoodData Central REST API, Google Gemini REST API (optional) |
| **Frontend** | HTML5, CSS3 (Responsive Dark/Light SaaS theme), Vanilla JavaScript, Chart.js, Lucide Icons, Web Speech API |

---

## 4. System Architecture

```text
Browser UI (HTML / CSS / JS / Chart.js / Web Speech API)
   │
   ├── HTTP / Multipart Upload ──► Flask Controller (app.py)
   │                                  ├── food_vision.py      (Validation, Food Gate, Food-101, CLIP, DETR, CLIPSeg)
   │                                  ├── portion_estimator.py (Plate calibration, areal density weight range)
   │                                  ├── usda_service.py      (USDA FDC REST API + 7-day SQLite cache)
   │                                  ├── ai_service.py        (Orchestration, ingredient builder, text parser)
   │                                  ├── jake_assistant.py    (EN/KN intent engine, DB logging, Gemini fallback)
   │                                  └── database.py          (Parameterized SQLite queries & schema)
   │
   └── SQLite Storage (nutritrack.db) + Static/Upload Assets (static/uploads/)
```

---

## 5. Database Schema

Core tables in `nutritrack.db` (managed via `database.py:init_db()`):

- `users` (`id`, `email`, `password_hash`, `name`, `created_at`)
- `user_profiles` (`id`, `user_id`, `name`, `age`, `gender`, `height_cm`, `weight_kg`, `activity_level`, `goal`, `diet_preference`, `allergies`, `daily_calorie_target`, `daily_protein_target`, `daily_carb_target`, `daily_fat_target`, `updated_at`) & legacy `user_profile`
- `user_preferences` (`id`, `user_id`, `dark_mode`, `unit_system`, `email_reminders`, `updated_at`)
- `foods` & `food_database` (`id`, `name`, `category`, `serving_size`, `serving_unit`, `calories`, `protein`, `carbs`, `fat`, `fiber`, `diet_type`, `image_url`, `is_snack`, `price`)
- `meal_logs` (`id`, `user_id`, `meal_date`, `meal_type`, `food_name`, `quantity`, `unit`, `calories`, `protein`, `carbs`, `fat`, `image_path`, `logged_at`, `analysis_id`, `nutrition_source`, `portion_grams`, `fiber`, `sugar`) — indexed on `(user_id, meal_date)`
- `meals` (`id`, `user_id`, `meal_date`, `meal_type`, `name`, `total_calories`, `total_protein`, `total_carbs`, `total_fat`, `image_path`, `notes`, `created_at`) & `meal_items` (`id`, `meal_id`, `food_name`, `serving_size`, `serving_unit`, `calories`, `protein`, `carbs`, `fat`)
- `ai_meal_analyses` (`id`, `user_id`, `meal_date`, `meal_type`, `image_path`, `annotated_image_path`, `reference_type`, `plate_detected`, `recognized_foods_json`, `confirmed_foods_json`, `total_portion_grams`, `total_calories`, `total_protein`, `total_carbs`, `total_fat`, `total_fiber`, `total_sugar`, `nutrition_sources_json`, `workflow_status_json`, `notes`, `created_at`) & `ai_meal_analysis_items` (itemized regions, confidence, USDA `fdc_id`, missing nutrient list)
- `water_logs` (`id`, `user_id`, `log_date`, `glasses`, `amount_ml`, `target_glasses`, `updated_at`)
- `recipes` & `saved_recipes` (`user_id`, `recipe_id`)
- `orders` & `order_items` (delivery checkout & status pipeline)
- `usda_cache` (`cache_key`, `payload_json`, `cached_at`)

---

## 6. Installation & Run Commands

### Prerequisites
- Python 3.12 (recommended) and `pip`
- ~2 GB free disk space for Hugging Face CV model weights

### 1. Install Dependencies
```powershell
cd c:\Users\salag\OneDrive\Desktop\projects
pip install -r requirements.txt
```

### 2. Configure Environment Variables (Optional / Recommended)
Create a `.env` file (or set system environment variables — never commit secrets):
```env
USDA_API_KEY=your_usda_fooddata_central_api_key
GEMINI_API_KEY=your_google_gemini_api_key
FLASK_SECRET_KEY=replace_with_a_long_random_secret
```
- If `USDA_API_KEY` is omitted, USDA falls back to rate-limited `DEMO_KEY`.
- If `GEMINI_API_KEY` is omitted, Jake still handles all local SQLite diary queries, nutrition lookups, and meal logging.

### 3. Pre-download Vision Models (Recommended before first upload)
```powershell
python setup_models.py
```

### 4. Run the Application
```powershell
python app.py
```
Or double-click `start.bat` on Windows, then open **http://127.0.0.1:5000** in Chrome or Edge.

---

## 7. Testing Instructions

Run the automated test suites:
```powershell
python test_nutritrack.py
python test_full_platform.py
python test_ai_pipeline.py
```

---

## 8. Known Limitations

1. **2D Image Portion Uncertainty**: Single-view photographs lack depth/thickness data and cannot detect absorbed cooking oil, butter, ghee, or sugar. Always confirm gram weights manually when precision is required.
2. **Food-101 Dataset Scope**: `nateraw/food` covers 101 predominantly Western restaurant classes; Indian and regional dishes depend on CLIP zero-shot prompts and user confirmation.
3. **Browser Voice Support**: Chrome/Edge Web Speech API requires `localhost` or `HTTPS` for microphone capture; Kannada text-to-speech playback depends on the client OS/browser having a `kn-IN` speech voice installed.
4. **USDA API Rate Limits**: Unauthenticated `DEMO_KEY` requests share strict hourly rate limits; configure a free personal `USDA_API_KEY` for sustained usage.
5. **Development Server**: `app.run(...)` uses Flask's built-in Werkzeug server for local demos; production deployments should use a WSGI server (e.g., Gunicorn/Waitress) with CSRF tokens enabled.
