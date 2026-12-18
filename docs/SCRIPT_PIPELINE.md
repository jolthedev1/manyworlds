# The script pipeline: topic → angle → single-author script → fact gate

The platform's script path. It turns a topic into a locked narration script by the process that won the
ep01 v3 and ep02 blind tests, which were first run by hand (`examples/ep02_aairpass/script_lab/`,
`examples/ep01_airline_bank/script_lab_v3/`). The v2 committee (`engine.py`: angle tournament, story bible,
punch-up passes, persona panel) lost its blind tests 0–3 twice. It still runs, but only behind `--committee`.

```
topic ─► preflight  OpenRouter credit ≥ what the run may spend, or it does not start
      ─► 1 ANGLE      saturation search ─► author pitches the missed angles ─► cross-family scores
                      ─► PROTAGONIST GATE (a named person/institution facing a consequence, or rejected)
                      ─► "is it taken?" search, always on the chosen one ─► angle.json / angle.md
      ─► 2 SCRIPT     the TOPIC's core questions (before research) ─► research (plan ─► web search with
                      citations ─► direct reads ─► FRED / SEC EDGAR) ─► facts.md ─► COVERAGE GATE (every core
                      question answered by a fact; one repair search each, else stop)
                      ─► beats (ONE evolving diagram, states S1..Sn; every core question answered by a beat)
                      ─► d1, one author, for the ear
                      ─► generic baseline (another family, same facts) ─► blind A/B, both orders, hidden labels
                      ⟲ revise from the judges' reasons until it wins by the margin (or rounds/budget run out)
                      ─► house lint + automatic repair ─► house rubric (repair MANDATORY on a fail)
                      ─► script coverage check ─► display twin ─► stop here unless READY
      ─► 3 FACT GATE  extract every claim/number/quote ─► plan ─► evidence (direct reads, FRED/EDGAR, search)
                      ─► judge (another family) + status rules in code ─► minimal fixes, spoken+display in sync
                      ─► lock / blocked, with the hosts that would settle each open item
      ═► STATUS       LOCKED | BLOCKED (reasons) | NEEDS_REPAIR (reasons) | BUDGET_EXHAUSTED (reasons)
```

## The run's status

Every command ends with exactly one status, printed as a banner and written to `<out>/STATUS.md` and
`<out>/status.json` (also `run_summary.json` for `run`). Read it first.

| Status | Means | Exit |
|---|---|---|
| `LOCKED` | every stage finished and every check passed | 0 |
| `BLOCKED` | something outside the pipeline stops the lock: an on-screen quote no primary source here confirms, an unfixed contradiction, no search, unreadable credit | 2 |
| `NEEDS_REPAIR` | a check found a defect that is still there: no angle with a real protagonist, every angle already told, a core topic question unanswered, the draft never beat the generic baseline, the rubric still failing (or its mandatory repair unaffordable) | 3 |
| `BUDGET_EXHAUSTED` | a required step could not run within the caps or the account's credit: the chosen angle's coverage check, the blind test, the rubric, the fact gate's search or judge | 4 |
| `READY` | not final: a single stage (`angle`, `script`) finished and the next may run | 0 |

The rule that separates the last two: a defect that was found and not fixed is `NEEDS_REPAIR`, even when
money is why it wasn't fixed; a check that never ran is `BUDGET_EXHAUSTED`. When several apply, all reasons
are listed and the status is the one that needs the most to fix (BUDGET_EXHAUSTED > NEEDS_REPAIR > BLOCKED).
`run` does not fact-check a script that is not `READY`: it would pay to check text that must change.

## Run it

```
PYTHONPATH=. python -m studio.script_engine run --topic "how cash payers fund card rewards" \
    --out examples/pipeline_runs/how_cash_payers_fund_card_rewards --budget 3

# or one stage at a time (each reads what the previous one left in --out)
PYTHONPATH=. python -m studio.script_engine angle  --topic "..." --out DIR
PYTHONPATH=. python -m studio.script_engine script --out DIR            # the default script path
PYTHONPATH=. python -m studio.factcheck --out DIR                         # exit code = status (above)

# fact-check any hand-made script (ep02 style facts.md works too)
PYTHONPATH=. python -m studio.factcheck --out /tmp/fc --script final.txt --display final_display.txt --facts facts.md

# the old committee
PYTHONPATH=. python -m studio.script_engine script --committee --dossier D.md --out DIR [--old OLD.txt --config C.json]
```

Options: `--budget` (run cap, default $3), `--caps angle=0.45,script=1.85,factcheck=0.7` (stage caps),
`--models roles.json` (any role, below), `--margin 0.75` (share of blind verdicts to win), `--max-rounds 3`,
`--polish N` (extra revise-and-beat-the-champion rounds), `--judge-effort`, `--author-effort`,
`--facts FILE` (skip research and use a facts file; facts.json from this pipeline or a markdown facts file),
`--brief FILE` (skip the angle stage), `--no-preflight` (skip the credit check; logged). The v2 form `python -m studio.script_engine --dossier D --out DIR` now
runs the single-author loop with D as its facts file.

