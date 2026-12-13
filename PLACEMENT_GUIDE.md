# NutriTrack – Placement & Project Viva Preparation Guide

## 1. Project Abstract

**NutriTrack** is an intelligent, full-stack food recognition and personal nutrition analytics system built with **Python Flask**, **SQLite**, **PyTorch/Hugging Face Transformers**, **OpenCV**, **USDA FoodData Central**, and **Chart.js**. Addressing the time-consuming nature of manual diet logging and the lack of support for regional Indian cuisine in existing calorie trackers, NutriTrack lets users upload food photographs, automatically segments and identifies multiple dishes in a single meal (supporting South Indian, North Indian, Asian, and Western cuisines), estimates calibrated portion weights, retrieves verified macro- and micro-nutrient profiles from USDA FoodData Central, and presents real-time daily and weekly analytics alongside a bilingual (**English + Kannada**) voice-capable assistant named **Jake**.

---

## 2. Problem Statement

Conventional nutrition tracking applications suffer from four key limitations:
1. **Manual Entry Fatigue**: Searching, weighing, and typing every meal component manually discourages consistent dietary tracking.
2. **Closed-World Recognition Bias**: Standard public vision models (e.g., Food-101) lack traditional Indian foods such as *Ragi Mudde*, *Jolada Rotti*, *Idli*, *Masala Dosa*, *Sambar*, *Upma*, and *Poha*.
3. **Opaque & Fabricated Estimates**: Many demo apps either misclassify non-food images, invent nutrients for unknown foods, or treat pixel area alone as exact food weight.
4. **Language & Accessibility Barriers**: Few nutrition platforms offer conversational tracking and dietary Q&A in regional languages such as **Kannada (ಕನ್ನಡ)**.

---

## 3. Objectives

1. Build an honest, multi-stage **Computer Vision pipeline** combining closed-set classification (`Food-101 ViT`), open-vocabulary recognition (`OpenAI CLIP`), object detection (`DETR`), and pixel segmentation (`CLIPSeg` + OpenCV) with a strict non-food rejection gate.
2. Integrate **USDA FoodData Central** REST APIs with SQLite caching (`usda_cache`) and preserve missing nutrients safely (`None`/`N/A`) rather than coercing them to `0`.
3. Provide complete catalog, visual, and nutrition support for **10 core Indian dishes** (*Ragi Mudde, Jolada Rotti, Idli, Dosa, Chapati, Rice, Sambar, Biryani, Upma, Poha*) alongside 70+ foods and 27 snacks.
4. Deliver a **Mifflin-St Jeor BMR/TDEE goal engine**, daily hydration tracking, and interactive **7-day / 30-day Chart.js analytics** with downloadable CSV/JSON/PDF weekly reports.
5. Implement **Jake**, a bilingual **English & Kannada** assistant capable of answering real SQLite nutrition queries, checking AI analysis reports, and logging meals via voice or text.

---

## 4. System Architecture Diagram

```mermaid
flowchart TD
    UI["Frontend UI (HTML5 / CSS3 / JS / Chart.js / Web Speech)"] -->|"Photo Upload / API Calls"| Flask["Flask Application Server (app.py)"]
    UI -->|"EN / KN Voice or Text"| Jake["Jake Bilingual Assistant (jake_assistant.py)"]

    Flask -->|"Stage 1-4: Validate, Gate, Classify, Segment"| CV["AI Vision Engine (food_vision.py)"]
    CV --> F101["Food-101 ViT (nateraw/food)"]
    CV --> CLIP["OpenAI CLIP ViT-B/32 + Food Gate"]
    CV --> DETR["DETR ResNet-50 Object Detector"]
    CV --> SEG["OpenCV K-means + CLIPSeg Pixel Masks"]

    Flask -->|"Stage 5-6: Scale Calibration"| Portion["Portion Estimator (portion_estimator.py)"]
    Flask -->|"Stage 7-8: Verified Nutrients"| USDA["USDA FDC Service (usda_service.py)"]
    USDA -->|"REST Lookup + 7-Day Cache"| FDC["USDA FoodData Central API"]

    Jake -->|"Optional Open-Ended AI"| Gemini["Google Gemini API"]
    Jake --> DB["SQLite Database (database.py / nutritrack.db)"]
    Flask --> DB
    USDA --> DB
```

---

## 5. Database ER Diagram

