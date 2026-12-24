"""Templates for PLAN.md and STATE.md.

The templates follow a small, explicit execution discipline for multi-step
agent tasks: write a task card, split work into milestones, give every
milestone an executable verification method, keep a resumable state file, and
stop for approval before irreversible or externally visible actions.
"""

from __future__ import annotations

PLAN_TEMPLATE = """# PLAN - {title}

## 0. Task card

- Goal: <what "done" looks like, in one or two sentences>
- Sources (read only these): <files, folders, accounts, time ranges>
- Deliverables: <files or outputs to produce>
- Constraints: <limits, things that must not be touched>
- Deadline: <date or "none">
- Time budget: <maximum total duration>
- Reporting: <after every milestone / every N minutes>

## 1. Milestones

### M1 (highest risk first): <short name>

- Deliverable: <what this step produces>
- Verification (inspect): <open the file / output and list what must be true>

### M2: <short name>

- Deliverable: <what this step produces>
- Verification (re-run): <command to run again and the expected result>

### M3 (requires approval): <publish / send / delete ...>

- Deliverable: <what this step produces after approval>
- Verification (screenshot): <what the captured evidence must show>

## 2. Verification methods

Every milestone must name one of these methods:

- re-run: run the command or test again and compare the result
- inspect: open the produced file or output and check it against a checklist
- reconcile: compare totals, counts or checksums between two sources
- screenshot: capture the key screen and compare it with the expected state
"""

STATE_TEMPLATE = """# STATE - {title}

- Completed: none yet (plan created)
- Current: M1 - <what is being done now>
- Next: M2 - <what comes after the current step>
- Blockers: none
- Decisions:
  - <date>: <small reversible decision and why>
- Approval gates:
  - M3 <action needing approval>: pending
"""


def render_plan(title: str) -> str:
    return PLAN_TEMPLATE.format(title=title)


def render_state(title: str) -> str:
    return STATE_TEMPLATE.format(title=title)
