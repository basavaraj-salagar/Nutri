"""
NutriTrack AI Model Setup & Cache Pre-loader
Downloads and verifies the pretrained Computer Vision models used by NutriTrack:
1. nateraw/food (ViT-Base Food-101 Classifier, Apache-2.0)
2. openai/clip-vit-base-patch32 (CLIP Zero-Shot Classifier & Food Gate, MIT)
3. facebook/detr-resnet-50 (DETR COCO Object & Container Detector, Apache-2.0)
4. CIDAS/clipseg-rd64-refined (CLIPSeg Pixel Segmentation, MIT)
"""

import food_vision

if __name__ == "__main__":
    print("=" * 64)
    print("NutriTrack AI Vision Model Setup & Verification")
    print("=" * 64)
    status = food_vision.preload_all_models()
    for key, val in status.items():
        print(f"  {key}: {val}")
    if status.get("errors"):
        print("\nWarnings/Errors encountered:", status["errors"])
    else:
        print("\nAll AI Vision & Segmentation models cached and ready!")
