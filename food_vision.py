"""
NutriTrack Computer Vision & Food Segmentation Module (Module 1 & 3 Support)
Combines:
1. Strict Image Validation (JPG, JPEG, PNG, WEBP; magic bytes; size & resolution checks)
2. Food vs Non-Food Gate using OpenAI CLIP (prevents non-food images from fake recognition)
3. Food-101 ViT Classifier (`nateraw/food`, Apache-2.0) for baseline food classification
4. Multicultural Zero-Shot Classifier (`openai/clip-vit-base-patch32`, MIT) supporting
   Indian (South & North), Asian, Western, Homemade, Restaurant, Veg & Non-Veg foods
5. Object & Container Detection (`facebook/detr-resnet-50`, Apache-2.0) + OpenCV Plate
   & Multi-Region Lab Color/Contour Segmentation
6. Text-Prompted Pixel Segmentation (`CIDAS/clipseg-rd64-refined`, MIT) for accurate
   visible food pixel masks & annotated visual overlay output
"""

# Defer annotation evaluation so hints like `np.ndarray` don't crash when numpy/cv2 are absent (e.g. Vercel).
from __future__ import annotations

import importlib.util
import logging
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import numpy as np
except ImportError:
    np = None

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

import food_knowledge

logger = logging.getLogger(__name__)

ML_STACK_AVAILABLE = (
    cv2 is not None
    and np is not None
    and all(importlib.util.find_spec(mod) is not None for mod in ("torch", "transformers"))
)

# Allowed image formats (supports desktop/mobile/web saves including AVIF & JFIF; keeps GIF rejected)
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "avif", "jfif", "bmp"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP", "AVIF", "BMP"}
MAX_IMAGE_BYTES = 16 * 1024 * 1024  # 16 MB
MIN_IMAGE_DIM = 48

FOOD101_MODEL_ID = os.environ.get("NUTRITRACK_FOOD101_MODEL", "nateraw/food")
CLIP_MODEL_ID = os.environ.get("NUTRITRACK_CLIP_MODEL", "openai/clip-vit-base-patch32")
DETR_MODEL_ID = os.environ.get("NUTRITRACK_DETR_MODEL", "facebook/detr-resnet-50")
CLIPSEG_MODEL_ID = os.environ.get("NUTRITRACK_CLIPSEG_MODEL", "CIDAS/clipseg-rd64-refined")

# COCO labels relevant to food & dining reference objects
COCO_FOOD_LABELS = {
    "banana", "apple", "sandwich", "orange", "broccoli", "carrot",
    "hot dog", "pizza", "donut", "cake",
}
COCO_CONTAINER_LABELS = {"bowl", "cup", "wine glass", "fork", "knife", "spoon", "dining table"}

# Distinct overlay palette (BGR for OpenCV) matching NutriTrack green-first UI
REGION_COLORS_BGR = [
    (69, 122, 40),    # NutriTrack Forest Green
    (22, 115, 249),   # Warm Amber-Orange
    (235, 99, 37),    # Crisp Blue
    (168, 85, 247),   # Soft Violet
    (181, 130, 14),   # Teal
    (72, 72, 225),    # Coral Red
]


