# Daily Reflection Tree

A deterministic, three-axis psychological reflection tool for employees.
No LLM at runtime. No randomness. Same answers always produce the same conversation.

---

## Project Structure

```
reflection_agent/
├── reflection-tree.json    # Part A — the full tree as structured data
├── agent.py                # Part B — CLI tree walker
├── design-writeup.md       # Design decisions, psychology, trade-offs
├── transcript_victor.txt   # Sample path: Victor / Contributing / Altrocentric
├── transcript_victim.txt   # Sample path: Victim / Entitled / Self-centric
├── requirements.txt
└── README.md
```

---

## How to Run (Part B)

```bash
# No dependencies beyond Python 3.9+ standard library
python agent.py

# Use a custom tree file
python agent.py --tree path/to/custom-tree.json
```

No API keys. No installation required. Just Python.

---

## The Three Axes

| Axis | Spectrum | Psychology |
|------|----------|------------|
| 1. Locus | Victim ↔ Victor | Rotter (1954), Dweck (2006) |
| 2. Orientation | Entitlement ↔ Contribution | Campbell et al. (2004), Organ (1988) |
| 3. Radius | Self-Centric ↔ Altrocentric | Maslow (1969), Batson (2011) |

---

## Tree Structure (Part A)

The tree is a JSON file with a flat list of nodes. Each node has:

| Field | Purpose |
|-------|---------|
| `id` | Unique identifier |
| `parentId` | Parent node (builds hierarchy) |
| `type` | `start` / `question` / `decision` / `reflection` / `bridge` / `summary` / `end` |
| `text` | What the employee sees. Supports `{NODE_ID.answer}` interpolation |
| `options` | Fixed choices (questions) or routing rules (decisions) |
| `target` | Explicit jump target — overrides child lookup |
| `signal` | Axis tally to record: e.g. `axis1:internal` |

Decision node routing rules (in `options`):
```
answer=OPT1|OPT2:TARGET_A;answer=OPT3|OPT4:TARGET_B
```

---

## Node Count

| Type | Count |
|------|-------|
| start | 1 |
| question | 12 |
| decision | 11 |
| reflection | 8 |
| bridge | 2 |
| summary | 1 |
| end | 1 |
| **Total** | **36** |

---

## Guardrails (Anti-Hallucination for Static Trees)

Since the tool runs with no LLM, "hallucination" means silent misrouting —
producing a reflection that doesn't match what the employee actually said.
Four guardrails prevent this:

1. **Tree validation on load** — checks all fields, types, and references before the session starts
2. **Decision node fallback warning** — if no routing rule matches, stops with a clear error
3. **Cycle detection** — if a node appears twice in the path, stops and reports it
4. **Interpolation safety** — missing `{placeholder}` values render as `[NODE_ID]`, not as crashes or raw template syntax
