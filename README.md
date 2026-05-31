# Skill Library — Cross-Game Progression Agent

A Skill Library that lets a progression bot reuse learned skills across different
games. Each skill is modelled as an **extended finite-state machine (EFSM)** — a
small, inspectable procedure with explicit states and transitions — and skills are
organised by a **Discovery → Matching → Composition (DMC)** paradigm.

This repository is the code artifact accompanying the Technical Design Document
(`MM_SkillLibrary.docx` / PDF). It demonstrates the design on two real RPGs,
**The Elder Scrolls V: Skyrim** and **Kingdom Come: Deliverance (KCD)**.

---

## What it does

- **`skill_library.py`** — the library and the matcher.
  - `SKILL_DB`: twelve skills (four behaviours × three variants) as data — each an
    EFSM of states + transitions, with variables and provenance.
  - `rank_skills(task, context, skill_db)`: scores every skill against a game's
    manual on two terms — *fit* (how much of the skill's own procedure vocabulary
    the manual describes) and *intent* (task-to-goal similarity) — and returns a
    ranked list. No hard gate, so the full ranking stays visible.
  - The manuals are read from PDF (the two game handbooks), so the matcher works on
    the real document text, not a hard-coded string.
  - Running the file prints the Discovery → Matching → Composition result per game.

- **`executor.py`** — a simulated execution runtime.
  - Steps a chosen skill's EFSM against a scripted mock environment (a stand-in for
    the game's `step/observe` API; this is a **simulation**, not a live game).
  - Runs the composite task *"raid the bandit camp"* end-to-end in both games,
    demonstrating cross-game transfer, recovery from a dropped event, and learning
    (success/attempt counts updating).
  - Includes **counter-examples**: one failure per behaviour, showing that an
    ill-fitted skill reaches a fail state cleanly rather than crashing.

- **`Manual_Skyrim.pdf`, `Manual_KCD.pdf`** — synthetic game handbooks (our own
  wording, grounded in the public game wikis) used as the matcher's input.

---

## Requirements

- Python 3.11 or 3.12
- [`pypdf`](https://pypi.org/project/pypdf/) — the only dependency, used to read the
  manual PDFs.

```bash
pip install pypdf
```

---

## How to run

Place the two PDFs alongside the scripts (or keep them one folder up — the loader
searches the configured path, the script folder, and the parent folder).

```bash
python skill_library.py     # Discovery + Matching + Composition, per game
python executor.py          # runs both composites end-to-end + the failure cases
```

### Manual paths

`skill_library.py` is configured with absolute paths in `MANUAL_FILES`:

```python
MANUAL_FILES = {
    "Skyrim": r"...\Manual_Skyrim.pdf",
    "KCD":    r"...\Manual_KCD.pdf",
}
```

If the PDFs are not at that path, the loader automatically falls back to the same
folder as the script, the parent folder, the current directory, or the directory
named in the `MANAMIND_DIR` environment variable. Edit `MANUAL_FILES` to match your
own location if needed.

---

## Expected output

`python skill_library.py` selects, per game:

| Behaviour | Skyrim | Kingdom Come |
|-----------|--------|--------------|
| Trade   | **Shop** (0.20)         | **Haggle** (0.36)      |
| Combat  | **LockOn** (0.62)       | **HitAndFlee** (0.52)  |
| Quest   | **MarkerFollow** (0.66) | **Investigate** (0.45) |
| Stealth | **SneakPick** (0.53)    | **SneakPick** (0.44)   |

`SneakPick` is selected in both games — the transferable skill. The other five
fallback variants (Barter, Ranged, Fetch, Pickpocket, Distract) match neither manual
strongly and are left unused, demonstrating that discovery rejects as well as accepts.

`python executor.py` runs the composite in both games (both succeed, with agent state
threaded across the four steps), then runs four failure cases that each reach a fail
state cleanly.

---

## Design (summary)

- A **skill** is a procedure modelled as an EFSM. A **variant** is a different
  procedure for the same goal (e.g. Skyrim's fixed-price *Shop* vs KCD's *Haggle*).
- **Discovery** filters the pool to what a game affords; **Matching** (`rank_skills`)
  ranks the survivors; **Composition** sequences the winners into a task plan.
- **Execution** steps the chosen skill against the environment; the same generic
  executor runs every skill. Learning is the running success/attempt statistic.

For the full rationale, formal model, per-skill specifications, and evaluation suite,
see the Technical Design Document.

## References

- Mahmood, I. (2013). *A Verification Framework for Component-Based Modeling and
  Simulation* ("Putting the pieces together"). PhD thesis, KTH Royal Institute of
  Technology.
- Mahmood, I., Kausar, T., Sarjoughian, H. S., Malik, A. W., & Riaz, N. (2019).
  *An Integrated Modeling, Simulation and Analysis Framework for Engineering Complex
  Systems.* IEEE Access, 7, 67497–67514.