class _ModelRegistry:
    """Thread-safe lazy loader for local Hugging Face CV models."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.food101_processor = None
        self.food101_model = None
        self.clip_processor = None
        self.clip_model = None
        self.clip_food_names: List[str] = []
        self.clip_food_prompts: List[str] = []
        self.clip_text_embeds = None
        self.detr_processor = None
        self.detr_model = None
        self.clipseg_processor = None
        self.clipseg_model = None
        self.errors: Dict[str, str] = {}

    def get_food101(self) -> Tuple[Any, Any]:
        if self.food101_model is not None:
            return self.food101_processor, self.food101_model
        with self._lock:
            if self.food101_model is None and "food101" not in self.errors:
                try:
                    from transformers import AutoImageProcessor, AutoModelForImageClassification
                    self.food101_processor = AutoImageProcessor.from_pretrained(FOOD101_MODEL_ID)
                    self.food101_model = AutoModelForImageClassification.from_pretrained(FOOD101_MODEL_ID)
                    self.food101_model.eval()
                except Exception as exc:
                    self.errors["food101"] = str(exc)
                    logger.warning("Food-101 model load failed: %s", exc)
        return self.food101_processor, self.food101_model

    def get_clip(self) -> Tuple[Any, Any]:
        if self.clip_model is not None:
            return self.clip_processor, self.clip_model
        with self._lock:
            if self.clip_model is None and "clip" not in self.errors:
                try:
                    import torch
                    from transformers import CLIPModel, CLIPProcessor
                    self.clip_processor = CLIPProcessor.from_pretrained(CLIP_MODEL_ID)
                    self.clip_model = CLIPModel.from_pretrained(CLIP_MODEL_ID)
                    self.clip_model.eval()

                    names, prompts = food_knowledge.get_clip_food_prompts()
                    self.clip_food_names = names
                    self.clip_food_prompts = prompts

                    # Precompute normalized text embeddings for fast region scoring
                    text_inputs = self.clip_processor(text=prompts, return_tensors="pt", padding=True, truncation=True)
                    with torch.no_grad():
                        feats = self.clip_model.get_text_features(**text_inputs)
                        if not isinstance(feats, torch.Tensor):
                            feats = feats.pooler_output if hasattr(feats, "pooler_output") else feats[0]
                        self.clip_text_embeds = feats / feats.norm(p=2, dim=-1, keepdim=True)
                except Exception as exc:
                    self.errors["clip"] = str(exc)
                    logger.warning("CLIP model load failed: %s", exc)
        return self.clip_processor, self.clip_model

    def get_detr(self) -> Tuple[Any, Any]:
        if self.detr_model is not None:
            return self.detr_processor, self.detr_model
        with self._lock:
            if self.detr_model is None and "detr" not in self.errors:
                try:
                    from transformers import DetrForObjectDetection, DetrImageProcessor
                    self.detr_processor = DetrImageProcessor.from_pretrained(DETR_MODEL_ID)
                    self.detr_model = DetrForObjectDetection.from_pretrained(DETR_MODEL_ID)
                    self.detr_model.eval()
                except Exception as exc:
                    self.errors["detr"] = str(exc)
                    logger.warning("DETR model load failed: %s", exc)
        return self.detr_processor, self.detr_model

    def get_clipseg(self) -> Tuple[Any, Any]:
        if self.clipseg_model is not None:
            return self.clipseg_processor, self.clipseg_model
        with self._lock:
            if self.clipseg_model is None and "clipseg" not in self.errors:
                try:
                    from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor
                    self.clipseg_processor = CLIPSegProcessor.from_pretrained(CLIPSEG_MODEL_ID)
                    self.clipseg_model = CLIPSegForImageSegmentation.from_pretrained(CLIPSEG_MODEL_ID)
                    self.clipseg_model.eval()
                except Exception as exc:
                    self.errors["clipseg"] = str(exc)
                    logger.warning("CLIPSeg model load failed: %s", exc)
        return self.clipseg_processor, self.clipseg_model

    def status_summary(self) -> Dict[str, Any]:
        return {
            "food101_loaded": self.food101_model is not None,
            "clip_loaded": self.clip_model is not None,
            "detr_loaded": self.detr_model is not None,
            "clipseg_loaded": self.clipseg_model is not None,
            "errors": dict(self.errors),
        }


REGISTRY = _ModelRegistry()


def preload_all_models() -> Dict[str, Any]:
    """Preloads all CV models into memory/cache and returns load status."""
    REGISTRY.get_food101()
    REGISTRY.get_clip()
    REGISTRY.get_detr()
    REGISTRY.get_clipseg()
    return REGISTRY.status_summary()


def validate_and_load_image(filepath: str, original_filename: str = "") -> Tuple[Optional[Image.Image], Dict, Optional[Dict]]:
    """
    Validates uploaded image format, byte size, integrity, resolution, and pixel variance.
    Returns (rgb_pil_image, metadata_dict, error_dict_or_none).
    """
    fname = original_filename or os.path.basename(filepath)
    ext = fname.rsplit(".", 1)[1].lower() if "." in fname else ""

    if ext not in ALLOWED_EXTENSIONS:
        return None, {}, {
            "code": "INVALID_FORMAT",
            "message": f"Unsupported file format '.{ext or 'unknown'}'. Please upload a JPG, JPEG, PNG, WEBP, AVIF, JFIF, or BMP food image.",
        }

    if not os.path.exists(filepath):
        return None, {}, {
            "code": "FILE_MISSING",
            "message": "Uploaded image could not be located on disk. Please upload again.",
        }

    file_size = os.path.getsize(filepath)
    if file_size == 0:
        return None, {}, {
            "code": "EMPTY_FILE",
            "message": "The uploaded image file is empty (0 bytes). Please upload a valid food photograph.",
        }
    if file_size > MAX_IMAGE_BYTES:
        mb = round(file_size / (1024 * 1024), 2)
        return None, {}, {
            "code": "IMAGE_TOO_LARGE",
            "message": f"Image size ({mb} MB) exceeds the 16 MB limit. Please upload a smaller or compressed photo.",
        }

    try:
        with Image.open(filepath) as verify_img:
            actual_format = (verify_img.format or "").upper()
            verify_img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        return None, {}, {
            "code": "CORRUPT_IMAGE",
            "message": f"Invalid or corrupted image file ({exc}). Please try another JPG, PNG, or WEBP photo.",
        }

    if actual_format not in ALLOWED_PIL_FORMATS:
        return None, {}, {
            "code": "INVALID_IMAGE_CONTENT",
            "message": f"File content is '{actual_format or 'unknown'}', not a supported food image (JPG, PNG, WEBP, AVIF, BMP).",
        }

    try:
        with Image.open(filepath) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            w, h = img.size
            if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
                return None, {}, {
                    "code": "IMAGE_TOO_SMALL",
                    "message": f"Image resolution ({w}x{h}) is too small for reliable food recognition (minimum {MIN_IMAGE_DIM}x{MIN_IMAGE_DIM}).",
                }
            channel_stddev = ImageStat.Stat(img).stddev
            if max(channel_stddev) < 2.0:
                return None, {}, {
                    "code": "BLANK_IMAGE",
                    "message": "The uploaded image appears blank or solid-colored with no visible food.",
                }
            meta = {
                "width": w,
                "height": h,
                "format": actual_format,
                "size_bytes": file_size,
                "size_mb": round(file_size / (1024 * 1024), 2),
            }
            return img, meta, None
    except Exception as exc:
        return None, {}, {
            "code": "IMAGE_DECODE_ERROR",
            "message": f"Could not decode uploaded image: {exc}",
        }


def _clip_image_embed(pil_img: Image.Image):
    """Computes normalized CLIP image embedding tensor."""
    import torch
    proc, model = REGISTRY.get_clip()
    if model is None:
        return None
    inputs = proc(images=pil_img, return_tensors="pt")
    with torch.no_grad():
        feats = model.get_image_features(**inputs)
        if not isinstance(feats, torch.Tensor):
            feats = feats.pooler_output if hasattr(feats, "pooler_output") else feats[0]
        feats = feats / feats.norm(p=2, dim=-1, keepdim=True)
    return feats


def check_is_food_image(pil_img: Image.Image, food101_top_prob: float = 0.0, has_detr_food: bool = False) -> Dict:
    """
    Uses CLIP zero-shot classification to verify the image actually depicts food.
    Prevents claiming non-food images (documents, screenshots, cars, faces, landscapes)
    were recognized as food.
    """
    import torch
    proc, model = REGISTRY.get_clip()
    if model is None:
        return {"is_food": True, "food_score": None, "reason": "Food gate skipped (CLIP unavailable)."}

    gate_prompts = [
        "a photograph of prepared food, a meal, dish, or snack on a plate or bowl",
        "a photograph of fresh fruit, vegetables, bread, rice, curry, or dessert",
        "a photograph of a drink, coffee, tea, or smoothie in a cup",
        "a screenshot of text, software interface, code, or a document",
        "a photograph of a car, building, street, landscape, or electronics",
        "a portrait selfie of a person, pet, or animal without food",
    ]
    inputs = proc(text=gate_prompts, images=pil_img, return_tensors="pt", padding=True)
    with torch.no_grad():
        outputs = model(**inputs)
        probs = outputs.logits_per_image.softmax(dim=-1)[0].tolist()

    food_prob = sum(probs[:3])
    non_food_prob = sum(probs[3:])
    top_non_food_idx = int(np.argmax(probs[3:])) + 3
    non_food_labels = {
        3: "a screenshot or document",
        4: "an object, vehicle, or landscape",
        5: "a person or animal without a meal",
    }

    # Only reject when CLIP strongly says non-food AND Food-101/DETR don't override
    is_food = True
    reason = "Image depicts food or dining items."
    if food_prob < 0.34 and not has_detr_food and food101_top_prob < 0.30:
        is_food = False
        reason = (
            f"The uploaded image appears to be {non_food_labels.get(top_non_food_idx, 'non-food content')} "
            f"(estimated food likelihood: {round(food_prob * 100, 1)}%). "
            "Please upload a clear food photograph or use manual entry."
        )

    return {
        "is_food": is_food,
        "food_score": round(food_prob * 100, 1),
        "non_food_score": round(non_food_prob * 100, 1),
        "reason": reason,
    }


def _classify_food101(pil_img: Image.Image, top_k: int = 5) -> List[Dict]:
    """Runs Food-101 ViT classifier and returns top-k predictions."""
    import torch
    proc, model = REGISTRY.get_food101()
    if model is None:
        return []
    inputs = proc(images=pil_img, return_tensors="pt")
    with torch.no_grad():
        probs = model(**inputs).logits.softmax(dim=-1)[0]
    top = torch.topk(probs, min(top_k, probs.shape[0]))
    results = []
    for score, idx in zip(top.values.tolist(), top.indices.tolist()):
        raw_label = model.config.id2label.get(int(idx), str(idx))
        results.append({
            "name": food_knowledge.format_food101_label(raw_label),
            "raw_label": raw_label,
            "confidence": round(float(score), 4),
            "confidence_pct": round(float(score) * 100, 1),
            "model": "Food-101 ViT (nateraw/food)",
        })
    return results


def _classify_clip_multicultural(pil_img: Image.Image, top_k: int = 8) -> List[Dict]:
    """Scores image against multicultural culinary prompts using CLIP."""
    import torch
    proc, model = REGISTRY.get_clip()
    if model is None or REGISTRY.clip_text_embeds is None:
        return []

    img_embed = _clip_image_embed(pil_img)
    if img_embed is None:
        return []

    logit_scale = model.logit_scale.exp()
    with torch.no_grad():
        logits = (img_embed @ REGISTRY.clip_text_embeds.T) * logit_scale
        probs = logits.softmax(dim=-1)[0]

    top = torch.topk(probs, min(top_k, probs.shape[0]))
    results = []
    for score, idx in zip(top.values.tolist(), top.indices.tolist()):
        name = REGISTRY.clip_food_names[int(idx)]
        results.append({
            "name": name,
            "confidence": round(float(score), 4),
            "confidence_pct": round(float(score) * 100, 1),
            "model": "OpenAI CLIP ViT-B/32",
        })
    return results


def _fuse_predictions(f101_preds: List[Dict], clip_preds: List[Dict], top_k: int = 5) -> List[Dict]:
    """
    Combines Food-101 and CLIP predictions into a unified ranked Top-5 list.
    - When Food-101 is confident (>= 45%), its Food-101 classes receive high weight.
    - When Food-101 is uncertain (common for Indian/regional dishes absent from Food-101),
      CLIP multicultural predictions naturally lead without artificial inflation.
    """
    f101_top = f101_preds[0]["confidence"] if f101_preds else 0.0
    clip_top = clip_preds[0]["confidence"] if clip_preds else 0.0
    # Respect strong multicultural CLIP scores over Food-101's closed 101-class bias
    if clip_top >= 0.45 and clip_top >= f101_top * 0.85:
        clip_weight = 0.68
        f101_weight = 0.32
    elif f101_top >= 0.55 and clip_top < 0.35:
        f101_weight = 0.62
        clip_weight = 0.38
    else:
        clip_weight = 0.60
        f101_weight = 0.40

    merged: Dict[str, Dict] = {}

    def _add(pred: Dict, weight: float) -> None:
        meta = food_knowledge.get_culinary_metadata(pred["name"])
        canonical = meta.get("name", pred["name"])
        key = canonical.lower()
        contrib = pred["confidence"] * weight
        if key not in merged:
            merged[key] = {
                "name": canonical,
                "score": contrib,
                "raw_f101": 0.0,
                "raw_clip": 0.0,
                "models": [],
            }
        else:
            merged[key]["score"] += contrib

        if "Food-101" in pred["model"]:
            merged[key]["raw_f101"] = max(merged[key]["raw_f101"], pred["confidence"])
        else:
            merged[key]["raw_clip"] = max(merged[key]["raw_clip"], pred["confidence"])
        if pred["model"] not in merged[key]["models"]:
            merged[key]["models"].append(pred["model"])

    for p in f101_preds:
        _add(p, f101_weight)
    for p in clip_preds:
        _add(p, clip_weight)

    ranked = sorted(merged.values(), key=lambda x: x["score"], reverse=True)[:top_k]
    # Report honest confidence bounded by max supporting model evidence
    out = []
    for item in ranked:
        f101_evidence = item["raw_f101"]
        clip_evidence = item["raw_clip"]
        if clip_evidence >= 0.08 or f101_evidence >= 0.72:
            honest_conf = max(item["score"], 0.85 * max(f101_evidence, clip_evidence))
        else:
            honest_conf = max(item["score"], 0.72 * clip_evidence)
        honest_conf = min(0.99, round(honest_conf, 4))
        out.append({
            "name": item["name"],
            "confidence": honest_conf,
            "confidence_pct": round(honest_conf * 100, 1),
            "source_models": " + ".join(item["models"]),
        })
    return out


def _detect_objects_detr(pil_img: Image.Image) -> Dict:
    """Runs DETR object detection to locate bowls, utensils, cups, and COCO foods."""
    import torch
    proc, model = REGISTRY.get_detr()
    if model is None:
        return {"food_boxes": [], "container_boxes": [], "all_objects": []}

    w, h = pil_img.size
    inputs = proc(images=pil_img, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)

    target_sizes = torch.tensor([[h, w]])
    results = proc.post_process_object_detection(outputs, target_sizes=target_sizes, threshold=0.45)[0]

    food_boxes = []
    container_boxes = []
    all_objects = []

    for score, label_id, box in zip(results["scores"], results["labels"], results["boxes"]):
        label = model.config.id2label[int(label_id)]
        x1, y1, x2, y2 = [max(0, int(round(v))) for v in box.tolist()]
        x2, y2 = min(w, x2), min(h, y2)
        if (x2 - x1) < 20 or (y2 - y1) < 20:
            continue
        item = {
            "label": label,
            "score": round(float(score), 3),
            "bbox": [x1, y1, x2, y2],
        }
        all_objects.append(item)
        if label in COCO_FOOD_LABELS:
            food_boxes.append(item)
        elif label in COCO_CONTAINER_LABELS:
            container_boxes.append(item)

    return {
        "food_boxes": food_boxes,
        "container_boxes": container_boxes,
        "all_objects": all_objects,
    }


def _detect_plate_circle(bgr_img: np.ndarray) -> Optional[Dict]:
    """
    Uses OpenCV HoughCircles + bright/neutral contour fit to locate a plate/thali
    for portion scale calibration.
    """
    h, w = bgr_img.shape[:2]
    scale = 480.0 / max(h, w)
    small = cv2.resize(bgr_img, (max(1, int(w * scale)), max(1, int(h * scale))))
    sh, sw = small.shape[:2]
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (9, 9), 2)

    min_r = int(min(sh, sw) * 0.22)
    max_r = int(min(sh, sw) * 0.56)
    circles = cv2.HoughCircles(
        blurred,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=int(min(sh, sw) * 0.4),
        param1=90,
        param2=38,
        minRadius=min_r,
        maxRadius=max_r,
    )

    if circles is not None and len(circles[0]) > 0:
        cx, cy, r = circles[0][0]
        # Map back to original image pixels
        orig_cx = int(cx / scale)
        orig_cy = int(cy / scale)
        orig_r = int(r / scale)
        plate_pixels = int(np.pi * (orig_r ** 2))
        img_pixels = w * h
        if 0.12 * img_pixels <= plate_pixels <= 0.95 * img_pixels:
            return {
                "center": [orig_cx, orig_cy],
                "radius_px": orig_r,
                "bbox": [
                    max(0, orig_cx - orig_r),
                    max(0, orig_cy - orig_r),
                    min(w, orig_cx + orig_r),
                    min(h, orig_cy + orig_r),
                ],
                "plate_pixels": plate_pixels,
                "plate_area_ratio": round(plate_pixels / float(img_pixels), 4),
            }
    return None


def _box_iou(b1: List[int], b2: List[int]) -> float:
    x1 = max(b1[0], b2[0])
    y1 = max(b1[1], b2[1])
    x2 = min(b1[2], b2[2])
    y2 = min(b1[3], b2[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter == 0:
        return 0.0
    a1 = max(1, (b1[2] - b1[0]) * (b1[3] - b1[1]))
    a2 = max(1, (b2[2] - b2[0]) * (b2[3] - b2[1]))
    return inter / float(a1 + a2 - inter)


def _propose_visual_food_regions(
    bgr_img: np.ndarray,
    detr_info: Dict,
    plate_info: Optional[Dict],
) -> List[Dict]:
    """
    Proposes distinct food regions using:
    1. DETR food & bowl detections (great for bowls/thalis/multiple plates)
    2. OpenCV Lab-color K-means + morphological region clustering inside the plate/foreground
       (separates distinct items such as dosa vs sambar vs chutney, or rice vs dal vs sabzi).
    """
    h, w = bgr_img.shape[:2]
    img_area = w * h
    proposals: List[Dict] = []

    # 1. Add DETR bowl / food boxes (excluding giant dining_table)
    for obj in detr_info.get("food_boxes", []) + detr_info.get("container_boxes", []):
        if obj["label"] in {"dining table", "fork", "knife", "spoon"}:
            continue
        bx = obj["bbox"]
        box_area = (bx[2] - bx[0]) * (bx[3] - bx[1])
        if 0.015 * img_area <= box_area <= 0.85 * img_area:
            proposals.append({
                "bbox": bx,
                "source": f"DETR ({obj['label']})",
                "mask": None,
            })

    # 1b. Secondary OpenCV HoughCircles for small side bowls / katoris outside main plate
    scale_b = 480.0 / max(h, w)
    small_b = cv2.resize(bgr_img, (max(1, int(w * scale_b)), max(1, int(h * scale_b))))
    sh_b, sw_b = small_b.shape[:2]
    gray_b = cv2.GaussianBlur(cv2.cvtColor(small_b, cv2.COLOR_BGR2GRAY), (7, 7), 1.5)
    bowl_circles = cv2.HoughCircles(
        gray_b,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=int(min(sh_b, sw_b) * 0.14),
        param1=85,
        param2=32,
        minRadius=max(12, int(min(sh_b, sw_b) * 0.065)),
        maxRadius=max(20, int(min(sh_b, sw_b) * 0.20)),
    )
    if bowl_circles is not None:
        for cx, cy, r in bowl_circles[0][:4]:
            ocx, ocy, orad = int(cx / scale_b), int(cy / scale_b), int(r / scale_b)
            bx = [max(0, ocx - orad), max(0, ocy - orad), min(w, ocx + orad), min(h, ocy + orad)]
            # Skip if mostly inside main plate center (plate garnish) or overlapping existing proposal
            if plate_info is not None:
                dist = np.hypot(ocx - plate_info["center"][0], ocy - plate_info["center"][1])
                if dist < plate_info["radius_px"] * 0.78:
                    continue
            if not any(_box_iou(bx, p["bbox"]) > 0.35 for p in proposals):
                b_mask = np.zeros((h, w), dtype=np.uint8)
                cv2.circle(b_mask, (ocx, ocy), orad, 255, -1)
                proposals.append({
                    "bbox": bx,
                    "source": "Bowl Circle Detection",
                    "mask": b_mask,
                })

    # 2. OpenCV Lab color-spatial clustering to find distinct food regions
    work_w = 240
    scale = work_w / float(w)
    work_h = max(32, int(h * scale))
    small = cv2.resize(bgr_img, (work_w, work_h))
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2Lab)

    # Mask out outer margin; if plate covers >60% focus on plate, else allow side bowls too
    roi_mask = np.zeros((work_h, work_w), dtype=np.uint8)
    if plate_info is not None and plate_info.get("plate_area_ratio", 0) > 0.58:
        pcx = int(plate_info["center"][0] * scale)
        pcy = int(plate_info["center"][1] * scale)
        pr = max(10, int(plate_info["radius_px"] * scale * 0.94))
        cv2.circle(roi_mask, (pcx, pcy), pr, 255, -1)
    else:
        mx, my = int(work_w * 0.04), int(work_h * 0.04)
        roi_mask[my:work_h - my, mx:work_w - mx] = 255

    # Build feature vectors [L, a, b, x_norm, y_norm] for K-means clustering
    ys, xs = np.mgrid[0:work_h, 0:work_w]
    valid_idx = roi_mask > 0
    if int(np.sum(valid_idx)) > 200:
        feats = np.stack([
            lab[:, :, 0].astype(np.float32) * 0.7,
            lab[:, :, 1].astype(np.float32) * 1.4,
            lab[:, :, 2].astype(np.float32) * 1.4,
            (xs / float(work_w)) * 60.0,
            (ys / float(work_h)) * 60.0,
        ], axis=-1)

        samples = np.ascontiguousarray(feats[valid_idx], dtype=np.float32)
        k = min(4, len(samples))
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
        _, labels, centers = cv2.kmeans(samples, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)

        label_map = np.full((work_h, work_w), -1, dtype=np.int32)
        label_map[valid_idx] = labels.flatten()

        # Estimate plate surface background color (high L, low chroma a/b near 128)
        for cid in range(k):
            c_mask = (label_map == cid).astype(np.uint8) * 255
            # Clean noise
            kernel = np.ones((5, 5), np.uint8)
            c_mask = cv2.morphologyEx(c_mask, cv2.MORPH_OPEN, kernel)
            c_mask = cv2.morphologyEx(c_mask, cv2.MORPH_CLOSE, kernel)

            num_cc, cc_labels, stats, _ = cv2.connectedComponentsWithStats(c_mask)
            for cc_id in range(1, num_cc):
                area = stats[cc_id, cv2.CC_STAT_AREA]
                if area < 0.025 * (work_w * work_h):
                    continue
                # Skip bright white/gray neutral plate rim clusters with very low chroma
                comp_pixels = lab[cc_labels == cc_id]
                mean_l = float(np.mean(comp_pixels[:, 0]))
                chroma = float(np.mean(np.hypot(comp_pixels[:, 1] - 128.0, comp_pixels[:, 2] - 128.0)))
                if mean_l > 215 and chroma < 7.0 and (area > 0.35 * work_w * work_h):
                    continue

                x = int(stats[cc_id, cv2.CC_STAT_LEFT] / scale)
                y = int(stats[cc_id, cv2.CC_STAT_TOP] / scale)
                bw = int(stats[cc_id, cv2.CC_STAT_WIDTH] / scale)
                bh = int(stats[cc_id, cv2.CC_STAT_HEIGHT] / scale)
                bx = [max(0, x), max(0, y), min(w, x + bw), min(h, y + bh)]

                if any(_box_iou(bx, p["bbox"]) > 0.48 for p in proposals):
                    continue

                full_mask = cv2.resize(
                    (cc_labels == cc_id).astype(np.uint8) * 255,
                    (w, h),
                    interpolation=cv2.INTER_NEAREST,
                )
                proposals.append({
                    "bbox": bx,
                    "source": "Color-Spatial Segmentation",
                    "mask": full_mask,
                })

    # Ensure at least the whole foreground food box exists if clustering produced nothing
    if not proposals:
        pad_x, pad_y = int(w * 0.05), int(h * 0.05)
        proposals.append({
            "bbox": [pad_x, pad_y, w - pad_x, h - pad_y],
            "source": "Full Frame Foreground",
            "mask": None,
        })

    # Keep top 5 largest non-redundant proposals
    proposals.sort(key=lambda p: (p["bbox"][2] - p["bbox"][0]) * (p["bbox"][3] - p["bbox"][1]), reverse=True)
    return proposals[:5]


def _refine_masks_clipseg(pil_img: Image.Image, labels: List[str]) -> Dict[str, np.ndarray]:
    """
    Uses CLIPSeg (`CIDAS/clipseg-rd64-refined`) to generate pixel-level masks
    for each recognized food item. Returns dict mapping label -> binary uint8 mask (H, W).
    """
    import torch
    proc, model = REGISTRY.get_clipseg()
    if model is None or not labels:
        return {}

    w, h = pil_img.size
    unique_labels = list(dict.fromkeys(labels))[:5]
    prompts = [f"{lbl} food" for lbl in unique_labels]

    try:
        inputs = proc(text=prompts, images=[pil_img] * len(prompts), padding=True, return_tensors="pt")
        with torch.no_grad():
            outputs = model(**inputs)
            logits = outputs.logits
            if logits.ndim == 2:
                logits = logits.unsqueeze(0)
            probs = torch.sigmoid(logits).cpu().numpy()

        masks: Dict[str, np.ndarray] = {}
        for idx, lbl in enumerate(unique_labels):
            prob_map = cv2.resize(probs[idx], (w, h), interpolation=cv2.INTER_LINEAR)
            # Adaptive threshold: keep confident foreground pixels
            thresh = max(0.32, float(np.percentile(prob_map, 78)) * 0.85)
            bin_mask = (prob_map >= thresh).astype(np.uint8) * 255
            if int(np.sum(bin_mask > 0)) >= 0.008 * w * h:
                masks[lbl] = bin_mask
        return masks
    except Exception as exc:
        logger.warning("CLIPSeg segmentation fallback: %s", exc)
        return {}


def _render_segmentation_overlay(
    bgr_img: np.ndarray,
    regions: List[Dict],
    plate_info: Optional[Dict],
    output_path: str,
) -> Optional[str]:
    """
    Draws translucent pixel segmentation masks, bounding boxes, plate circle,
    and numbered food labels onto a copy of the uploaded image.
    """
    try:
        canvas = bgr_img.copy()
        overlay = bgr_img.copy()

        # Draw detected plate reference circle in subtle dashed-like green
        if plate_info is not None:
            cx, cy = plate_info["center"]
            r = plate_info["radius_px"]
            cv2.circle(canvas, (cx, cy), r, (69, 122, 40), 2, lineType=cv2.LINE_AA)
            cv2.putText(
                canvas,
                "Detected Plate Reference",
                (max(10, cx - r), max(24, cy - r - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (69, 122, 40),
                2,
                cv2.LINE_AA,
            )

        for idx, reg in enumerate(regions):
            color = REGION_COLORS_BGR[idx % len(REGION_COLORS_BGR)]
            mask = reg.get("mask")
            if mask is not None and mask.shape[:2] == canvas.shape[:2]:
                overlay[mask > 0] = color

        # Blend translucent masks
        cv2.addWeighted(overlay, 0.34, canvas, 0.66, 0, canvas)

        # Draw crisp boxes & labels
        for idx, reg in enumerate(regions):
            color = REGION_COLORS_BGR[idx % len(REGION_COLORS_BGR)]
            x1, y1, x2, y2 = reg["bbox"]
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2, lineType=cv2.LINE_AA)
            tag = f"#{idx + 1} {reg['name']} ({reg['confidence_pct']}%)"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            ty = max(th + 10, y1)
            cv2.rectangle(canvas, (x1, ty - th - 10), (min(canvas.shape[1], x1 + tw + 12), ty), color, -1)
            cv2.putText(
                canvas,
                tag,
                (x1 + 6, ty - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        ch, cw = canvas.shape[:2]
        max_dim = max(ch, cw)
        if max_dim > 1280:
            scale = 1280.0 / float(max_dim)
            canvas = cv2.resize(
                canvas,
                (max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))),
                interpolation=cv2.INTER_AREA,
            )

        cv2.imwrite(output_path, canvas, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        return os.path.basename(output_path)
    except Exception as exc:
        logger.warning("Failed to render segmentation overlay: %s", exc)
        return None


def analyze_food_image(
    filepath: str,
    original_filename: str = "",
    upload_folder: Optional[str] = None,
    food_hint: str = "",
) -> Dict:
    """
    Runs the complete AI visual recognition + segmentation pipeline on an image.
    Returns structured dict with:
      - validation_ok, error
      - is_food_image, food_gate
      - top_5_predictions (global meal top-5 with confidence)
      - detected_regions (1..N distinct foods with bbox, area_px, area_ratio, mask stats)
      - plate_info (for portion calibration)
      - annotated_image_filename
      - low_confidence (bool), warnings (list[str])
      - model_status (loaded models / errors)
    """
    pil_img, img_meta, val_err = validate_and_load_image(filepath, original_filename)
    if val_err is not None or pil_img is None:
        return {
            "validation_ok": False,
            "error": val_err,
            "is_food_image": False,
            "top_5_predictions": [],
            "detected_regions": [],
            "plate_info": None,
            "annotated_image_filename": None,
            "low_confidence": True,
            "warnings": [val_err["message"]] if val_err else ["Invalid image."],
            "model_status": REGISTRY.status_summary(),
        }

    if not ML_STACK_AVAILABLE:
        return {
            "validation_ok": True,
            "image_meta": img_meta,
            "error": {
                "code": "MODEL_UNAVAILABLE",
                "message": (
                    "AI photo recognition isn't available on this server. "
                    "Please use manual food entry or the ingredient analyzer instead."
                ),
            },
            "is_food_image": True,
            "top_5_predictions": [],
            "detected_regions": [],
            "plate_info": None,
            "annotated_image_filename": None,
            "low_confidence": True,
            "warnings": ["AI vision libraries (torch/transformers/opencv) are not installed; manual entry is available."],
            "model_status": REGISTRY.status_summary(),
        }

    w, h = pil_img.size
    img_area_px = w * h

    # 1. Global Food-101 + CLIP classification
    f101_global = _classify_food101(pil_img, top_k=5)
    clip_global = _classify_clip_multicultural(pil_img, top_k=8)
    detr_info = _detect_objects_detr(pil_img)

    f101_top_prob = f101_global[0]["confidence"] if f101_global else 0.0
    has_detr_food = len(detr_info.get("food_boxes", [])) > 0 or any(
        o["label"] == "bowl" for o in detr_info.get("container_boxes", [])
    )

    # 2. Food vs Non-Food Gate (if no hint explicitly overrides? No — still check image!)
    food_gate = check_is_food_image(pil_img, f101_top_prob, has_detr_food)
    if not food_gate["is_food"]:
        return {
            "validation_ok": True,
            "image_meta": img_meta,
            "error": {
                "code": "UNSUPPORTED_NON_FOOD_IMAGE",
                "message": food_gate["reason"],
            },
            "is_food_image": False,
            "food_gate": food_gate,
            "top_5_predictions": [],
            "detected_regions": [],
            "plate_info": None,
            "annotated_image_filename": None,
            "low_confidence": True,
            "warnings": [food_gate["reason"]],
            "model_status": REGISTRY.status_summary(),
        }

    global_top5 = _fuse_predictions(f101_global, clip_global, top_k=5)

    # Check if models completely failed to load
    if not global_top5:
        return {
            "validation_ok": True,
            "image_meta": img_meta,
            "error": {
                "code": "MODEL_UNAVAILABLE",
                "message": (
                    "Local AI food recognition models could not be loaded. "
                    "Please use manual food entry below or check model installation."
                ),
            },
            "is_food_image": True,
            "food_gate": food_gate,
            "top_5_predictions": [],
            "detected_regions": [],
            "plate_info": None,
            "annotated_image_filename": None,
            "low_confidence": True,
            "warnings": ["AI vision models failed to load; manual entry is available."],
            "model_status": REGISTRY.status_summary(),
        }

    # 3. Plate & Multi-Region Segmentation
    bgr_img = cv2.cvtColor(np.asarray(pil_img), cv2.COLOR_RGB2BGR)
    plate_info = _detect_plate_circle(bgr_img)
    proposals = _propose_visual_food_regions(bgr_img, detr_info, plate_info)

    region_items: List[Dict] = []
    seen_food_names: Dict[str, int] = {}

    for prop in proposals:
        x1, y1, x2, y2 = prop["bbox"]
        crop = pil_img.crop((x1, y1, x2, y2))
        r_f101 = _classify_food101(crop, top_k=3)
        r_clip = _classify_clip_multicultural(crop, top_k=5)
        r_top5 = _fuse_predictions(r_f101, r_clip, top_k=5)
        if not r_top5:
            continue

        best = r_top5[0]
        if region_items and best["confidence"] < 0.25:
            continue
        box_pixels = max(1, (x2 - x1) * (y2 - y1))
        mask = prop.get("mask")
        mask_pixels = int(np.sum(mask > 0)) if mask is not None else int(box_pixels * 0.72)

        key = best["name"].lower()
        if key in seen_food_names:
            # Merge duplicate region into existing item if same food
            existing = region_items[seen_food_names[key]]
            existing["region_pixels"] += mask_pixels
            existing["area_ratio"] = round(min(0.95, existing["region_pixels"] / float(img_area_px)), 4)
            continue

        seen_food_names[key] = len(region_items)
        region_items.append({
            "region_index": len(region_items),
            "name": best["name"],
            "confidence": best["confidence"],
            "confidence_pct": best["confidence_pct"],
            "top_5": r_top5,
            "bbox": [x1, y1, x2, y2],
            "region_source": prop["source"],
            "region_pixels": mask_pixels,
            "area_ratio": round(min(0.95, mask_pixels / float(img_area_px)), 4),
            "mask": mask,
        })

    # If region cropping somehow produced no items or missed the clear global dish, ensure primary global dish is included
    if not region_items and global_top5:
        best = global_top5[0]
        est_px = int((plate_info["plate_pixels"] * 0.55) if plate_info else (img_area_px * 0.45))
        region_items.append({
            "region_index": 0,
            "name": best["name"],
            "confidence": best["confidence"],
            "confidence_pct": best["confidence_pct"],
            "top_5": global_top5,
            "bbox": plate_info["bbox"] if plate_info else [int(w * 0.1), int(h * 0.1), int(w * 0.9), int(h * 0.9)],
            "region_source": "Global Food Classification",
            "region_pixels": est_px,
            "area_ratio": round(est_px / float(img_area_px), 4),
            "mask": None,
        })

    # If user supplied an explicit dish hint (optional), surface it as top suggestion or add if missing
    if food_hint and food_hint.strip():
        hint_clean = food_hint.strip()
        hint_meta = food_knowledge.get_culinary_metadata(hint_clean)
        hint_name = hint_meta.get("name", hint_clean.title())
        if not any(r["name"].lower() == hint_name.lower() for r in region_items):
            # Insert user hint as an editable high-priority candidate without overwriting AI top-5 honesty
            region_items[0]["user_hint_name"] = hint_name

    # 4. Refine pixel-level masks with CLIPSeg, constrained within each region's padded bbox
    clipseg_masks = _refine_masks_clipseg(pil_img, [r["name"] for r in region_items])
    for reg in region_items:
        c_mask = clipseg_masks.get(reg["name"])
        if c_mask is not None:
            bx1, by1, bx2, by2 = reg["bbox"]
            pad_x = max(12, int((bx2 - bx1) * 0.12))
            pad_y = max(12, int((by2 - by1) * 0.12))
            region_gate = np.zeros((h, w), dtype=np.uint8)
            region_gate[max(0, by1 - pad_y):min(h, by2 + pad_y), max(0, bx1 - pad_x):min(w, bx2 + pad_x)] = 255
            localized_mask = cv2.bitwise_and(c_mask, region_gate)
            if int(np.sum(localized_mask > 0)) >= 0.006 * img_area_px:
                reg["mask"] = localized_mask
                reg["region_pixels"] = int(np.sum(localized_mask > 0))
                reg["area_ratio"] = round(min(0.95, reg["region_pixels"] / float(img_area_px)), 4)
                ys, xs = np.where(localized_mask > 0)
                if len(xs) > 10 and len(ys) > 10:
                    reg["bbox"] = [int(np.min(xs)), int(np.min(ys)), int(np.max(xs)), int(np.max(ys))]
                reg["region_source"] += " + CLIPSeg Pixel Mask"

    # 5. Render annotated segmentation image
    annotated_filename = None
    if upload_folder:
        os.makedirs(upload_folder, exist_ok=True)
        base = os.path.splitext(os.path.basename(filepath))[0]
        out_path = os.path.join(upload_folder, f"seg_{base}.png")
        annotated_filename = _render_segmentation_overlay(bgr_img, region_items, plate_info, out_path)

    # Strip raw numpy masks before returning JSON-serializable payload
    serializable_regions = []
    for reg in region_items:
        clean_reg = {k: v for k, v in reg.items() if k != "mask"}
        serializable_regions.append(clean_reg)

    top_conf = global_top5[0]["confidence"] if global_top5 else 0.0
    low_confidence = top_conf < 0.40
    warnings: List[str] = []
    if low_confidence:
        warnings.append(
            f"Low AI recognition confidence ({round(top_conf * 100, 1)}%). "
            "Please review the Top-5 predictions or correct the food name manually before calculating nutrition."
        )
    if len(serializable_regions) > 1:
        warnings.append(
            f"Multiple food regions ({len(serializable_regions)}) were segmented in this photo. "
            "Verify each item's name and gram weight individually."
        )

    return {
        "validation_ok": True,
        "image_meta": img_meta,
        "error": None,
        "is_food_image": True,
        "food_gate": food_gate,
        "top_5_predictions": global_top5,
        "food101_raw_top5": f101_global,
        "detected_regions": serializable_regions,
        "plate_info": plate_info,
        "detr_objects": detr_info.get("all_objects", []),
        "annotated_image_filename": annotated_filename,
        "low_confidence": low_confidence,
        "warnings": warnings,
        "model_status": REGISTRY.status_summary(),
    }