```mermaid
erDiagram
    users ||--|| user_profiles : "has nutrition targets"
    users ||--|| user_preferences : "has UI prefs"
    users ||--o{ meal_logs : "logs daily items"
    users ||--o{ meals : "records meal headers"
    meals ||--o{ meal_items : "contains items"
    users ||--o{ ai_meal_analyses : "runs AI scans"
    ai_meal_analyses ||--o{ ai_meal_analysis_items : "segments regions"
    users ||--o{ water_logs : "tracks hydration"
    users ||--o{ saved_recipes : "bookmarks"
    recipes ||--o{ saved_recipes : "referenced by"
    orders ||--o{ order_items : "contains food"
    foods ||--o{ order_items : "ordered item"

    users {
        int id PK
        text email UK
        text password_hash
        text name
    }
    meal_logs {
        int id PK
        int user_id FK
        text meal_date
        text meal_type
        text food_name
        real calories
        real protein
        real carbs
        real fat
        int analysis_id FK
    }
    ai_meal_analyses {
        int id PK
        int user_id FK
        text meal_date
        text image_path
        text annotated_image_path
        real total_portion_grams
        real total_calories
    }
    ai_meal_analysis_items {
        int id PK
        int analysis_id FK
        text recognized_name
        text confirmed_name
        real recognition_confidence
        real portion_grams
        text nutrition_source
        text fdc_id
    }
```

---

## 6. Module Descriptions

1. **`app.py` (Controller & REST API Layer)**: Handles session management, authentication (`/register`, `/login`, `/logout`), page rendering, file uploads, error handlers (e.g., HTTP 413 oversized payload guard), multi-user authorization checks, CSV/JSON report export (`/export-diary`), and JSON APIs.
2. **`database.py` (Persistence & Analytics Layer)**: Manages SQLite schema creation, indexing (`idx_meal_logs_user_date`, etc.), seeding (`82+` foods, `20` recipes), Mifflin-St Jeor BMR/TDEE calculation, parameterized CRUD queries, water tracking, and multi-day analytics aggregation.
3. **`food_vision.py` (Computer Vision & Segmentation Module)**: Performs magic-byte image verification via Pillow, CLIP Food vs. Non-Food gating, Top-5 prediction fusion (`Food-101 ViT` + `CLIP`), container detection (`DETR`), Lab color-spatial K-means + `CLIPSeg` pixel segmentation, and compressed overlay rendering (`<=1280px`).
4. **`food_knowledge.py` (Multicultural Culinary Knowledge Base)**: Maps regional Indian, Asian, and Western dishes to CLIP prompts, diet classifications, cooking methods, inferred ingredients, USDA aliases, and areal density ranges (`g/cm²`).
5. **`portion_estimator.py` (Calibrated Portion Weight Module)**: Converts detected plate/container pixel diameters into `cm²` visible food area using pinhole projection priors and computes min/median/max weight estimates — requesting manual gram entry whenever scale references are absent.
6. **`usda_service.py` (Verified Nutrition Integration Module)**: Queries USDA FoodData Central `/foods/search`, extracts nutrient IDs/numbers (`1008` kcal, `1003` protein, `1005` carbs, `1004` fat, `1079` fiber, `2000` sugar, minerals/vitamins), caches responses in `usda_cache`, scales per confirmed grams, and preserves missing nutrients as `None`.
7. **`ai_service.py` (Workflow & Ingredient Analysis Orchestrator)**: Coordinates the 10-stage photo analysis pipeline, parses free-text meal descriptions (`analyze_text_ingredients`), and computes custom recipe breakdowns (`analyze_structured_ingredients`).
8. **`jake_assistant.py` (Bilingual Conversational Assistant)**: Processes English, Kannada (`ಕನ್ನಡ`), and Romanized Kannada queries against live SQLite records, handles direct diary meal logging (`log_meal_item`), summarizes AI analysis reports, and optionally calls Gemini (`GEMINI_API_KEY`).

---

## 7. Future Enhancements

1. **Depth-Camera / Stereo Portion Sizing**: Leverage mobile ARCore/ARKit depth maps to estimate food volume (`cm³`) rather than relying on 2D reference plates.
2. **Fine-Tuned Indian Food Segmentation Dataset**: Train a custom YOLOv8-seg / Mask2Former checkpoint on a curated dataset of Karnataka and pan-Indian thalis for higher single-pass accuracy.
3. **Barcode & Packaged Food Scanner**: Decode EAN/UPC barcodes via `pyzbar` to pull exact manufacturer nutrition labels.
4. **Server-Side Neural TTS for Kannada**: Add an optional offline Indic TTS or cloud audio endpoint so Kannada speech output works regardless of local browser voices.
5. **CSRF Protection & PostgreSQL Migration**: Add `Flask-WTF` CSRF tokens and SQLAlchemy/PostgreSQL support for multi-node cloud deployment.

