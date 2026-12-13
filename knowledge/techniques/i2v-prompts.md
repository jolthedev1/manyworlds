---
id: i2v-motion-only
title: Image-to-video prompts describe motion only
decision_points: image_director, director
tags: i2v, prompting
kind: technique
source: docs/research/GENERATION_MODELS.md
updated: 2026-12-12
---
The still already fixes the look; re-describing it invites drift. Say what moves, how, and what the
camera does ("steam drifts left, slow push-in"), forbid new objects and text. Keep clips 5 s unless the
beat needs more; audio off unless native sound is wanted. Check that a property LoRA look survives i2v
before relying on it (LoRA plan S1 i2v check).
