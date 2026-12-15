# Documentation index

Read in this order when picking the work back up.

**Entry points after the Dec 15 pause:** [RESUME.md](RESUME.md) (ROG restart), [PLANNING_RESUME.md](PLANNING_RESUME.md) (planning), [PLAN.md](PLAN.md), [PLANNING_LOG.md](PLANNING_LOG.md), [SUGGESTIONS.md](SUGGESTIONS.md), [specs/learned_combat.md](specs/learned_combat.md), and [EXPERIMENTS.md](EXPERIMENTS.md) (closed experiments and where their data is).

**1. Where we are**
- [STATUS.md](STATUS.md): current state, machines (ROG, Mac, OSC), results flow, experiment log, efficiency table.
- [AUDIT.md](AUDIT.md): latest pre-training audit report (appears when `simulator/audit.py` first runs).

**2. What we plan**
- [PLAN.md](PLAN.md): roadmap v8 to app, v9 plan, summit sprint, seed ladder, cadence rules 1-11, idea queue.
- [PRINCIPLES.md](PRINCIPLES.md): human decision principles, each mapped to a feature, a check and a stage.
- [BACKLOG.md](BACKLOG.md): low-priority work done between ROG results.
- [SUGGESTIONS.md](SUGGESTIONS.md): Henry's suggestions and how each was handled.

**3. Why we decided it**
- [PLANNING_LOG.md](PLANNING_LOG.md): dated research and decisions, graded later.
- [RESEARCH.md](RESEARCH.md): first survey of other Slay the Spire AIs and papers.

**4. Designs**
- [PRO_DATA.md](PRO_DATA.md): pro-play dataset from Spire Codex.
- [ARCHIVE.md](ARCHIVE.md): what the learners need from the play archive.
- [MAC_WORKER.md](MAC_WORKER.md): the MacBook as a second training worker.
- [RESEARCH_MODELS.md](RESEARCH_MODELS.md), [RESEARCH_SPIRENET.md](RESEARCH_SPIRENET.md): model research and the SpireNet distillation notes.
- [specs/](specs/): ready-to-build specs (macro heads, audit).
- [data/](data/): reference data used by scripts; `data/experiments/` holds experiment outputs (see EXPERIMENTS.md).
- [archive/](archive/): superseded reports and plans, kept for history.

Rules: one document per subject; dated entries go in the logs, current truth goes in PLAN and STATUS;
a document that is replaced is marked at its top rather than deleted.