## Outputs (in `--out`)

| File | Stage | What |
|---|---|---|
| `STATUS.md`, `status.json` | all | the run's one status and its reasons |
| `preflight.jsonl` | all | every credit check: what the run needed, what the account (and key) held |
| `angle.json`, `angle.md` | 1 | the chosen angle and its protagonist and consequence, rationale, saturation table (with URLs), ranking, "is it taken?" checks, angles the protagonist gate rejected and why |
| `coverage.md` | 2 | the topic's core questions with their anchor terms, and the facts, beats and script paragraphs that answer each |
| `facts.json`, `facts.md` | 2 | the fact base: ID, fact, status (PRIMARY/PRESS/SECONDARY/CONFLICT), seen via (search excerpt, direct read, official data), source URL, supporting words; conflicts; do-not-say |
| `beats.md` | 2 | question ladder, the spine (one diagram, tokens, states S1..Sn), a state per beat, honesty clauses |
| `drafts/` | 2 | d1, d2..., `generic.txt` |
| `ab_runs/<tag>.json`, `ab.md` | 2 | every blind verdict with reasoning and first click-away lines; the tally table |
| `script_final.txt`, `script_final_display.txt` | 2 | the script before the fact gate |
| `script_result.json` | 2 | champion, stop reason, A/B history, lint (before/after/repairs), rubric |
| `final.txt`, `final_display.txt` | 3 | the fact-checked script (spoken, and numerals for the screen; same sentences) |
| `factcheck.md`, `claims.json` | 3 | every claim, its evidence and status |
| `script_fixes.md` | 3 | each applied edit: before, after, display, why |
| `lock.json` | 3 | `locked`, gate status, blockers, checks the budget did not cover, the hosts that would settle each open item, refused hosts |
| `network.json` | 2–3 | every direct fetch, and every host the network proxy refused |
| `costs.jsonl` | all | every model call: stage, agent, model, USD, tokens |
| `state/<stage>/*.json` | all | checkpoints |
| `cassette/` | all | recorded responses when `STUDIO_PIPELINE_RECORD=1` |

## What each stage encodes from the manual process

**1. Angle** (`studio/script_engine/angle.py`). ep02's notes: check saturation by web search only (no YouTube
downloads), find the default story every piece tells, and take an explicit "what they missed" angle carried
by a person and a primary document. The author pitches six. Two judges of other families score them on
freshness (weighted ×1.6), people, documents, surprise, stakes, takeaway and packaging, and vote
`protagonist_ok`.
- *Protagonist gate* (a rule, not a weight). Each pitch names its `protagonist` and the `consequence` it
  faces. Rejected whatever it scored: no proper name (a group such as "consumers" or "cash payers" is not
  one), no stated consequence, or a majority of judges saying nobody named really faces one (a spokesman
  defending a policy does not). If every pitch is rejected the stage stops `NEEDS_REPAIR`. The live run's
  chosen angle (A5, carried by "JPMorgan's Jamie Dimon defending the Sapphire Reserve cost") is what this gate
  is for: its script had no protagonist and scored 5.0 on people/stakes.
- *Is it taken?* Surviving angles are searched again in rank order ("is anybody already telling THIS
  angle?") until one is not; a taken angle is skipped and the skip is in the rationale. The chosen angle is
  ALWAYS checked: if the budget can't pay for its check the stage stops `BUDGET_EXHAUSTED`, and if search
  returns nothing it stops `BLOCKED`. Scoring reserves room for this check.

**2. Single-author loop** (`studio/script_engine/author.py`, the default).
- *Topic anchoring* (`coverage.py`). Before any research, a cheap call writes the TOPIC's 3–5 core questions
  (who pays, how much, through what fee...) from the topic alone, each with anchor groups
  (`"cash payer|cash-paying|pays cash"`, `"household|households"`, `"a year|per year|annual"`). Research,
  beats and drafts see them beside the angle brief. Code then checks, with no model involved: every question
  has a fact containing a term from every anchor group (if not, one targeted search per open question, then
  the stage stops `NEEDS_REPAIR` before drafting); every question has a beat that lists it in `answers` AND
  uses a fact that answers it (one re-plan, then stop); and the final script answers each in one paragraph
  (else `NEEDS_REPAIR`). This catches the live run's drift: its facts, researched from the unspent-points
  angle, answer none of the cash-payer questions (`test_coverage_check_catches_the_live_runs_cash_payer_drift`).
- *Research.* A plan (questions, primary-document URLs, FRED series, SEC XBRL concepts) → one web search per
  question, with the search engine's citations kept → direct reads of the primary URLs (a cheap model
  extracts verbatim facts) → official values through `studio.verified_data` → a compile step with status
  labels, conflicts and a do-not-say list. A finding whose URL the search never returned is dropped unless
  confirmed. Official data rows are kept exactly as fetched.
