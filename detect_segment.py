"""Run local Grounding DINO + MobileSAM; save boxes, masks, and an overlay."""
import argparse
import gc
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'vendor/MobileSAM'))
os.environ.setdefault('HF_HOME', str(ROOT / '.cache/huggingface'))
os.environ.setdefault('TORCH_HOME', str(ROOT / '.cache/torch'))
os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont, ImageOps
from torchvision.ops import nms
from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
from mobile_sam import SamPredictor, sam_model_registry


SEPARATORS = {101, 102, 1012}   # [CLS], [SEP], '.'


def phrase_spans(input_ids, tokenizer):
    """Token index spans of each '.'-separated prompt phrase, with the phrase text."""
    spans, current = [], []
    for index, token in enumerate(input_ids):
        if token in SEPARATORS:
            if current:
                spans.append((tokenizer.decode([input_ids[i] for i in current]).strip(), current))
            current = []
        else:
            current.append(index)
    return spans


def best_phrase_detections(token_probs, boxes_cxcywh, input_ids, tokenizer, threshold, width, height):
    """One label per box: the single prompt phrase with the highest token score.

    The library's default post-processing joins every token above a low cutoff,
    producing mixed labels such as 'door doorway door frame'. Here each phrase is
    scored separately (max over its tokens) and only the best phrase is kept.
    """
    spans = phrase_spans(input_ids, tokenizer)
    if not spans:
        raise ValueError('Prompt has no phrases; separate categories with periods.')
    phrase_scores = torch.stack([token_probs[:, idx].max(dim=1).values for _, idx in spans], dim=1)
    scores, best = phrase_scores.max(dim=1)
    keep = scores > threshold
    cx, cy, w, h = boxes_cxcywh[keep].unbind(-1)
    boxes = torch.stack([(cx - w / 2) * width, (cy - h / 2) * height,
                         (cx + w / 2) * width, (cy + h / 2) * height], dim=-1).cpu()
    boxes[:, 0::2].clamp_(0, width)
    boxes[:, 1::2].clamp_(0, height)
    labels = [spans[i][0] for i in best[keep].tolist()]
    return boxes, scores[keep].cpu(), labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--prompt', default='chair. sofa. table. curtain. air conditioner. ceiling fan. lamp. cabinet. rug. picture frame. window. door.')
    parser.add_argument('--threshold', type=float, default=0.30)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / 'outputs' / args.image.stem
    output.mkdir(parents=True, exist_ok=True)
    image = ImageOps.exif_transpose(Image.open(args.image)).convert('RGB')
    width, height = image.size
    print('Detecting objects on CPU...', flush=True)
    model_id = 'IDEA-Research/grounding-dino-tiny'
    processor = AutoProcessor.from_pretrained(model_id, local_files_only=True)
    model = AutoModelForZeroShotObjectDetection.from_pretrained(model_id, local_files_only=True).eval()
    inputs = processor(images=image, text=args.prompt, return_tensors='pt')
    with torch.inference_mode():
        predictions = model(**inputs)
    boxes, scores, labels = best_phrase_detections(
        predictions.logits[0].sigmoid(), predictions.pred_boxes[0], inputs.input_ids[0].tolist(),
        processor.tokenizer, args.threshold, width, height)
    keep = nms(boxes, scores, 0.5).tolist()
    detections = [dict(label=labels[i], confidence=float(scores[i]),
                       box_xyxy=boxes[i].tolist()) for i in keep]
    del model, processor, predictions, inputs
    gc.collect()
    print(f'Segmenting {len(detections)} detected objects...', flush=True)
    overlay = image.convert('RGBA')
    records = []
    if detections:
        sam = sam_model_registry['vit_t'](checkpoint=str(ROOT / 'weights/mobile_sam.pt')).eval()
        predictor = SamPredictor(sam)
        with torch.inference_mode():
            predictor.set_image(np.array(image))
            for index, detection in enumerate(detections):
                masks, scores, _ = predictor.predict(box=np.array(detection['box_xyxy']), multimask_output=False)
                mask = masks[0]
                mask_name = f'mask_{index:02d}.png'
                Image.fromarray(mask.astype(np.uint8) * 255).save(output / mask_name)
                color = tuple(int(v) for v in np.random.default_rng(index + 10).integers(50, 240, 3))
                layer = Image.new('RGBA', image.size, (*color, 0))
                layer.putalpha(Image.fromarray(mask.astype(np.uint8) * 85))
                overlay = Image.alpha_composite(overlay, layer)
                detection.update(mask=mask_name, mask_score=float(scores[0]), mask_pixels=int(mask.sum()), color=color)
                records.append(detection)
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.load_default(size=max(14, width // 75))
    for index, detection in enumerate(records):
        box = detection['box_xyxy']
        color = tuple(detection['color']) + (255,)
        draw.rectangle(box, outline=color, width=max(2, width // 400))
        label = f"{index}: {detection['label']} {detection['confidence']:.2f}"
        position = (box[0], max(0, box[1] - 24))
        draw.rectangle(draw.textbbox(position, label, font=font), fill=(0, 0, 0, 220))
        draw.text(position, label, font=font, fill=color)
    overlay.convert('RGB').save(output / 'annotated.jpg', quality=92)
    metadata = dict(source=str(args.image.resolve()), image_size=[width, height],
                    prompt=args.prompt, threshold=args.threshold, detections=records)
    (output / 'detections.json').write_text(json.dumps(metadata, indent=2))
    print(json.dumps([{'label': d['label'], 'confidence': round(d['confidence'], 3)} for d in records], indent=2))
    print(f'Saved results to {output}', flush=True)


if __name__ == '__main__':
    main()
