"""Parse and validate PLAN.md and STATE.md files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

PLAN_FILE = "PLAN.md"
STATE_FILE = "STATE.md"
FENCE_MARKERS = ("~~~", chr(96) * 3)

VERIFICATION_METHODS = {
    "re-run": ("re-run", "rerun", "re run"),
    "inspect": ("inspect", "inspection", "open the file", "open file"),
    "reconcile": ("reconcile", "reconciliation", "cross-check"),
    "screenshot": ("screenshot", "screen shot", "screen capture"),
}

TASK_CARD_FIELDS = ("goal", "sources", "deliverables", "constraints")

STATE_FIELDS = ("completed", "current", "next", "blockers", "decisions", "approval gates")

APPROVAL_WORDS = ("requires approval", "needs approval", "approval required")
PENDING_WORDS = ("pending", "waiting", "awaiting", "not approved")
APPROVED_WORDS = ("approved", "granted")
WAITING_WORDS = ("waiting for approval", "awaiting approval", "pending approval", "waiting approval")

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_MILESTONE_RE = re.compile(r"^(M\d+)\b", re.IGNORECASE)
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\*\*)?([A-Za-z][A-Za-z \-/]*?)(?:\*\*)?\s*:\s*(.*)$")
_PLACEHOLDER_RE = re.compile(r"<[^<>\n]{2,}>")


@dataclass
class Issue:
    level: str  # "error" or "warning"
    file: str
    message: str

    def to_dict(self) -> dict:
        return {"level": self.level, "file": self.file, "message": self.message}


@dataclass
class Milestone:
    id: str
    title: str
    body: str
    requires_approval: bool = False
    methods: list[str] = field(default_factory=list)


@dataclass
class Section:
    level: int
    title: str
    lines: list[str] = field(default_factory=list)


def _is_fence(line: str) -> bool:
    return line.strip().startswith(FENCE_MARKERS)


def split_sections(text: str) -> list[Section]:
    sections: list[Section] = []
    in_code = False
    for line in text.splitlines():
        if _is_fence(line):
            in_code = not in_code
            if sections:
                sections[-1].lines.append(line)
            continue
        match = None if in_code else _HEADING_RE.match(line)
        if match:
            sections.append(Section(len(match.group(1)), match.group(2)))
        elif sections:
            sections[-1].lines.append(line)
    return sections


def _find_section(sections: list[Section], *keywords: str) -> Section | None:
    for sec in sections:
        title = sec.title.lower()
        if any(k in title for k in keywords):
            return sec
    return None


def _section_text(sections: list[Section], sec: Section) -> str:
    """Text of a section including its nested subsections."""
    idx = sections.index(sec)
    parts = list(sec.lines)
    for sub in sections[idx + 1 :]:
        if sub.level <= sec.level:
            break
        parts.append(sub.title)
        parts.extend(sub.lines)
    return "\n".join(parts)


def detect_methods(text: str) -> list[str]:
    lowered = text.lower()
    return [m for m, aliases in VERIFICATION_METHODS.items() if any(a in lowered for a in aliases)]


def parse_milestones(sections: list[Section]) -> list[Milestone]:
    milestones: list[Milestone] = []
    for sec in sections:
        m = _MILESTONE_RE.match(sec.title)
        if not m:
            continue
        body = _section_text(sections, sec)
        full = (sec.title + "\n" + body).lower()
        milestones.append(
            Milestone(
                id=m.group(1).upper(),
                title=sec.title,
                body=body,
                requires_approval=any(w in full for w in APPROVAL_WORDS),
                methods=detect_methods(body),
            )
        )
    return milestones


def parse_fields(text: str) -> dict[str, list[str]]:
    """Collect 'Key: value' bullets (and '## Key' headings), attaching continuation lines."""
    fields: dict[str, list[str]] = {}
    current: str | None = None
    in_code = False
    for line in text.splitlines():
        if _is_fence(line):
            in_code = not in_code
            continue
        if in_code:
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            current = None
            title = heading.group(2).strip().lower()
            for name in STATE_FIELDS:
                if title == name:
                    current = name
                    fields.setdefault(name, [])
            continue
        m = _BULLET_RE.match(line)
        if m:
            key = m.group(1).strip().lower()
            if key in STATE_FIELDS:
                current = key
                fields.setdefault(key, [])
                if m.group(2).strip():
                    fields[key].append(m.group(2).strip())
                continue
        if current and line.strip() and line[:1] in (" ", "\t"):
            fields[current].append(line.strip().lstrip("-*+ ").strip())
    return fields


def _field_text(fields: dict[str, list[str]], name: str) -> str:
    return "\n".join(fields.get(name, []))


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #

def validate_plan(text: str) -> tuple[list[Issue], list[Milestone]]:
    issues: list[Issue] = []
    sections = split_sections(text)
    if not sections:
        issues.append(Issue("error", PLAN_FILE, "no Markdown headings found"))
        return issues, []

    card = _find_section(sections, "task card")
    if card is None:
        issues.append(Issue("error", PLAN_FILE, "missing 'Task card' section"))
    else:
        card_text = _section_text(sections, card).lower()
        for fname in TASK_CARD_FIELDS:
            if not re.search(rf"\b{fname}\b[^\n:]*:", card_text):
                issues.append(Issue("warning", PLAN_FILE, f"task card has no '{fname.capitalize()}' entry"))

    if _find_section(sections, "milestone") is None:
        issues.append(Issue("error", PLAN_FILE, "missing 'Milestones' section"))
    milestones = parse_milestones(sections)
    if not milestones:
        issues.append(Issue("error", PLAN_FILE, "no milestones found (expected headings like '### M1: ...')"))

    seen: set[str] = set()
    for ms in milestones:
        if ms.id in seen:
            issues.append(Issue("error", PLAN_FILE, f"{ms.id}: duplicate milestone id"))
        seen.add(ms.id)
        verification_lines = [
            ln for ln in ms.body.splitlines() if "verif" in ln.lower() or "acceptance" in ln.lower()
        ]
        if not verification_lines:
            issues.append(Issue("error", PLAN_FILE, f"{ms.id}: no verification step"))
        elif not detect_methods("\n".join(verification_lines)):
            issues.append(
                Issue(
                    "error",
                    PLAN_FILE,
                    f"{ms.id}: verification does not name an executable method "
                    "(re-run / inspect / reconcile / screenshot)",
                )
            )
        if _PLACEHOLDER_RE.search(ms.body):
            issues.append(Issue("warning", PLAN_FILE, f"{ms.id}: still contains template placeholders"))
    return issues, milestones


def _gate_status(line: str) -> str:
    low = line.lower()
    if any(w in low for w in PENDING_WORDS):
        return "pending"
    if any(w in low for w in APPROVED_WORDS):
        return "approved"
    return "unknown"


def parse_gates(fields: dict[str, list[str]]) -> list[dict]:
    gates = []
    for line in fields.get("approval gates", []):
        if not line or line.lower().rstrip(".") in ("none", "-", "n/a"):
            continue
        m = re.search(r"\b(M\d+)\b", line, flags=re.IGNORECASE)
        gates.append(
            {
                "milestone": m.group(1).upper() if m else None,
                "text": line,
                "status": _gate_status(line),
            }
        )
    return gates


def validate_state(text: str) -> tuple[list[Issue], dict[str, list[str]], list[dict]]:
    issues: list[Issue] = []
    fields = parse_fields(text)
    for name in STATE_FIELDS:
        if name not in fields:
            issues.append(Issue("error", STATE_FILE, f"missing '{name.capitalize()}' field"))
    gates = parse_gates(fields)
    for gate in gates:
        if gate["status"] == "unknown":
            issues.append(
                Issue("warning", STATE_FILE, f"approval gate status unclear: '{gate['text']}' (use pending/approved)")
            )
    return issues, fields, gates


def check_consistency(milestones: list[Milestone], fields: dict[str, list[str]], gates: list[dict]) -> list[Issue]:
    issues: list[Issue] = []
    ids = {ms.id for ms in milestones}
    gate_by_ms = {g["milestone"]: g for g in gates if g["milestone"]}

    for ms in milestones:
        if ms.requires_approval and ms.id not in gate_by_ms:
            issues.append(
                Issue("error", STATE_FILE, f"{ms.id} requires approval in PLAN.md but has no entry under 'Approval gates'")
            )
    for gate in gates:
        if gate["milestone"] and ids and gate["milestone"] not in ids:
            issues.append(
                Issue("error", STATE_FILE, f"approval gate refers to {gate['milestone']}, which is not a milestone in PLAN.md")
            )

    current = _field_text(fields, "current").lower()
    blockers = _field_text(fields, "blockers").lower()
    pending = [g for g in gates if g["status"] == "pending"]
    says_waiting = any(w in current or w in blockers for w in WAITING_WORDS)
    if says_waiting and not pending:
        issues.append(Issue("error", STATE_FILE, "state says it is waiting for approval, but no approval gate is pending"))
    for g in pending:
        if g["milestone"] and g["milestone"].lower() in current and not says_waiting:
            issues.append(
                Issue(
                    "warning",
                    STATE_FILE,
                    f"current step is at {g['milestone']} whose approval gate is pending, "
                    "but the state does not say it is waiting for approval",
                )
            )
    for name in ("current", "next", "completed"):
        for mid in re.findall(r"\bM\d+\b", _field_text(fields, name), flags=re.IGNORECASE):
            if ids and mid.upper() not in ids:
                issues.append(
                    Issue("warning", STATE_FILE, f"'{name.capitalize()}' refers to {mid.upper()}, which is not in PLAN.md")
                )
    return issues


def validate_workspace(directory: str | Path) -> dict:
    directory = Path(directory)
    issues: list[Issue] = []
    milestones: list[Milestone] = []
    fields: dict[str, list[str]] = {}
    gates: list[dict] = []

    if not directory.is_dir():
        issues.append(Issue("error", str(directory), "workspace directory not found"))
    else:
        plan_path = directory / PLAN_FILE
        state_path = directory / STATE_FILE
        plan_ok = plan_path.is_file()
        state_ok = state_path.is_file()
        if not plan_ok:
            issues.append(Issue("error", PLAN_FILE, "file not found"))
        else:
            plan_issues, milestones = validate_plan(plan_path.read_text(encoding="utf-8"))
            issues.extend(plan_issues)
        if not state_ok:
            issues.append(Issue("error", STATE_FILE, "file not found"))
        else:
            state_issues, fields, gates = validate_state(state_path.read_text(encoding="utf-8"))
            issues.extend(state_issues)
        if plan_ok and state_ok:
            issues.extend(check_consistency(milestones, fields, gates))

    errors = sum(1 for i in issues if i.level == "error")
    warnings = sum(1 for i in issues if i.level == "warning")
    return {
        "workspace": str(directory),
        "ok": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "issues": [i.to_dict() for i in issues],
        "milestones": [
            {"id": m.id, "title": m.title, "requires_approval": m.requires_approval, "methods": m.methods}
            for m in milestones
        ],
        "state": {name: fields.get(name, []) for name in STATE_FIELDS},
        "approval_gates": gates,
    }