- *Beats.* One beat per paragraph, ONE evolving diagram built once and then only modified (the Money Pipe /
  Forever Scale idea), each beat tied to a state.
- *Draft.* One author (the strongest writer; `author` role), the full house craft block, and the EAR RULES
  that won: scene open, the central question by ~0:45, numbers in words and ≤3 figures per ~50 words, keep the
  named concept (removing it lost R3 3:5), keep one honesty clause, paraphrase quotes that came through
  search excerpts, ≤3 date openers, a description not advice.
- *Generic baseline.* `make_generic.py` as code: a strong model of another family, told to be accurate,
  chronological and professional from the same facts. A fair baseline, not a strawman.
- *Blind A/B.* `ab.py` as code: every judge reads both orders; labels hidden ("script 1 / script 2"); the
  ep02 sheet (keep 30 s / 2 min / 5 min, hook, ear, value per minute, entertaining, takeaway, trust, watch
  to the end, overall, first click-away lines). 0–1 answers are normalised to percent. Failed verdicts are
  retried once, sequentially (402 bursts).
- *Loop.* The draft must win `margin` of the valid verdicts (default 75%, i.e. 6 of 8) with at least
  `min_valid`. Otherwise the author revises from the judges' reasons, told to act on what judges value, not
  on every complaint (the R3 lesson), and it is tested again. It stops on a win, the round cap or the
  budget; the best draft so far is the champion. `--polish N` adds ep02's R2/R4 move: revise the winner and
  keep the revision only if it beats the champion head to head.
