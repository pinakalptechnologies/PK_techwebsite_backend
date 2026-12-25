# Archived UI: 4-Tile Stacking Pillar Deck

Preserved from `PK_frontend/src/pages/ServicesPage.tsx` and `PK_frontend/src/index.css` on 2026-12-25.

## What's here
- `PillarDeckSection.tsx`: Complete React component with `PILLAR_ARCHITECTURE` metadata, damped `rAF` scroll-driven 4-card stacking cascade (`curRise`/`tgtRise`, scale/blur/opacity progression, two-beat exit fade, wheel guard), specular pointer tracking, and full card markup.
- `pillar-deck.css`: Extracted desktop, reduced-motion, `<=960px`, and `<=1023px / <=679px` styles for `.pillars-deck-stage`, `.pillars-deck-sticky`, `.deck-viewport`, `.deck-cards`, `.deck-card`, `.pillar-card-*`, `.pillar-preview-*`, `.pillar-module-*`, `.pillar-ticks`, `.pillar-floor-pill`, `.pillar-domain-links`, and `.pillar-scope-btn`.

## Runtime note
This directory is **intentionally ignored** by FastAPI, Alembic, and `pytest`. To re-enable the stacking deck in `PK_frontend`, copy both files back into `PK_frontend/src/`, import `pillar-deck.css`, and wire `PillarDeckSection` inside `ServicesPage.tsx` with the existing `domains`, `executivePillars`, and `pillarPathForSlug` helpers from `@/content/site`.
