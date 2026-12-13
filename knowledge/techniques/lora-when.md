---
id: lora-when
title: When a LoRA is worth it
decision_points: founder, image_director, lora
tags: lora, style, consistency, cost
kind: technique
source: docs/research/LORA_TRAINING.md; studio/art/consistency.py
updated: 2026-12-12
---
Prompt recipe for photographic looks without recurring characters. Reference edits for new or
low-volume illustrated looks. Train a LoRA when volume passes break-even, there are two or more recurring
characters, or reference trials drift (>25% off-look). Default base Qwen-Image-2512 (Apache-2.0,
portable, ~$2 per run). Train only on images with recorded provenance; never on Recraft outputs or stock.
