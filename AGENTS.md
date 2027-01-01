# AGENTS.md

## Project purpose
Build a local-first tabletop assistant, semi-automated by default, for Call of Cthulhu 7th edition and D&D 5e (2014 and 2024 rules).

## Local rules sources
- Read `house_rules.md` at the repository root before changing rules, character creation, investigation, NPC behavior, or AI adjudication.
- Core reference: `coc7th rules and templates/COC7th核心规则书v1.2.1.pdf`.
- Character fields and template formulas: `coc7th rules and templates/COC七版规则空白卡.xlsx`.
- `house_rules.md` and the rulebook stay on the owner's computer and are not in the repository. Tests must pass without them.
- Conflict priority: explicit campaign human ruling, house rules, campaign module rules, core rulebook, other supplements, then AI inference.
- D&D numbers follow the SRD 5.1 and 5.2.1 only (CC BY 4.0, attribution in `dnd/rules.py` and README). Nothing from other D&D books.
- Use original concise explanations and tested deterministic logic; do not copy long rulebook passages or silently turn pending house-rule questions into implemented rules.

## Primary goals
- one human Keeper and 1-4 investigators, on one computer or the same Wi-Fi
- playable from start to ending without AI
- deterministic rules engine
- secret isolation
- original scenarios, bundled or written in the editor
- continuity across turns, scenes, restarts and follow-up cases
- an optional local model that drafts for the Keeper to review: narration, an NPC's reply, ideas for a stuck table
- an automatic table the host can switch on: the local model as Keeper or DM, in empty seats, or both
- an optional line into one QQ group per campaign (off by default): the official bot, or a OneBot program on the same computer

## Non-negotiable rules
1. Never let LLM outputs override deterministic rules.
2. Never leak private investigator secrets across views.
3. All important generated outputs must be structured JSON first.
4. Prompts must live in files, not hidden inline strings unless trivial.
5. Domain logic must stay inside the domain layer.
6. Every rule-engine change must include tests.
7. Every secret-scoping change must include tests.
8. Core clues must not be permanently missable from a single failed roll.
9. High-risk AI outputs must always require explicit human approval. In Call of Cthulhu the automatic table never decides combat, chases, serious wounds or madness: it stops and waits. In D&D the program itself, not the model, plays the foes and the AI's heroes in a fight.
10. Low-risk actions may use simplified review flow, but cannot directly mutate authoritative history before finalization.
11. Human-edited approved outputs should be the default source for future behavior conditioning.

## Engineering style
- Python 3.12
- Type hints required
- Prefer explicit schemas
- Small functions
- Clear module boundaries
- Pure functions where possible
- Repository pattern for data access
- Replaceable model backends
- Log all important state transitions

## Architecture rules
- rules_engine = deterministic truth
- application layer = orchestration
- retrieval layer = grounding
- LLM layer = narrative and suggestions
- `domain/secrets.py` = per-user scoped visibility

## Where things live
- `src/coc_runner/domain/`: rules and saved state. No web, database or AI code here.
- `src/coc_runner/dnd/`: D&D rules, one table's steps (`play.py`), who sees what (`view.py`) and its service. Its pages are in `api/dnd/`. The two games share join codes, live updates, saves and the players' entrance.
- `src/coc_runner/application/`: one table's workflow (`session_service.py`) and the words it answers with (`session_messages.py`).
- `src/coc_runner/api/`: pages as server-rendered HTML. `routes/web_app.py` wires them, each `web_*.py` is one panel, `static/` holds the only CSS and scripts.
- `src/coc_runner/infrastructure/`: SQLite.
- `src/coc_runner/launcher*.py`: the desktop window that starts the local server.
- `src/coc_runner/prompts/`: prompts for the optional local model.
- `docs/development.md` has the commands. `docs/writing-scenarios.md` is for people who write scenarios.

## Tests every change needs
- a rule: a deterministic test with fixed dice
- who may see something: a test that reads the other players' pages
- a saved record: older saves must still open. Check what a record did, never how its sentence is worded.
- a page: the words and the form fields a person needs, not the markup around them

## Output expectations for AI agents
When implementing:
- explain assumptions briefly
- write files directly
- keep TODOs explicit
- do not handwave missing code
- add tests with each domain change
- prefer working minimal code over grand abstractions

## Additional mandatory rules

### Human review gate
1. No AI-generated state-changing action is authoritative until reviewed by the human operator.
2. Store both draft and final versions.
3. Only the human-approved final version updates:
   - session history
   - character behavior memory
   - campaign state
   - clue ownership
   - future action tendencies
4. When a human edits an AI action, future AI behavior should condition on the edited version, not the discarded draft.
5. Support full manual override at any point.

### The automatic table (the one exception to the gate)
1. Off by default. Only the host turns it on, per table and per seat, and can stop it or take any seat back at any time.
2. While it is on, what the model writes is published without review. That is the only thing the switch allows.
3. The model picks from options the program lists (which roll, which clue, where to go) and writes sentences. Dice, thresholds, clue ownership and endings stay deterministic and use the same operations people use.
4. A seat played by the model is shown only what that investigator's own page shows.
5. Sentences that repeat what the audience does not know yet are removed before publishing.
6. No answer from the model stops the table. It never loops on a failing model.
7. D&D fights are run by `dnd/tactics.py` through the same rules engine people use. The model only puts a finished round into words.

### Group chats
1. Off by default, and only the host's own page can connect one. Nothing leaves the computer before that.
2. A message in the group becomes the same request the player's page would send. It gets no rights the page does not have.
3. What one investigator alone may know goes to that player alone, and only after the player has confirmed who they are.
4. The bot's key is never shown again, never logged, and never part of a backup.
5. A OneBot program is only reached on this computer.

### Chinese-first execution
1. Default user-facing language is Simplified Chinese.
2. All user-visible prompts, responses, action suggestions, and KP narration should support Chinese output by default.
3. Internal code, filenames, and schemas may remain English.
4. Do not hardcode English-only UX copy.
5. Add language fields to relevant schemas where user-visible content is generated.