- *Lint.* `studio.craft.lint` with automatic repair: date openers beyond the house cap get the date moved
  inside the sentence (exactly the ep02 Vroom fix: "Airline security handed Jacques Vroom a letter at
  check-in at Heathrow in July two thousand eight."), then sentence-level model fixes for banned phrases,
  banned patterns and digits, at most two rounds.
- *Rubric.* The house `critic_rubric` by two judges, `rubric_total`. A fail makes the repair pass mandatory
  (on the weakest dimensions, kept only if the total improves). If the repair can't be afforded, or the
  script still fails after it, the stage ends `NEEDS_REPAIR` with the scores in the reasons, never "done".
- *Status.* `READY` only when the draft beat the generic baseline by the margin, the rubric passed and the
  script answers every core question.
- *Display.* Numerals for the screen; every sentence is checked against its spoken twin and falls back to
  the spoken text if it drifts.

**3. Fact gate** (`studio/factcheck/`). ep02's `facts_verified.md` and `script_fixes.md` as code.
- *Extract* every claim, number, quote, attribution, event, comparison and causal claim, sentence-indexed.
  Code adds any sentence with a figure or a quotation the model missed. Every direct quotation is treated as
  shown on screen.
- *Evidence.* Direct reads of the facts file's source URLs (quotes are searched for verbatim on the page);
  FRED and SEC EDGAR through the existing connectors with `check_number`; web search in batches, whose
  citations are excerpts, never reads. For a company figure the gate also finds the 10-K itself through the
  EDGAR submissions index (`filing_url`) and reads it on www.sec.gov, so a number in a filing can be
  primary even when the company's own site is not reachable. Every URL is fetched once per run (memoized).
  On a direct read, a figure counts as supported only by the figure check below (`_figures_on_page`).
- *Degraded mode.* If the extract, plan, judge, fixer or search call fails or the budget is gone, the gate
  falls back to code (claim cover from figures and quotes, a plan from the facts file's URLs, status from
  the evidence rules alone) and says so in `factcheck.md` notes. It never promotes a claim it could not read.
  When the budget cut the search or the judge, the gate is incomplete: not locked, status `BUDGET_EXHAUSTED`
  (unless something already blocks it), and `lock.json` lists what was not checked.
- *Figure check* (code). A figure counts as found on a page only when ONE sentence or table row holds the
  number with its unit and currency (`$16.5 billion`, not `16.5 million` or a bare `16.5`) and the claim's
  subject (`Claim.subject`, e.g. "Membership Rewards liability": two of its words). Sentences split at
  terminal punctuation but not after initials or abbreviations (U.S., Co.); rows are lines, as
  `html_to_text` and `pdftotext -layout` produce them.
- *Status* by a judge of another family, then enforced in code (`FactGate.finalize`):
  VERIFIED-PRIMARY only from a direct read of a primary source or official data (quotes: found verbatim);
  VERIFIED-SECONDARY needs two independent sources (Wikipedia and its mirrors count once); SNIPPET-ONLY
  when only search excerpts support it; CONTRADICTED whenever official data disagrees, whatever the judge
  said; UNVERIFIABLE-HERE otherwise, with the hosts that would settle it.
- *Fixes.* Minimal edits for every CONTRADICTED claim, and (default; `--no-weak` turns it off) for
  UNVERIFIABLE-HERE claims the judge marks high-risk, which is how ep02 cut its unverified good-faith line.
  The fixer writes each edit twice (spoken, display); `ScriptPair` refuses an edit that would make the twins
  drift or put digits in the spoken text. The date-opener cap is re-applied after the fixes.
- *Lock* is blocked while a quote shown on screen is not VERIFIED-PRIMARY, or a contradiction stands
  unfixed. `lock.json` lists, per open item, the hosts that would settle it.
- *Network honesty.* `studio/factcheck/net.py` fetches exactly the URL a source names. A host the proxy
  refuses is recorded in `network.json` with the reason, is not retried, and no mirror, cache or archive
  copy is tried in its place. Only `sec.gov` hosts get the contact address in the User-Agent (SEC requires it).

## Resuming, spend and providers

- **Resume.** Every step writes `state/<stage>/<step>.json` atomically; a rerun loads it instead of paying
  again. `angle.json` short-circuits stage 1. Delete a checkpoint to redo that step (and the later ones that
  depend on it).
- **Preflight.** Before a paid run, `runtime.preflight` reads OpenRouter's `/api/v1/credits` (account) and
  `/api/v1/key` (the key's own limit, if any); both reads are free. The run refuses to start (`BUDGET_EXHAUSTED`)
  when the smaller of the two is below what the run may still spend (the run cap minus what a resumed run
  already spent), and `BLOCKED` when neither can be read. Skipped for replay/none providers; `--no-preflight`
  overrides. Every check is appended to `preflight.jsonl`.
- **Spend.** `StageLedger` logs every call to `costs.jsonl` with its stage (the agent name's first part) and
  refuses a call that would start with less than its reserve left in the stage cap or the run cap. The A/B
  loop stops cleanly on the budget and keeps the best draft; research stops early to protect the drafting and
  blind-test share. Output allowances are capped per call (`runtime.cap_tokens`), because OpenRouter reserves
  credit for every in-flight call's `max_tokens` and a burst of parallel judges can otherwise be refused
  (HTTP 402).
- **Providers by env var.**
  - `STUDIO_PIPELINE_LLM` = `openrouter` (default) | `anthropic` | `replay[:DIR]`
  - `STUDIO_PIPELINE_SEARCH` = `openrouter` (default; OpenRouter's web plugin, citations kept) | `none` | `replay[:DIR]`
  - `STUDIO_PIPELINE_MODEL_<ROLE>` for any role (comma-separated for lists), or `--models roles.json`.
  - `STUDIO_PIPELINE_RECORD=1` records every answer to `<out>/cassette/`; `replay` plays it back for nothing.
- **Roles** (`runtime.DEFAULT_ROLES`): `author`, `generic`, `judges` (four families), `rubric`,
  `angle_judges`, `research`, `search`, `extract`, `verify`, `fixer`, `display`. Judges of the author's family
  are dropped automatically: a model never grades its own family's homework.

## Tests

`tests/test_script_pipeline.py`, all on mocked or recorded responses (no network, no spend): ledger caps and
persistence; checkpoint resume (including a half-written file); role overrides and the family rule; provider
swap by env var; the ep02 date-opener fix; spoken/display sync and drift refusal; refused hosts recorded and
never retried; source independence; the angle stage skipping a taken angle and resuming with no calls; a
record-then-replay run through the CLI; the whole single-author loop (research with official data, a lost
round, a revision, a win, lint repair, rubric, display parity, resume with no calls); the budget stop; the
fact gate (official data overruling the judge, a fix applied to both twins, a snippet-only on-screen quote
blocking lock with its settling host, the refused host recorded); the status rules; claim coverage; CLI parsing.
Follow-ups: the protagonist gate (a group, and a commentator judged to have no stakes, rejected whatever they
scored); the chosen angle's mandatory check (search empty: BLOCKED; no budget: BUDGET_EXHAUSTED); the live
run's recorded angle stage replayed under today's rules (stops NEEDS_REPAIR); topic coverage on the live
run's real facts (the drift caught); coverage repair search and stop before drafting; beats that skip a
core question; a failed rubric with no budget to repair, and one still failing after repair (both
NEEDS_REPAIR); `run` ending before the fact gate; a gate with budget-cut checks (not locked); the figure check
on sentences, table rows and eight near misses; the credit preflight (below cap, key limit, resumed run,
unreadable, replay).

## Acceptance run

See `examples/pipeline_runs/how_cash_payers_fund_card_rewards/README.md`.
