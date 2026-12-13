"""
NutriTrack Multicultural Culinary Knowledge Base
Provides culinary metadata (cuisine category, vegetarian/non-vegetarian status,
inferred typical ingredients, cooking methods, USDA search aliases, and areal
density parameters for image-based portion estimation).

Note: Recognition is NOT restricted to this list. Any food recognized by
Food-101, CLIP open-vocabulary classification, or manually entered by the user
falls back gracefully to dynamic metadata + live USDA FoodData Central lookup.
"""

from typing import Dict, List, Optional, Tuple


# Each entry defines culinary metadata and portion density priors (g/cm^2).
# Inferred ingredients are explicitly labeled as AI/culinary inferences, not
# verified facts about the user's specific preparation.
CULINARY_CATALOG: List[Dict] = [
    # =========================================================================
    # SOUTH INDIAN
    # =========================================================================
    {
        "name": "Masala Dosa",
        "aliases": ["dosa", "masala dosa", "plain dosa", "rava dosa", "paper dosa", "set dosa"],
        "clip_prompt": "a photo of crispy golden south indian masala dosa crepe on a plate",
        "category": "South Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Pan-roasted / Tawa (fermented batter)",
        "inferred_ingredients": ["Fermented rice and urad dal batter", "Spiced potato masala", "Onion", "Mustard seeds", "Cooking oil or ghee"],
        "usda_queries": ["dosa", "masala dosa", "indian crepe lentil rice"],
        "areal_density": (0.28, 0.38, 0.52),
        "typical_serving_g": 180.0,
        "serving_label": "1 dosa (180g)"
    },
    {
        "name": "Idli",
        "aliases": ["idli", "idly", "steamed idli", "rava idli"],
        "clip_prompt": "a photo of white round steamed south indian idli rice cakes",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Steamed (fermented batter)",
        "inferred_ingredients": ["Fermented parboiled rice", "Urad dal (black gram)", "Salt", "Water"],
        "usda_queries": ["idli", "steamed rice cake lentil"],
        "areal_density": (0.55, 0.72, 0.90),
        "typical_serving_g": 120.0,
        "serving_label": "2 pieces (120g)"
    },
    {
        "name": "Sambar",
        "aliases": ["sambar", "sambhar", "south indian lentil stew"],
        "clip_prompt": "a photo of south indian sambar lentil vegetable stew in a bowl",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Boiled & tempered (Simmered)",
        "inferred_ingredients": ["Toor dal (pigeon peas)", "Tamarind", "Drumstick / mixed vegetables", "Sambar spices", "Curry leaves", "Oil"],
        "usda_queries": ["sambar lentil stew", "lentil vegetable soup"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 150.0,
        "serving_label": "1 bowl (150g)"
    },
    {
        "name": "Coconut Chutney",
        "aliases": ["coconut chutney", "white chutney", "chutney"],
        "clip_prompt": "a photo of white south indian coconut chutney in a small bowl",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Ground fresh & tempered",
        "inferred_ingredients": ["Grated fresh coconut", "Roasted gram dal", "Green chili", "Mustard seeds", "Curry leaves"],
        "usda_queries": ["coconut chutney", "coconut condiment"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 45.0,
        "serving_label": "1 small katori (45g)"
    },
    {
        "name": "Medu Vada",
        "aliases": ["vada", "medu vada", "uzhunnu vada", "urad vada"],
        "clip_prompt": "a photo of crispy brown donut-shaped south indian medu vada",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Deep-fried",
        "inferred_ingredients": ["Urad dal batter", "Onion", "Black pepper", "Curry leaves", "Frying oil"],
        "usda_queries": ["medu vada", "urad dal fritter", "lentil fritter"],
        "areal_density": (0.50, 0.68, 0.85),
        "typical_serving_g": 80.0,
        "serving_label": "2 pieces (80g)"
    },
    {
        "name": "Uttapam",
        "aliases": ["uttapam", "onion uttapam", "uthappam"],
        "clip_prompt": "a photo of thick south indian uttapam pancake topped with onions and tomatoes",
        "category": "South Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Pan-cooked / Tawa",
        "inferred_ingredients": ["Fermented rice-lentil batter", "Onion", "Tomato", "Green chili", "Oil or ghee"],
        "usda_queries": ["uttapam", "rice lentil pancake"],
        "areal_density": (0.45, 0.62, 0.80),
        "typical_serving_g": 170.0,
        "serving_label": "1 uttapam (170g)"
    },
    {
        "name": "Upma",
        "aliases": ["upma", "rava upma", "semolina upma"],
        "clip_prompt": "a photo of south indian rava upma cooked semolina with vegetables",
        "category": "South Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Roasted & simmered",
        "inferred_ingredients": ["Semolina (sooji/rava)", "Onion", "Mustard seeds", "Curry leaves", "Peas/carrots", "Oil or ghee"],
        "usda_queries": ["upma", "semolina cooked"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Pongal",
        "aliases": ["pongal", "ven pongal", "khara pongal"],
        "clip_prompt": "a photo of south indian ven pongal rice and lentil porridge with cashews",
        "category": "South Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Pressure-cooked & tempered",
        "inferred_ingredients": ["Rice", "Moong dal", "Ghee", "Black pepper", "Cumin", "Cashews"],
        "usda_queries": ["pongal rice", "rice and lentils cooked"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Curd Rice",
        "aliases": ["curd rice", "thayir sadam", "dahi chawal", "yogurt rice"],
        "clip_prompt": "a photo of creamy white indian curd rice garnished with mustard seeds and curry leaves",
        "category": "South Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Boiled & tempered",
        "inferred_ingredients": ["Cooked white rice", "Plain yogurt / curd", "Mustard seeds", "Curry leaves", "Ginger"],
        "usda_queries": ["curd rice", "rice with yogurt"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 220.0,
        "serving_label": "1 bowl (220g)"
    },
    {
        "name": "Ragi Mudde",
        "aliases": ["ragi mudde", "ragi ball", "ragi balls", "finger millet ball"],
        "clip_prompt": "a photo of dark brown round south indian ragi mudde finger millet balls with sambar or curry",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Steamed & rolled finger millet dough",
        "inferred_ingredients": ["Finger millet flour (ragi)", "Water", "Salt", "Often served with sambar or bassaru"],
        "usda_queries": ["millet cooked", "finger millet", "ragi"],
        "areal_density": (0.85, 1.05, 1.25),
        "typical_serving_g": 200.0,
        "serving_label": "1 ball (200g)"
    },
    {
        "name": "Jolada Rotti",
        "aliases": ["jolada rotti", "jowar roti", "jowar bhakri", "jolad rotti", "sorghum roti"],
        "clip_prompt": "a photo of rustic south indian jolada rotti jowar sorghum millet flatbread",
        "category": "South Indian",
        "diet_type": "Vegan",
        "cooking_method": "Hand-patted & dry-roasted on tawa",
        "inferred_ingredients": ["Jowar / sorghum flour", "Hot water", "Salt", "Often served with yennegai or chutney"],
        "usda_queries": ["sorghum flatbread", "jowar roti", "sorghum grain cooked"],
        "areal_density": (0.22, 0.30, 0.40),
        "typical_serving_g": 90.0,
        "serving_label": "2 rottis (90g)"
    },

    # =========================================================================
    # NORTH INDIAN & PAN-INDIAN STAPLES
    # =========================================================================
    {
        "name": "Chapati / Roti",
        "aliases": ["chapati", "roti", "phulka", "tandoori roti", "whole wheat roti"],
        "clip_prompt": "a photo of indian whole wheat chapati roti flatbread on a plate",
        "category": "North Indian",
        "diet_type": "Vegan",
        "cooking_method": "Dry-roasted on tawa / Tandoor",
        "inferred_ingredients": ["Whole wheat flour (atta)", "Water", "Optional ghee/oil brush"],
        "usda_queries": ["chapati", "roti whole wheat flatbread"],
        "areal_density": (0.20, 0.28, 0.38),
        "typical_serving_g": 80.0,
        "serving_label": "2 rotis (80g)"
    },
    {
        "name": "Paratha",
        "aliases": ["paratha", "aloo paratha", "gobi paratha", "lachha paratha", "plain paratha"],
        "clip_prompt": "a photo of flaky golden pan-fried indian paratha flatbread",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Pan-fried on tawa",
        "inferred_ingredients": ["Whole wheat flour", "Potato or vegetable stuffing (if stuffed)", "Ghee or oil", "Spices"],
        "usda_queries": ["paratha", "indian flatbread whole wheat"],
        "areal_density": (0.32, 0.45, 0.60),
        "typical_serving_g": 120.0,
        "serving_label": "1 paratha (120g)"
    },
    {
        "name": "Naan",
        "aliases": ["naan", "butter naan", "garlic naan", "tandoori naan"],
        "clip_prompt": "a photo of charred tandoori garlic butter naan bread",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Tandoor baked",
        "inferred_ingredients": ["Refined wheat flour (maida)", "Yogurt", "Yeast/baking powder", "Butter or ghee", "Garlic"],
        "usda_queries": ["naan bread", "garlic naan"],
        "areal_density": (0.28, 0.38, 0.50),
        "typical_serving_g": 95.0,
        "serving_label": "1 naan (95g)"
    },
    {
        "name": "Cooked White Rice",
        "aliases": ["white rice", "steamed rice", "basmati rice", "rice", "jeera rice"],
        "clip_prompt": "a photo of steamed fluffy white basmati rice",
        "category": "Indian & Asian Staple",
        "diet_type": "Vegan",
        "cooking_method": "Boiled / Steamed",
        "inferred_ingredients": ["White or basmati rice", "Water", "Salt"],
        "usda_queries": ["rice white cooked", "basmati rice cooked"],
        "areal_density": (0.55, 0.75, 0.98),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Brown Rice",
        "aliases": ["brown rice", "cooked brown rice"],
        "clip_prompt": "a photo of cooked whole grain brown rice in a bowl",
        "category": "Healthy Staple",
        "diet_type": "Vegan",
        "cooking_method": "Boiled / Steamed",
        "inferred_ingredients": ["Whole grain brown rice", "Water"],
        "usda_queries": ["rice brown cooked"],
        "areal_density": (0.55, 0.75, 0.95),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Dal Tadka / Yellow Lentils",
        "aliases": ["dal", "dal tadka", "dal fry", "yellow dal", "lentil curry", "toor dal"],
        "clip_prompt": "a photo of yellow indian dal tadka lentil curry in a bowl",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Simmered & tempered",
        "inferred_ingredients": ["Yellow lentils (toor/moong dal)", "Onion", "Tomato", "Garlic", "Cumin", "Turmeric", "Ghee or oil"],
        "usda_queries": ["dal tadka", "lentils cooked", "yellow lentils curry"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Dal Makhani",
        "aliases": ["dal makhani", "black dal"],
        "clip_prompt": "a photo of rich creamy dark brown dal makhani lentil curry with cream swirl",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Slow-simmered",
        "inferred_ingredients": ["Whole black urad dal", "Kidney beans", "Tomato puree", "Butter", "Cream", "Spices"],
        "usda_queries": ["dal makhani", "black lentils butter curry"],
        "areal_density": (0.80, 1.00, 1.20),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Palak Paneer",
        "aliases": ["palak paneer", "saag paneer", "spinach paneer"],
        "clip_prompt": "a photo of green indian palak paneer spinach curry with cottage cheese cubes",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Blanched & simmered",
        "inferred_ingredients": ["Spinach puree", "Paneer (cottage cheese)", "Onion", "Garlic", "Ginger", "Cream/oil", "Spices"],
        "usda_queries": ["palak paneer", "saag paneer", "spinach cottage cheese curry"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Paneer Butter Masala",
        "aliases": ["paneer butter masala", "paneer tikka masala", "shahi paneer", "kadai paneer", "paneer curry"],
        "clip_prompt": "a photo of orange-red creamy paneer butter masala curry with cottage cheese cubes",
        "category": "North Indian",
        "diet_type": "Vegetarian",
        "cooking_method": "Simmered in gravy",
        "inferred_ingredients": ["Paneer (cottage cheese)", "Tomato-cashew gravy", "Butter", "Cream", "Onion", "Garam masala"],
        "usda_queries": ["paneer butter masala", "paneer curry", "cottage cheese tomato curry"],
        "areal_density": (0.78, 0.98, 1.20),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Chole / Chana Masala",
        "aliases": ["chole", "chana masala", "chole bhature", "chickpea curry"],
        "clip_prompt": "a photo of spicy indian chole chickpea curry in a bowl",
        "category": "North Indian",
        "diet_type": "Vegan",
        "cooking_method": "Simmered",
        "inferred_ingredients": ["Chickpeas (kabuli chana)", "Onion", "Tomato", "Chole masala spices", "Ginger-garlic", "Oil"],
        "usda_queries": ["chana masala", "chickpea curry", "chickpeas cooked"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Rajma Masala",
        "aliases": ["rajma", "rajma chawal", "kidney bean curry"],
        "clip_prompt": "a photo of red kidney bean rajma curry with rice",
        "category": "North Indian",
        "diet_type": "Vegan",
        "cooking_method": "Pressure-cooked & simmered",
        "inferred_ingredients": ["Red kidney beans (rajma)", "Onion", "Tomato", "Ginger-garlic", "Spices", "Oil"],
        "usda_queries": ["rajma", "kidney beans cooked", "kidney bean curry"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Aloo Gobi",
        "aliases": ["aloo gobi", "cauliflower potato curry", "mixed veg sabzi"],
        "clip_prompt": "a photo of indian aloo gobi potato and cauliflower dry curry",
        "category": "North Indian",
        "diet_type": "Vegan",
        "cooking_method": "Pan-cooked / Stir-fried",
        "inferred_ingredients": ["Potato", "Cauliflower", "Onion", "Turmeric", "Cumin", "Oil"],
        "usda_queries": ["aloo gobi", "cauliflower potato curry"],
        "areal_density": (0.55, 0.72, 0.92),
        "typical_serving_g": 160.0,
        "serving_label": "1 bowl (160g)"
    },
    {
        "name": "Chicken Biryani",
        "aliases": ["chicken biryani", "biryani", "hyderabadi biryani", "dum biryani"],
        "clip_prompt": "a photo of aromatic layered indian chicken biryani rice dish with spices and chicken pieces",
        "category": "Indian Main",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Dum steamed / Layered",
        "inferred_ingredients": ["Basmati rice", "Marinated chicken", "Yogurt", "Fried onions", "Ghee/oil", "Biryani spices", "Saffron/mint"],
        "usda_queries": ["chicken biryani", "biryani chicken rice"],
        "areal_density": (0.65, 0.85, 1.10),
        "typical_serving_g": 320.0,
        "serving_label": "1 plate (320g)"
    },
    {
        "name": "Veg Biryani / Pulao",
        "aliases": ["veg biryani", "vegetable biryani", "pulao", "vegetable pulao", "tahari"],
        "clip_prompt": "a photo of colorful indian vegetable biryani or pulao rice with peas and carrots",
        "category": "Indian Main",
        "diet_type": "Vegetarian",
        "cooking_method": "Steamed / One-pot cooked",
        "inferred_ingredients": ["Basmati rice", "Carrots, peas, beans", "Onion", "Whole spices", "Oil or ghee"],
        "usda_queries": ["vegetable biryani", "vegetable pilaf rice"],
        "areal_density": (0.60, 0.78, 1.00),
        "typical_serving_g": 280.0,
        "serving_label": "1 plate (280g)"
    },
    {
        "name": "Butter Chicken",
        "aliases": ["butter chicken", "chicken makhani", "chicken tikka masala"],
        "clip_prompt": "a photo of creamy orange-red indian butter chicken curry in a bowl",
        "category": "North Indian",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Grilled & simmered in gravy",
        "inferred_ingredients": ["Chicken breast/thigh", "Tomato puree", "Butter", "Heavy cream", "Cashews", "Spices"],
        "usda_queries": ["butter chicken", "chicken tikka masala"],
        "areal_density": (0.78, 0.98, 1.20),
        "typical_serving_g": 220.0,
        "serving_label": "1 bowl (220g)"
    },
    {
        "name": "Chicken Curry",
        "aliases": ["chicken curry", "indian chicken curry", "murgh curry", "home style chicken curry"],
        "clip_prompt": "a photo of spiced indian chicken curry gravy with chicken pieces",
        "category": "Indian Main",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Simmered in onion-tomato masala",
        "inferred_ingredients": ["Chicken pieces", "Onion", "Tomato", "Ginger-garlic paste", "Curry spices", "Cooking oil"],
        "usda_queries": ["chicken curry", "indian chicken curry"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 220.0,
        "serving_label": "1 bowl (220g)"
    },
    {
        "name": "Tandoori Chicken / Chicken Tikka",
        "aliases": ["tandoori chicken", "chicken tikka", "grilled chicken", "chicken kebab"],
        "clip_prompt": "a photo of charred red-orange indian tandoori chicken tikka pieces",
        "category": "North Indian",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Tandoor / Char-grilled",
        "inferred_ingredients": ["Chicken", "Yogurt marinade", "Ginger-garlic paste", "Kashmiri chili", "Lemon juice", "Spices"],
        "usda_queries": ["tandoori chicken", "chicken tikka", "chicken breast roasted"],
        "areal_density": (0.70, 0.92, 1.15),
        "typical_serving_g": 180.0,
        "serving_label": "1 serving (180g)"
    },
    {
        "name": "Egg Curry",
        "aliases": ["egg curry", "anda curry", "egg masala"],
        "clip_prompt": "a photo of boiled eggs in spiced tomato onion indian egg curry",
        "category": "Indian Main",
        "diet_type": "Eggetarian",
        "cooking_method": "Boiled & simmered",
        "inferred_ingredients": ["Boiled chicken eggs", "Onion", "Tomato", "Spices", "Cooking oil"],
        "usda_queries": ["egg curry", "hard boiled egg"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 220.0,
        "serving_label": "2 eggs + gravy (220g)"
    },
    {
        "name": "Fish Curry",
        "aliases": ["fish curry", "meen curry", "fish fry", "indian fish"],
        "clip_prompt": "a photo of indian fish curry with pieces of fish in spiced gravy",
        "category": "Indian Main",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Simmered / Pan-fried",
        "inferred_ingredients": ["Fish fillets/steaks", "Onion/coconut", "Tomato or tamarind", "Turmeric", "Chili", "Oil"],
        "usda_queries": ["fish curry", "fish cooked"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 bowl (200g)"
    },
    {
        "name": "Khichdi",
        "aliases": ["khichdi", "moong dal khichdi", "khichuri"],
        "clip_prompt": "a photo of comforting yellow indian rice and lentil khichdi porridge",
        "category": "Indian Homemade",
        "diet_type": "Vegetarian",
        "cooking_method": "Pressure-cooked",
        "inferred_ingredients": ["Rice", "Yellow moong dal", "Turmeric", "Cumin", "Ghee"],
        "usda_queries": ["khichdi", "rice and lentils cooked"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 240.0,
        "serving_label": "1 bowl (240g)"
    },
    {
        "name": "Poha",
        "aliases": ["poha", "kanda poha", "flattened rice"],
        "clip_prompt": "a photo of yellow indian kanda poha flattened rice with peanuts and coriander",
        "category": "Indian Breakfast",
        "diet_type": "Vegan",
        "cooking_method": "Steamed & tempered",
        "inferred_ingredients": ["Flattened rice (poha)", "Onion", "Peanuts", "Mustard seeds", "Turmeric", "Lemon", "Oil"],
        "usda_queries": ["poha", "rice flakes cooked"],
        "areal_density": (0.45, 0.62, 0.80),
        "typical_serving_g": 160.0,
        "serving_label": "1 bowl (160g)"
    },

    # =========================================================================
    # INDIAN SNACKS & STREET FOOD
    # =========================================================================
    {
        "name": "Samosa",
        "aliases": ["samosa", "aloo samosa", "punjabi samosa"],
        "clip_prompt": "a photo of golden crispy triangular fried indian samosa pastries",
        "category": "Indian Snack",
        "diet_type": "Vegan",
        "cooking_method": "Deep-fried",
        "inferred_ingredients": ["Refined flour pastry", "Spiced mashed potato", "Green peas", "Cumin", "Frying oil"],
        "usda_queries": ["samosa", "vegetable samosa"],
        "areal_density": (0.55, 0.72, 0.90),
        "typical_serving_g": 90.0,
        "serving_label": "1 piece (90g)"
    },
    {
        "name": "Pani Puri / Golgappa",
        "aliases": ["pani puri", "golgappa", "puchka"],
        "clip_prompt": "a photo of indian pani puri hollow crispy puris with spiced water and potato",
        "category": "Indian Snack",
        "diet_type": "Vegan",
        "cooking_method": "Deep-fried & assembled fresh",
        "inferred_ingredients": ["Crisp puris", "Potato & chickpea filling", "Mint-tamarind spiced water"],
        "usda_queries": ["pani puri", "snack mix"],
        "areal_density": (0.35, 0.50, 0.70),
        "typical_serving_g": 150.0,
        "serving_label": "6 pieces (150g)"
    },
    {
        "name": "Pav Bhaji",
        "aliases": ["pav bhaji", "bhaji pav"],
        "clip_prompt": "a photo of spicy red mashed vegetable pav bhaji with buttered bread rolls",
        "category": "Indian Street Food",
        "diet_type": "Vegetarian",
        "cooking_method": "Mashed & pan-griddled",
        "inferred_ingredients": ["Mixed vegetables & potato", "Pav bread rolls", "Butter", "Tomato", "Pav bhaji masala"],
        "usda_queries": ["pav bhaji", "vegetable curry bread roll"],
        "areal_density": (0.65, 0.85, 1.08),
        "typical_serving_g": 280.0,
        "serving_label": "1 plate (280g)"
    },
    {
        "name": "Dhokla",
        "aliases": ["dhokla", "khaman dhokla"],
        "clip_prompt": "a photo of spongy yellow steamed gujarati khaman dhokla squares with mustard seeds",
        "category": "Indian Snack",
        "diet_type": "Vegan",
        "cooking_method": "Steamed & tempered",
        "inferred_ingredients": ["Gram flour (besan)", "Lemon/citric acid", "Mustard seeds", "Curry leaves", "Oil"],
        "usda_queries": ["dhokla", "chickpea flour cake"],
        "areal_density": (0.50, 0.68, 0.85),
        "typical_serving_g": 120.0,
        "serving_label": "3 pieces (120g)"
    },
    {
        "name": "Pakora / Bhajji",
        "aliases": ["pakora", "pakoda", "onion pakoda", "bhajji", "paneer pakora"],
        "clip_prompt": "a photo of crispy fried indian onion pakora fritters",
        "category": "Indian Snack",
        "diet_type": "Vegan",
        "cooking_method": "Deep-fried",
        "inferred_ingredients": ["Gram flour (besan) batter", "Onion / vegetables", "Spices", "Frying oil"],
        "usda_queries": ["pakora", "vegetable fritter"],
        "areal_density": (0.45, 0.62, 0.80),
        "typical_serving_g": 100.0,
        "serving_label": "1 serving (100g)"
    },
    {
        "name": "Paneer Tikka",
        "aliases": ["paneer tikka", "grilled paneer"],
        "clip_prompt": "a photo of char-grilled spiced paneer tikka cubes with bell peppers on skewers",
        "category": "Indian Starter",
        "diet_type": "Vegetarian",
        "cooking_method": "Tandoor / Char-grilled",
        "inferred_ingredients": ["Paneer cubes", "Yogurt marinade", "Bell peppers & onion", "Spices", "Oil"],
        "usda_queries": ["paneer tikka", "paneer cheese grilled"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 160.0,
        "serving_label": "6 pieces (160g)"
    },
    {
        "name": "Momos / Dumplings",
        "aliases": ["momos", "dumplings", "veg momos", "chicken momos", "gyoza", "dim sum"],
        "clip_prompt": "a photo of steamed dumplings or momos with red chili chutney",
        "category": "Asian & Indian Snack",
        "diet_type": "Unknown (Veg or Non-Veg filling)",
        "cooking_method": "Steamed (or pan-fried)",
        "inferred_ingredients": ["Refined flour wrapper", "Cabbage/carrot or minced chicken filling", "Garlic", "Soy/chili sauce"],
        "usda_queries": ["dumplings steamed", "chicken dumplings", "vegetable dumplings"],
        "areal_density": (0.55, 0.72, 0.90),
        "typical_serving_g": 150.0,
        "serving_label": "6 pieces (150g)"
    },

    # =========================================================================
    # ASIAN CUISINE
    # =========================================================================
    {
        "name": "Fried Rice",
        "aliases": ["fried rice", "veg fried rice", "egg fried rice", "chicken fried rice"],
        "clip_prompt": "a photo of asian stir fried rice with vegetables or egg in a bowl or plate",
        "category": "Asian",
        "diet_type": "Unknown (Veg, Egg, or Chicken)",
        "cooking_method": "Wok stir-fried",
        "inferred_ingredients": ["Cooked rice", "Carrots, peas, spring onion", "Soy sauce", "Oil", "Optional egg/chicken"],
        "usda_queries": ["fried rice", "fried rice vegetable", "fried rice chicken"],
        "areal_density": (0.60, 0.80, 1.02),
        "typical_serving_g": 250.0,
        "serving_label": "1 bowl (250g)"
    },
    {
        "name": "Noodles / Chow Mein",
        "aliases": ["noodles", "hakka noodles", "chow mein", "ramen", "pad thai", "stir fry noodles"],
        "clip_prompt": "a photo of stir fried noodles hakka chow mein or ramen bowl",
        "category": "Asian",
        "diet_type": "Unknown (Veg or Non-Veg)",
        "cooking_method": "Wok stir-fried / Boiled",
        "inferred_ingredients": ["Wheat or rice noodles", "Cabbage, bell pepper, carrot", "Soy sauce", "Garlic", "Oil"],
        "usda_queries": ["chow mein noodles", "ramen noodles", "lo mein"],
        "areal_density": (0.50, 0.70, 0.92),
        "typical_serving_g": 240.0,
        "serving_label": "1 bowl (240g)"
    },
    {
        "name": "Sushi",
        "aliases": ["sushi", "maki", "nigiri", "sushi roll"],
        "clip_prompt": "a photo of japanese sushi rolls and nigiri on a plate",
        "category": "Asian",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Rolled & steamed rice",
        "inferred_ingredients": ["Sushi rice", "Nori seaweed", "Raw or cooked fish/avocado/cucumber", "Rice vinegar"],
        "usda_queries": ["sushi", "sushi roll"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 180.0,
        "serving_label": "6-8 pieces (180g)"
    },
    {
        "name": "Spring Rolls",
        "aliases": ["spring rolls", "spring roll", "egg roll"],
        "clip_prompt": "a photo of crispy golden fried asian spring rolls",
        "category": "Asian",
        "diet_type": "Vegetarian",
        "cooking_method": "Deep-fried",
        "inferred_ingredients": ["Thin pastry wrapper", "Shredded cabbage, carrot, noodles", "Frying oil"],
        "usda_queries": ["spring rolls vegetable", "egg roll"],
        "areal_density": (0.50, 0.68, 0.85),
        "typical_serving_g": 120.0,
        "serving_label": "2 rolls (120g)"
    },

    # =========================================================================
    # WESTERN & GLOBAL CUISINE
    # =========================================================================
    {
        "name": "Pizza",
        "aliases": ["pizza", "cheese pizza", "pepperoni pizza", "margherita pizza"],
        "clip_prompt": "a photo of baked pizza with melted cheese and toppings",
        "category": "Western",
        "diet_type": "Vegetarian",
        "cooking_method": "Oven-baked",
        "inferred_ingredients": ["Wheat pizza crust", "Tomato sauce", "Mozzarella cheese", "Herbs/toppings", "Olive oil"],
        "usda_queries": ["pizza cheese", "pizza margherita"],
        "areal_density": (0.35, 0.48, 0.65),
        "typical_serving_g": 220.0,
        "serving_label": "2 slices (220g)"
    },
    {
        "name": "Burger",
        "aliases": ["burger", "hamburger", "cheeseburger", "veggie burger", "chicken burger"],
        "clip_prompt": "a photo of a burger sandwich with bun patty lettuce and cheese",
        "category": "Western",
        "diet_type": "Unknown (Veg or Non-Veg patty)",
        "cooking_method": "Grilled / Pan-seared",
        "inferred_ingredients": ["Burger bun", "Beef/chicken/veggie patty", "Cheese slice", "Lettuce, tomato", "Sauce"],
        "usda_queries": ["hamburger", "cheeseburger", "veggie burger"],
        "areal_density": (0.65, 0.88, 1.15),
        "typical_serving_g": 200.0,
        "serving_label": "1 burger (200g)"
    },
    {
        "name": "French Fries",
        "aliases": ["french fries", "fries", "potato fries"],
        "clip_prompt": "a photo of golden fried potato french fries",
        "category": "Western Snack",
        "diet_type": "Vegan",
        "cooking_method": "Deep-fried",
        "inferred_ingredients": ["Potatoes", "Vegetable frying oil", "Salt"],
        "usda_queries": ["french fries", "potatoes french fried"],
        "areal_density": (0.35, 0.50, 0.68),
        "typical_serving_g": 130.0,
        "serving_label": "1 medium portion (130g)"
    },
    {
        "name": "Pasta",
        "aliases": ["pasta", "spaghetti", "penne", "macaroni", "alfredo", "bolognese"],
        "clip_prompt": "a photo of cooked pasta spaghetti or penne with tomato or cream sauce",
        "category": "Western",
        "diet_type": "Vegetarian",
        "cooking_method": "Boiled & tossed in sauce",
        "inferred_ingredients": ["Durum wheat pasta", "Tomato or cream sauce", "Olive oil/butter", "Cheese", "Herbs"],
        "usda_queries": ["pasta cooked tomato sauce", "spaghetti cooked"],
        "areal_density": (0.60, 0.82, 1.05),
        "typical_serving_g": 250.0,
        "serving_label": "1 bowl (250g)"
    },
    {
        "name": "Sandwich",
        "aliases": ["sandwich", "club sandwich", "grilled sandwich", "veg sandwich", "chicken sandwich"],
        "clip_prompt": "a photo of sliced sandwich bread with vegetable or meat filling",
        "category": "Western / Breakfast",
        "diet_type": "Unknown (Veg or Non-Veg)",
        "cooking_method": "Toasted / Fresh assembled",
        "inferred_ingredients": ["Bread slices", "Cheese or spread", "Cucumber, tomato, lettuce", "Optional chicken/egg"],
        "usda_queries": ["sandwich", "grilled cheese sandwich", "chicken sandwich"],
        "areal_density": (0.50, 0.68, 0.90),
        "typical_serving_g": 160.0,
        "serving_label": "1 sandwich (160g)"
    },
    {
        "name": "Mixed Green Salad",
        "aliases": ["salad", "caesar salad", "greek salad", "green salad", "vegetable salad"],
        "clip_prompt": "a photo of fresh mixed green vegetable salad in a bowl",
        "category": "Salad / Healthy",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Lettuce/greens", "Tomato", "Cucumber", "Onion/peppers", "Salad dressing"],
        "usda_queries": ["salad vegetable tossed", "caesar salad"],
        "areal_density": (0.25, 0.38, 0.55),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Grilled Chicken Breast",
        "aliases": ["grilled chicken", "chicken breast", "roasted chicken", "chicken steak"],
        "clip_prompt": "a photo of grilled or roasted chicken breast fillet on a plate",
        "category": "Western / High Protein",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Grilled / Pan-seared",
        "inferred_ingredients": ["Chicken breast", "Olive oil", "Pepper, herbs, salt"],
        "usda_queries": ["chicken breast grilled", "chicken breast roasted"],
        "areal_density": (0.85, 1.10, 1.35),
        "typical_serving_g": 160.0,
        "serving_label": "1 fillet (160g)"
    },
    {
        "name": "Salmon Fillet",
        "aliases": ["salmon", "grilled salmon", "fish fillet"],
        "clip_prompt": "a photo of cooked pink grilled salmon fillet",
        "category": "Western / High Protein",
        "diet_type": "Non-Vegetarian",
        "cooking_method": "Pan-seared / Baked",
        "inferred_ingredients": ["Salmon fillet", "Olive oil/butter", "Lemon", "Herbs"],
        "usda_queries": ["salmon cooked", "salmon atlantic baked"],
        "areal_density": (0.85, 1.08, 1.32),
        "typical_serving_g": 150.0,
        "serving_label": "1 fillet (150g)"
    },
    {
        "name": "Omelette / Scrambled Eggs",
        "aliases": ["omelette", "omelet", "scrambled eggs", "fried egg"],
        "clip_prompt": "a photo of cooked yellow egg omelette or scrambled eggs on a plate",
        "category": "Breakfast",
        "diet_type": "Eggetarian",
        "cooking_method": "Pan-cooked",
        "inferred_ingredients": ["Whole eggs", "Butter or oil", "Salt/pepper", "Optional onion/tomato"],
        "usda_queries": ["omelet egg", "eggs scrambled", "egg fried"],
        "areal_density": (0.50, 0.68, 0.88),
        "typical_serving_g": 120.0,
        "serving_label": "2-egg omelette (120g)"
    },
    {
        "name": "Boiled Eggs",
        "aliases": ["boiled egg", "boiled eggs", "hard boiled egg"],
        "clip_prompt": "a photo of peeled sliced hard boiled eggs",
        "category": "Breakfast / High Protein",
        "diet_type": "Eggetarian",
        "cooking_method": "Boiled",
        "inferred_ingredients": ["Whole chicken eggs", "Pinch of salt/pepper"],
        "usda_queries": ["egg whole cooked hard-boiled"],
        "areal_density": (0.75, 0.95, 1.15),
        "typical_serving_g": 100.0,
        "serving_label": "2 eggs (100g)"
    },
    {
        "name": "Oatmeal / Porridge",
        "aliases": ["oatmeal", "oats", "porridge", "overnight oats"],
        "clip_prompt": "a photo of cooked oatmeal porridge bowl topped with fruit or nuts",
        "category": "Breakfast",
        "diet_type": "Vegetarian",
        "cooking_method": "Boiled / Simmered",
        "inferred_ingredients": ["Rolled oats", "Milk or water", "Optional fruit/honey/nuts"],
        "usda_queries": ["oatmeal cooked", "oats regular cooked"],
        "areal_density": (0.75, 0.95, 1.12),
        "typical_serving_g": 220.0,
        "serving_label": "1 bowl (220g)"
    },
    {
        "name": "Pancakes / Waffles",
        "aliases": ["pancakes", "pancake", "waffles", "waffle"],
        "clip_prompt": "a photo of stacked golden breakfast pancakes or waffles",
        "category": "Breakfast",
        "diet_type": "Vegetarian",
        "cooking_method": "Griddle-cooked",
        "inferred_ingredients": ["Wheat flour", "Milk", "Egg", "Butter", "Sugar/syrup"],
        "usda_queries": ["pancakes plain", "waffles plain"],
        "areal_density": (0.50, 0.68, 0.88),
        "typical_serving_g": 150.0,
        "serving_label": "2 pancakes (150g)"
    },

    # =========================================================================
    # FRUITS, SALADS & SIDES
    # =========================================================================
    {
        "name": "Apple",
        "aliases": ["apple", "apples", "sliced apple"],
        "clip_prompt": "a photo of fresh red or green apple fruit",
        "category": "Fruit",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Fresh whole apple"],
        "usda_queries": ["apple raw", "apples raw with skin"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 150.0,
        "serving_label": "1 medium apple (150g)"
    },
    {
        "name": "Banana",
        "aliases": ["banana", "bananas"],
        "clip_prompt": "a photo of ripe yellow banana fruit",
        "category": "Fruit",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Fresh ripe banana"],
        "usda_queries": ["bananas raw"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 118.0,
        "serving_label": "1 medium banana (118g)"
    },
    {
        "name": "Orange",
        "aliases": ["orange", "oranges", "mandarin"],
        "clip_prompt": "a photo of fresh orange citrus fruit",
        "category": "Fruit",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Fresh orange"],
        "usda_queries": ["oranges raw"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 130.0,
        "serving_label": "1 medium orange (130g)"
    },
    {
        "name": "Mango",
        "aliases": ["mango", "mangoes"],
        "clip_prompt": "a photo of fresh ripe yellow sliced mango fruit",
        "category": "Fruit",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Fresh ripe mango"],
        "usda_queries": ["mangos raw"],
        "areal_density": (0.65, 0.85, 1.05),
        "typical_serving_g": 165.0,
        "serving_label": "1 cup sliced (165g)"
    },
    {
        "name": "Greek Yogurt / Curd",
        "aliases": ["yogurt", "greek yogurt", "curd", "dahi", "raita"],
        "clip_prompt": "a photo of white plain yogurt curd or raita in a small bowl",
        "category": "Dairy & Sides",
        "diet_type": "Vegetarian",
        "cooking_method": "Fermented / Chilled",
        "inferred_ingredients": ["Cultured milk / yogurt", "Optional cucumber/cumin if raita"],
        "usda_queries": ["yogurt greek plain", "yogurt plain whole milk"],
        "areal_density": (0.80, 1.00, 1.15),
        "typical_serving_g": 150.0,
        "serving_label": "1 bowl (150g)"
    },
    {
        "name": "Cake / Pastry",
        "aliases": ["cake", "chocolate cake", "cheesecake", "pastry", "cupcake"],
        "clip_prompt": "a photo of a slice of frosted cake or dessert pastry",
        "category": "Dessert",
        "diet_type": "Vegetarian",
        "cooking_method": "Baked",
        "inferred_ingredients": ["Flour", "Sugar", "Butter/oil", "Eggs", "Cream/frosting"],
        "usda_queries": ["cake chocolate", "cheesecake"],
        "areal_density": (0.55, 0.75, 0.98),
        "typical_serving_g": 110.0,
        "serving_label": "1 slice (110g)"
    },
    {
        "name": "Gulab Jamun",
        "aliases": ["gulab jamun", "indian sweet"],
        "clip_prompt": "a photo of brown round indian gulab jamun sweet balls in syrup",
        "category": "Indian Dessert",
        "diet_type": "Vegetarian",
        "cooking_method": "Deep-fried & soaked in syrup",
        "inferred_ingredients": ["Milk solids (khoya)", "Flour", "Sugar syrup", "Cardamom", "Ghee/oil"],
        "usda_queries": ["gulab jamun", "milk sweet syrup"],
        "areal_density": (0.85, 1.05, 1.25),
        "typical_serving_g": 90.0,
        "serving_label": "2 pieces (90g)"
    },
    {
        "name": "Fruit Salad",
        "aliases": ["fruit salad", "fruit bowl", "mixed fruit"],
        "clip_prompt": "a photo of chopped colorful mixed fresh fruit salad in a bowl",
        "category": "Fruit / Healthy",
        "diet_type": "Vegan",
        "cooking_method": "Raw / Fresh",
        "inferred_ingredients": ["Assorted fresh seasonal fruits"],
        "usda_queries": ["fruit salad fresh"],
        "areal_density": (0.60, 0.78, 0.95),
        "typical_serving_g": 180.0,
        "serving_label": "1 bowl (180g)"
    },
    {
        "name": "Coffee / Masala Chai",
        "aliases": ["chai", "masala chai", "tea", "coffee", "latte", "cappuccino"],
        "clip_prompt": "a photo of a cup of hot milk tea masala chai or coffee latte",
        "category": "Beverage",
        "diet_type": "Vegetarian",
        "cooking_method": "Brewed / Simmered",
        "inferred_ingredients": ["Tea leaves or coffee", "Milk", "Water", "Optional sugar/spices"],
        "usda_queries": ["coffee latte", "tea brewed with milk"],
        "areal_density": (0.85, 1.00, 1.10),
        "typical_serving_g": 200.0,
        "serving_label": "1 cup (200ml)"
    },
]


# Build fast lookup maps
_NAME_INDEX: Dict[str, Dict] = {}
for _entry in CULINARY_CATALOG:
    _NAME_INDEX[_entry["name"].lower()] = _entry
    for _alias in _entry.get("aliases", []):
        _NAME_INDEX[_alias.lower()] = _entry


def format_food101_label(raw_label: str) -> str:
    """Converts Food-101 snake_case labels like 'chicken_curry' into 'Chicken Curry'."""
    return " ".join(w.capitalize() for w in raw_label.replace("_", " ").split())


def get_culinary_metadata(food_name: str) -> Dict:
    """
    Returns rich culinary metadata for any food name.
    If the food is not in CULINARY_CATALOG, dynamically infers safe defaults
    while clearly marking unknown properties instead of inventing false certainty.
    """
    clean = (food_name or "").strip()
    lower = clean.lower()

    # Exact alias match
    if lower in _NAME_INDEX:
        return dict(_NAME_INDEX[lower])

    # Partial substring match
    for alias, entry in _NAME_INDEX.items():
        if len(alias) >= 4 and (alias in lower or lower in alias):
            res = dict(entry)
            res["matched_alias"] = alias
            return res

    # Dynamic inference for ANY arbitrary dish (e.g., Takoyaki, Pesarattu, Pho, etc.)
    non_veg_keywords = ("chicken", "mutton", "lamb", "beef", "pork", "fish", "salmon", "tuna", "shrimp", "prawn", "crab", "meat", "bacon", "turkey", "duck", "keema", "pepperoni")
    egg_keywords = ("egg", "omelet", "omelette", "frittata", "anda")
    veg_keywords = ("paneer", "tofu", "dal", "lentil", "veg", "vegetable", "salad", "fruit", "apple", "banana", "dosa", "idli", "sambar", "roti", "chapati", "palak", "chole", "rajma", "poha", "upma", "rice", "cheese", "pasta", "margherita")

    if any(k in lower for k in non_veg_keywords):
        diet_type = "Non-Vegetarian"
    elif any(k in lower for k in egg_keywords):
        diet_type = "Eggetarian"
    elif any(k in lower for k in veg_keywords):
        diet_type = "Vegetarian"
    else:
        diet_type = "Unverified (depends on ingredients)"

    # Infer broad category
    if any(k in lower for k in ("dosa", "idli", "sambar", "vada", "uttapam", "pongal", "rasam", "appam")):
        category = "South Indian"
    elif any(k in lower for k in ("roti", "chapati", "naan", "paratha", "paneer", "dal", "biryani", "tikka", "chole", "rajma", "curry", "korma", "masala")):
        category = "Indian"
    elif any(k in lower for k in ("ramen", "sushi", "pho", "pad thai", "dim sum", "dumpling", "gyoza", "takoyaki", "bibimbap", "noodle", "fried rice", "stir fry", "tofu")):
        category = "Asian"
    elif any(k in lower for k in ("pizza", "burger", "pasta", "spaghetti", "lasagna", "steak", "sandwich", "waffle", "pancake", "taco", "burrito", "salad")):
        category = "Western"
    elif any(k in lower for k in ("cake", "pie", "cookie", "ice cream", "brownie", "donut", "pudding", "jamun", "halwa")):
        category = "Dessert"
    else:
        category = "General / Mixed Dish"

    # Infer cooking method
    if any(k in lower for k in ("fried", "fry", "pakora", "samosa", "tempura", "fries", "crispy")):
        cooking = "Fried (likely pan-fried or deep-fried)"
        density = (0.45, 0.65, 0.85)
    elif any(k in lower for k in ("grilled", "tandoori", "tikka", "roasted", "bbq", "steak")):
        cooking = "Grilled / Roasted"
        density = (0.75, 0.95, 1.15)
    elif any(k in lower for k in ("steamed", "idli", "dhokla", "momo", "dumpling")):
        cooking = "Steamed"
        density = (0.55, 0.72, 0.92)
    elif any(k in lower for k in ("baked", "pizza", "cake", "bread", "naan")):
        cooking = "Baked"
        density = (0.38, 0.55, 0.75)
    elif any(k in lower for k in ("curry", "soup", "stew", "dal", "sambar", "masala", "gravy")):
        cooking = "Simmered / Curry"
        density = (0.75, 0.95, 1.15)
    elif any(k in lower for k in ("salad", "raw", "fresh", "fruit", "apple", "banana")):
        cooking = "Raw / Fresh"
        density = (0.35, 0.55, 0.78)
    else:
        cooking = "Not clearly identifiable from name alone"
        density = (0.55, 0.78, 1.05)

    return {
        "name": clean.title() if clean else "Unknown Food",
        "aliases": [lower],
        "category": category,
        "diet_type": diet_type,
        "cooking_method": cooking,
        "inferred_ingredients": [
            f"Primary ingredient: {clean.title() if clean else 'Unknown'} (inferred)",
            "Cooking oil, salt, and seasonings (inferred — exact recipe unverified from image)"
        ],
        "usda_queries": [clean] if clean else [],
        "areal_density": density,
        "typical_serving_g": 180.0,
        "serving_label": "1 standard serving (~180g)"
    }


def get_clip_food_prompts() -> Tuple[List[str], List[str]]:
    """
    Returns (display_names, clip_text_prompts) for open-vocabulary multicultural
    food classification using CLIP.
    """
    names: List[str] = []
    prompts: List[str] = []
    for entry in CULINARY_CATALOG:
        names.append(entry["name"])
        prompts.append(entry["clip_prompt"])

    # Additional popular global/Indian dishes not yet in primary catalog
    extra_dishes = [
        ("Aloo Tikki", "a photo of golden pan-fried indian aloo tikki potato patties"),
        ("Chole Bhature", "a photo of fluffy fried indian bhature bread with spicy chickpea chole curry"),
        ("Vada Pav", "a photo of mumbai vada pav potato fritter burger bun"),
        ("Bhel Puri", "a photo of indian bhel puri puffed rice chaat snack"),
        ("Raita", "a photo of white indian yogurt raita with cucumber and spices in a bowl"),
        ("Jeera Rice", "a photo of white basmati jeera rice with cumin seeds"),
        ("Kadhi Pakora", "a photo of yellow indian kadhi yogurt curry with pakora fritters"),
        ("Korma", "a photo of creamy indian korma curry"),
        ("Rasam", "a photo of thin tamarind tomato south indian rasam soup in a bowl"),
        ("Appam", "a photo of lacy white bowl-shaped south indian appam rice pancake"),
        ("Bisi Bele Bath", "a photo of spicy south indian rice lentil vegetable bisi bele bath"),
        ("Pesarattu", "a photo of green moong dal dosa pesarattu crepe"),
        ("Butter Roti / Phulka", "a photo of puffed soft indian phulka roti flatbread"),
        ("Puri Bhaji", "a photo of puffed golden fried indian poori bread with potato curry"),
        ("Mutton Curry", "a photo of rich brown indian lamb or mutton curry"),
        ("Prawn Curry", "a photo of spiced shrimp or prawn curry"),
        ("Chicken 65", "a photo of crispy red spiced fried chicken 65 bites"),
        ("Manchurian", "a photo of indo-chinese veg or chicken manchurian balls in dark gravy"),
        ("Chilli Paneer", "a photo of indo-chinese chilli paneer with bell peppers and soy glaze"),
        ("Tacos", "a photo of mexican tacos with tortilla meat salsa and toppings"),
        ("Burrito / Wrap", "a photo of a wrapped tortilla burrito or kathi roll cut in half"),
        ("Steak", "a photo of seared grilled beef steak on a plate"),
        ("Soup", "a photo of a warm bowl of vegetable or tomato soup"),
        ("Donut", "a photo of a glazed or frosted round doughnut"),
        ("Ice Cream", "a photo of scoops of ice cream in a bowl or cone"),
        ("Croissant", "a photo of a flaky golden baked croissant pastry"),
        ("Avocado Toast", "a photo of toasted bread topped with mashed green avocado"),
        ("Watermelon", "a photo of sliced red watermelon fruit"),
        ("Grapes", "a photo of fresh green or purple grapes"),
        ("Papaya", "a photo of sliced orange ripe papaya fruit"),
        ("Almonds / Mixed Nuts", "a photo of roasted almonds or mixed nuts"),
    ]
    for name, prompt in extra_dishes:
        names.append(name)
        prompts.append(prompt)

    return names, prompts