---

## 8. 20 Technical Interview Questions & Answers (Project Viva)

1. **Q: Why did you combine `Food-101` with `OpenAI CLIP` instead of relying on Food-101 alone?**  
   *A:* Food-101 is a closed-set classifier limited to 101 mostly Western dishes (`pizza`, `sushi`, `burger`), so it fails or forces false labels on South/North Indian dishes like *Masala Dosa*, *Ragi Mudde*, or *Jolada Rotti*. Pairing it with `CLIP` zero-shot text-image embeddings allows open-vocabulary classification across multicultural cuisines and supports a Food-vs-Non-Food safety gate.

2. **Q: How do you prevent your AI from falsely claiming a screenshot or landscape photo is food?**  
   *A:* Before reporting food results, `check_is_food_image()` scores the uploaded image with CLIP against food prompts versus non-food prompts (screenshots/documents, landscapes/objects, people/pets). If food probability is `< 34%` without strong DETR/Food-101 confirmation, the pipeline halts with `UNSUPPORTED_NON_FOOD_IMAGE`.

3. **Q: Explain how multi-food segmentation works when a single plate has multiple items.**  
   *A:* `_propose_visual_food_regions()` combines DETR container/food boxes, OpenCV HoughCircles for side bowls (*katoris*), and OpenCV CIE-Lab color-spatial K-means clustering to propose distinct regions. Each region is cropped and classified independently, refined with `CLIPSeg` text-prompted pixel masks, and drawn on a compressed PNG overlay.

4. **Q: Why does NutriTrack refuse to claim exact weight from 2D pixel area alone?**  
   *A:* A single RGB image lacks z-axis depth (stacking height) and internal food porosity/density. Our `portion_estimator.py` therefore requires a calibration reference (e.g., 26 cm plate or credit card) to estimate `cm²` area and outputs a bounded `[min, median, max]` range using dish-specific areal densities (`g/cm²`), falling back to manual gram input when uncalibrated.

5. **Q: How is BMR and TDEE calculated for user targets?**  
   *A:* In `database.py`, we use the **Mifflin-St Jeor equation** (`10*weight_kg + 6.25*height_cm - 5*age + 5` for males, `- 161` for females), multiply by activity factors (`1.2` to `1.9`), apply a caloric deficit/surplus based on the user's goal (`weight_loss`, `muscle_gain`, `maintenance`), and split macros accordingly.

6. **Q: How do you integrate USDA FoodData Central safely when API keys or network fail?**  
   *A:* `usda_service.py` reads `USDA_API_KEY` from environment variables (never hardcoded), caches search/detail responses in SQLite `usda_cache` for 7 days to minimize redundant HTTP calls, handles HTTP 429 rate limits and timeouts cleanly, and falls back to NutriTrack's verified local SQLite catalog when needed.

7. **Q: Why is missing nutrient data stored as `None` instead of `0`?**  
   *A:* Coercing an unreported nutrient (like Fiber or Vitamin C on a branded food entry) to `0` misleads users into thinking a food lacks that nutrient. Preserving `None` lets the UI render `"N/A"` transparently and distinguishes verified zero measurements from missing records.

8. **Q: How did you resolve image upload errors for web-downloaded photos (e.g., `.avif` / `.jfif`)?**  
   *A:* Modern Chrome/Edge browsers on Windows frequently save Google Images as `.avif` or `.jfif`. Pillow 13 decodes both natively, so we updated client-side `accept` filters, JavaScript preview validation, `app.py`, and `food_vision.py` format allowlists while keeping `.gif`, `.svg`, and corrupt bytes rejected.

9. **Q: How did you prevent SQL injection across `database.py`?**  
   *A:* Every SQL statement in `database.py` uses parameterized `?` placeholders (`cursor.execute(sql, params)`) rather than Python string concatenation or f-strings.

10. **Q: What authorization vulnerability did you catch during your QA audit, and how did you fix it?**  
    *A:* `/analysis/<analysis_id>` and `/meal/<log_id>` previously had fallback queries without `user_id` if the scoped lookup returned empty (an **IDOR** vulnerability), and `/uploads/<filename>` could serve `_drafts/*.json`. We removed those un-scoped fallbacks so users can only view/edit/delete their own records (`user_id = session["user_id"]`) and blocked `.json`/`_drafts` downloads under `/uploads/`.

