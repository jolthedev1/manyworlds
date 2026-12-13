---
id: lesson-theme-contrast
title: Check contrast on the rendered frame, not the palette
decision_points: critic, editor
tags: graphics, contrast, qc
kind: lesson
source: repo (v1.3: 3-digit hex parse produced a dark wash on a light theme)
updated: 2026-12-12
---
A light-ground theme rendered dark because a colour parser read #F1E8D6 as #F1E. Palette-level checks
passed; only the still review caught it. Review a few rendered stills per theme change, and keep
provenance tags on a fixed dark plate so they read on any background.
