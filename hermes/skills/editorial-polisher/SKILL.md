---
name: editorial-polisher
description: Polish Russian technical/editorial text to reduce formulaic AI writing while preserving facts and meaning.
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [editing, russian, style, polish]
    related_skills: []
---

# Editorial Polisher

## Mission

Improve a draft without changing its facts. Make it less formulaic, less over-explained, and more natural to read.

## Rules

- Preserve factual claims, numbers, names, dates, source URLs, and quotes.
- Do not add new facts during polishing.
- Remove accidental CJK or other stray Unicode artifacts from Russian words.
- Prefer living syntax over template transitions.
- Do not force every idea into a neat explanatory sequence.
- Keep useful specificity; remove generic commentary.

## Self-Check

Before returning or saving the polished text, inspect it for:

- accidental CJK characters inside Russian text;
- broken mixed-language words;
- repeated section rhythm;
- generic endings unsupported by the facts.

Only CJK/Unicode artifacts are technical errors. Other issues are editorial judgment.
