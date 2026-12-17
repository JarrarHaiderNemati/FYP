"""Download Grounding DINO Tiny and check both models on a synthetic image."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("HF_HOME", str(ROOT / ".cache/huggingface"))
os.environ.setdefault("TORCH_HOME", str(ROOT / ".cache/torch"))

import numpy as np
import torch
from PIL import Image
from mobile_sam import sam_model_registry, SamPredictor
from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection

print("Loading MobileSAM on CPU...")
sam = sam_model_registry["vit_t"](checkpoint=str(ROOT / "weights/mobile_sam.pt"))
sam.eval()
image = np.zeros((128, 128, 3), dtype=np.uint8)
image[32:96, 32:96] = 255
predictor = SamPredictor(sam)
with torch.inference_mode():
    predictor.set_image(image)
    masks, scores, _ = predictor.predict(box=np.array([32, 32, 96, 96]), multimask_output=False)
assert masks.shape == (1, 128, 128)
print("MobileSAM inference passed.")
del predictor, sam

print("Downloading/loading Grounding DINO Tiny (first run takes longer)...")
model_id = "IDEA-Research/grounding-dino-tiny"
processor = AutoProcessor.from_pretrained(model_id)
model = AutoModelForZeroShotObjectDetection.from_pretrained(model_id).eval()
inputs = processor(images=Image.fromarray(image), text="a square.", return_tensors="pt")
with torch.inference_mode():
    outputs = model(**inputs)
# Unused text positions are masked with -inf, giving valid zero probabilities.
assert not torch.isnan(outputs.logits).any()
assert not torch.isposinf(outputs.logits).any()
assert torch.isfinite(outputs.logits.sigmoid()).all()
assert torch.isfinite(outputs.pred_boxes).all()
print("Grounding DINO inference passed.")
print("Apple GPU available:", torch.backends.mps.is_available())
print("Both models are installed; verification used CPU for compatibility.")
