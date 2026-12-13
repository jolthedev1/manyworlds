# Knowledge library: what to keep, where, and how agents use it

A recommendation for the shared Notion workspace, and what already exists in this repo to support it.

## Three tiers of truth (so nothing is duplicated)

| Tier | Lives in | Holds | Who reads it | Binding? |
|---|---|---|---|---|
| **1. Executable** | Repo (canonical Manyworlds implementation) | Channel bibles, style cards, schemas, QC checks, adapter registry, configs, project state, rights ledger | Code | **Yes** |
| **2. Curated advisory** | Repo `knowledge/`: short markdown entries, versioned | One-idea entries tagged with the decision points where they apply | Agents, at named decision points, within a character budget | Advisory |
| **3. Long-form library** | Notion | Research, case studies, references, the feedback log, drafts, discussion | People always; agents on demand for open questions | No |

- **Promotion rule.** When something should *bind* production, it becomes tier 1: a style-card field, a bible rule or a QC check, plus a test. The Notion page and the `knowledge/` entry then link to that change. Knowledge never quietly overrides config.
- **No mandatory research step.** A production run never calls Notion. Agents read only the small `knowledge/` mirror, and an empty mirror changes nothing (`STUDIO_KNOWLEDGE=0` turns it off). A research agent may search Notion when a question is open, for example "what did we learn last time about map animations?". That is a choice, never a gate.

## What knowledge earns its place (most to least useful)

1. **Your feedback and preferences.** The highest leverage and the smallest volume. Every note you give on a cut is a candidate rule. Most are scoped to a property or a video; a few are global.
2. **Lessons learned from our own runs.** What broke, how QC or the critic caught it (or didn't), and the rule that came out of it. These are specific and can't be found anywhere else.
3. **Model capabilities, costs and limits.** Decays fast, so every entry carries a "last verified" date and a source, and expires after about 60 days.
4. **Style and visual references with rights status.** For each reference: what to learn from it, and whether it is look-only, trainable or off-limits. This feeds the property founder and LoRA datasets.
5. **Technique playbooks**, each saying when it applies and when it doesn't:
   - image prompting per model
   - LoRA recipes
   - i2v
   - compositing and depth
   - captions and typography
   - sound
   - packaging
6. **Channel case studies.** Study the craft, never copy the identity: what works, why, and what *not* to copy.
7. **Storytelling and consumer psychology.** Useful as a small set of named principles tied to decision points: hooks, open loops, payoff timing, thumbnail and title promise. Less useful as long essays, which models already broadly know.

**Least useful:**
- copies of vendor documentation (link it instead)
- generic theory the models already know
- anything that restates a config

## Proposed Notion structure

Use databases rather than free pages, so entries can be filtered, dated and synced.

| Database | Key properties | Notes |
|---|---|---|
| **Feedback & Preferences** | Date · Property / video · Your words (verbatim) · Interpretation · Scope (global / property / video) · Status (new → adopted → promoted / rejected) · Promoted to (link to commit or file) | You write or dictate. Agents draft interpretations; you or the lead adopt. |
| **Lessons** | What happened · Evidence (run, frame, timestamp) · Rule · Decision points · Status | Drafted by QC and the critic after runs; reviewed before adoption. |
| **Techniques & Playbooks** | Topic (image gen, LoRA, i2v, editing, captions, sound, packaging, compositing) · Applies when / doesn't · Recipe · Models and versions · Last verified | The bulk of the craft. |
| **Models & Vendors** | Model / service · Provider · Price · Licence (incl. training-on-outputs) · Strengths · Limits · Last verified · Source | Mirrors `docs/research/*` and replaces them over time. |
| **Style & Reference Library** | Image · What to learn · Rights (look-only / trainable / no) · Properties using it · Source | Never used as training data unless Rights = trainable with evidence. |
| **Channel Case Studies** | Channel · Format · What works (craft) · What not to copy · Example videos (links only) | We study these channels; we never download from YouTube. |
| **Media Sources** | Source · Licence · API · Our integration · Gotchas | Matches `OWNER_ACTIONS.md`. |
| **Principles** (pages) | Creative and editorial; typography and captions; motion and editing; narration, music and sound; storytelling and psychology | Short pages, each ending in numbered principles that can become `knowledge/` entries. |

## How agents use it (built in this round)

- **`studio/knowledge.py`:**
  - `lookup(decision_point, tags=…)` returns adopted entries for that decision point. Owner preferences come first, then principles, techniques and lessons. Results stay inside a character budget, so prompts don't bloat.
  - `brief()` formats the results as an advisory block. The block says the brief and the owner's instructions win on conflict.
- **Wired in:** the director's shot-list prompt and the critic's frame review.
- **Natural next consumers:** the property founder, image director, caption planner, sound planner and packaging. Each is one call.
- **Seed entries (9).** Your standing creative direction and restrictions, and B-roll specificity. Then captions, i2v motion-only prompts, when a LoRA is worth it, and LoRA captioning. Two lessons from our runs: theme contrast, and footage sound.

## Sync (when the workspace exists)

- **Read path:** Notion → `knowledge/`.
  - Only entries with Status = adopted and at least one decision point are exported.
  - Each is cut to one idea of about 120 words, linking back to the Notion page.
  - The export is committed, so production stays reproducible and offline.
- **Write path:** agents → Notion.
  - Agents create *draft* Lessons and Feedback interpretations after runs.
  - Nothing is auto-adopted.
- This session can reach Notion through its connector, so the first sync can be agent-driven, with no integration token in the environment. A scripted sync can follow once the structure settles.

## Setup checklist for you

1. Create a teamspace, for example "Manyworlds Knowledge", with the databases above. I can create them through the Notion connector if you'd like; tell me where.
2. Share it with the Notion connector used by these sessions, read-only at first.
3. Put existing feedback in the Feedback database, even rough. It is the most valuable input.
4. Decide who adopts entries: you alone, or a lead as well.

## v1.5: the Notion workspace is live

The owner's workspace "Manyworlds | Shared Intelligence" replaces the structure proposed above. The
integration bot "manyworlds" reads it through the proxy-injected key.

- `python -m studio.notion_sync pull` mirrors the Knowledge library (MW-K-*) and Decisions & learnings (MW-D-*) into `knowledge/notion/`.
- Agents read the mirror through `knowledge.brief()`, never Notion directly. Briefs label each item with its evidence level ("[owner directive]", "[reported]" ...).
- `notion_sync.contribute(Draft(...))` follows the workspace protocol: search first, record provenance, never promote silently.
- Production config, policies, code, weights, credentials and state stay in the repository. Notion holds knowledge and decisions only.
