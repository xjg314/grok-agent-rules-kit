# grok-agent-rules-kit

A small command-line harness that keeps multi-step AI agent work **planned, verifiable and resumable** with two plain Markdown files: PLAN.md and STATE.md.

Long agent tasks tend to drift: steps get skipped, "done" is declared without checking, and after an interruption nobody knows where things stopped. This kit gives coding agents (for example Grok Build or Grok Bot) and the people supervising them a shared, human-readable structure:

1. **Task card** - goal, allowed sources, deliverables, constraints, deadline and time budget.
2. **Milestones** - each with a deliverable and an *executable* verification method.
3. **State file** - completed, current, next, blockers, decisions and approval gates, so a task can be resumed without redoing verified work.
4. **Approval gates** - irreversible or externally visible actions (publish, send, delete, overwrite, change settings) are marked in the plan and tracked in the state file until approved.

- Zero runtime dependencies: Python standard library only
- Python 3.10+
- Works on ordinary Markdown; no special syntax or database
- Text and JSON output for humans, CI and agents

## Installation

~~~bash
git clone https://github.com/<your-account>/grok-agent-rules-kit.git
cd grok-agent-rules-kit
pip install .
~~~

Or run it from a checkout without installing:

~~~bash
PYTHONPATH=src python3 -m grok_agent_rules_kit --help
~~~

## Commands

### init - create templates

~~~bash
grok-agent-rules init ./my-task --title "My task"
~~~

Creates PLAN.md and STATE.md with placeholders. If either file already exists, init refuses to overwrite it and exits with code 1.

### validate - check structure and consistency

~~~bash
grok-agent-rules validate examples/demo_workspace
~~~

~~~text
PASS: examples/demo_workspace (0 error(s), 0 warning(s))
~~~

Add --json for machine-readable output, and --strict to treat warnings as failures.

### status - summarize progress

~~~bash
grok-agent-rules status examples/demo_workspace
grok-agent-rules status examples/demo_workspace --json
~~~

~~~text
Workspace: examples/demo_workspace
Validation: PASS (0 error(s), 0 warning(s))

Milestones:
  M1: (highest risk first): Collect commits  (verify: re-run)
  M2: Group and draft notes  (verify: inspect)
  M3: Reconcile counts  (verify: reconcile)
  M4: (requires approval): Publish release notes  (verify: screenshot)  [approval gate]

Completed: M1 collected 42 commits into commits.json; M2 drafted release_notes.md
Current:   M3 - reconciling grouped entries against commits.json
Next:      M4 - publish release notes (waiting for approval before publishing)
Blockers:  none

Approval gates:
  [pending] M4 publish release notes: pending
~~~

Exit codes: validate returns 0 on pass and 1 on failure; init returns 1 if it would overwrite; status returns 1 only if the workspace or its files are missing. Usage errors return 2.

## File format

### PLAN.md

~~~markdown
# PLAN - Release notes generator

## 0. Task card

- Goal: ...
- Sources (read only these): ...
- Deliverables: ...
- Constraints: ...

## 1. Milestones

### M1 (highest risk first): Collect commits

- Deliverable: commits.json
- Verification (re-run): run the extraction again and compare the commit count

### M2 (requires approval): Publish

- Deliverable: published page
- Verification (screenshot): capture the page and compare title and version
~~~

Milestones are headings that start with an id such as M1, M2. A milestone that contains "requires approval" (or "needs approval" / "approval required") is treated as an approval gate.

### STATE.md

~~~markdown
# STATE - Release notes generator

- Completed: M1 ...
- Current: M2 - ...
- Next: ...
- Blockers: none
- Decisions:
  - 2026-03-02: ...
- Approval gates:
  - M2 publish: pending
~~~

Each field is a bullet "- Key: value"; indented lines below a field belong to it. "## Key" headings also work. Gate status is read from words such as pending, waiting, awaiting (pending) or approved, granted (approved).

## What validate checks

| Check | Level |
|---|---|
| PLAN.md and STATE.md exist | error |
| PLAN.md has a "Task card" section and a "Milestones" section | error |
| At least one milestone heading (M1, M2, ...) exists; ids are unique | error |
| Every milestone has a verification line | error |
| The verification line names a method: re-run, inspect, reconcile or screenshot | error |
| STATE.md has Completed, Current, Next, Blockers, Decisions and Approval gates | error |
| Every milestone marked as requiring approval has an entry under Approval gates | error |
| Every approval gate refers to a milestone that exists in PLAN.md | error |
| If the state says it is waiting for approval, some approval gate is pending | error |
| Task card lists Goal, Sources, Deliverables and Constraints | warning |
| Milestone still contains template placeholders such as <short name> | warning |
| Approval gate status is unclear (neither pending nor approved) | warning |
| Current step is at a milestone with a pending gate but does not say it is waiting | warning |
| Completed / Current / Next mention a milestone id that is not in PLAN.md | warning |

## Suggested workflow

1. grok-agent-rules init ./task and fill in the plan before starting work.
2. Do the highest-risk milestone first, verify it with the stated method, then update STATE.md.
3. Before an approval gate, record it as pending and state that the task is waiting for approval.
4. After an interruption, read STATE.md and grok-agent-rules status ./task to resume at the recorded next step.
5. Run grok-agent-rules validate ./task before reporting completion.

## Project layout

~~~text
grok-agent-rules-kit/
├── src/grok_agent_rules_kit/
│   ├── __init__.py
│   ├── __main__.py       # python -m grok_agent_rules_kit
│   ├── cli.py            # init / validate / status
│   ├── parser.py         # Markdown parsing and validation rules
│   └── templates.py      # PLAN.md and STATE.md templates
├── examples/
│   └── demo_workspace/   # PLAN.md + STATE.md that pass validation
├── tests/
├── pyproject.toml
├── LICENSE
└── README.md
~~~

## Development

~~~bash
pip install -e ".[dev]"
PYTHONPATH=src python3 -m pytest -v
~~~

## Limitations

- The parser expects English field names and the Markdown conventions described above.
- Validation checks structure and consistency, not whether the recorded work was actually done.

## License

MIT. See [LICENSE](LICENSE).