11. **Q: How are user passwords stored?**  
    *A:* Passwords are salted and hashed with `werkzeug.security.generate_password_hash()` and verified using constant-time `check_password_hash()`; plaintext passwords are never logged or stored.

12. **Q: How did you optimize image storage and page load performance?**  
    *A:* High-resolution mobile uploads previously produced ~29 MB uncompressed PNG segmentation overlays. `_render_segmentation_overlay()` now downsamples overlays above `1280px` using `cv2.INTER_AREA` and writes PNG compression level `6` (~95%+ smaller), while SQLite composite indexes (`idx_meal_logs_user_date`, `idx_meals_user_date`, `idx_ai_analyses_user_date`) speed up dashboard/history/analytics queries.

13. **Q: How does Jake AI support both English and Kannada without needing an external LLM?**  
    *A:* `jake_assistant.py` runs an intent engine supporting English, Unicode Kannada (`U+0C80..U+0CFF`), and Kanglish tokens (`naanu`, `ivattu`, `estu`). It maps Kannada dish terms (`ದೋಸೆ`, `ಇಡ್ಲಿ`, `ರಾಗಿ ಮುದ್ದೆ`, `ಜೋಳದ ರೊಟ್ಟಿ`) and speech-to-text variants directly to SQLite summaries, food lookups, AI analysis reports, and diary logging (`database.log_meal_item`). Optional Gemini API enrichment runs only when `GEMINI_API_KEY` is configured.

14. **Q: How does Jake handle voice input and why must it run on `localhost` or `HTTPS`?**  
    *A:* Jake uses the browser's `SpeechRecognition` / `webkitSpeechRecognition` (`en-IN` and `kn-IN`) with timeout cleanup and clear error mapping (`not-allowed`, `no-speech`, `audio-capture`). Browsers block microphone permissions on insecure `http://` origins except `localhost`/`127.0.0.1` for user privacy.

15. **Q: Why does Jake check `speechSynthesis.getVoices()` asynchronously via `onvoiceschanged`?**  
    *A:* Chromium browsers populate installed OS speech voices asynchronously; reading `getVoices()` once immediately can return an empty array. Listening for `onvoiceschanged` reliably detects `kn-IN` voices if installed, and honestly notifies the user once per session if the device lacks a Kannada voice.

16. **Q: How does the app handle oversized or invalid file uploads gracefully?**  
    *A:* Client-side JS checks size (`<= 16 MB`) and allowed extensions before sending, Flask enforces `MAX_CONTENT_LENGTH = 16 MB` with a `@app.errorhandler(413)` JSON/redirect handler, and `food_vision.py` runs `Image.verify()`, minimum dimension (`48x48`), and pixel standard-deviation checks (`BLANK_IMAGE` guard).

17. **Q: Explain how weekly reports and downloadable exports work.**  
    *A:* `database.get_nutrition_analytics(user_id, days=7|30)` aggregates daily calories, protein/carb/fat trends, and meal category counts into JSON rendered by **Chart.js** in `analytics.html`. `/export-diary?format=csv|json&days=<N>` streams filtered CSV (`io.StringIO` + `csv.writer`) or JSON attachments with `Content-Disposition`.

18. **Q: How do you handle concurrent image uploads and slow AI model initialization in Flask?**  
    *A:* `_ModelRegistry` in `food_vision.py` uses `threading.Lock()` for thread-safe lazy model loading, `app.py` warms models in a background daemon thread at startup, and the upload XHR client sets a `180s` timeout with a one-click Retry button.

19. **Q: Why are temporary AI analysis drafts saved as JSON files before saving to SQLite?**  
    *A:* Users often adjust predicted food names, select alternative USDA matches, and tweak gram weights multiple times before committing a meal. Saving intermediate state in `_drafts/<draft_id>.json` allows instant page reloads and stateless recalculation APIs (`/api/analysis/recalculate-item`) without polluting SQLite meal history until the user clicks **Confirm & Save**.

20. **Q: How did you verify all modules end-to-end before submission?**  
    *A:* We executed three automated Python suites (`test_nutritrack.py`, `test_full_platform.py`, and `test_ai_pipeline.py`) plus live HTTP integration tests covering image uploads (`.avif`, `.jpg`, `.gif`, corrupt, blank), USDA lookup, multi-user IDOR isolation, Jake English/Kannada voice-text logging, and weekly report downloads.
