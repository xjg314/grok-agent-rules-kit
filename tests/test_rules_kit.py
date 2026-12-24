import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from grok_agent_rules_kit import cli
from grok_agent_rules_kit.parser import (
    detect_methods,
    parse_fields,
    split_sections,
    validate_workspace,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo_workspace"


@pytest.fixture
def workspace(tmp_path):
    target = tmp_path / "ws"
    shutil.copytree(DEMO, target)
    return target


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def messages(result, level=None):
    return [i["message"] for i in result["issues"] if level is None or i["level"] == level]


# ----- parser units ------------------------------------------------------- #

def test_split_sections_ignores_headings_in_code():
    fence = chr(96) * 3
    text = "# A\ntext\n" + fence + "\n# not a heading\n" + fence + "\n## B\n"
    titles = [s.title for s in split_sections(text)]
    assert titles == ["A", "B"]


def test_detect_methods():
    assert detect_methods("Verification (re-run): pytest") == ["re-run"]
    assert set(detect_methods("inspect and reconcile")) == {"inspect", "reconcile"}
    assert detect_methods("look at it") == []


def test_parse_fields_with_continuation():
    fields = parse_fields("# STATE\n\n- Current: M2\n- Decisions:\n  - a\n  - b\n- Approval gates:\n  - M3 x: pending\n")
    assert fields["current"] == ["M2"]
    assert fields["decisions"] == ["a", "b"]
    assert fields["approval gates"] == ["M3 x: pending"]


# ----- validate: valid ---------------------------------------------------- #

def test_demo_workspace_valid():
    result = validate_workspace(DEMO)
    assert result["ok"], result["issues"]
    assert result["errors"] == 0 and result["warnings"] == 0
    assert [m["id"] for m in result["milestones"]] == ["M1", "M2", "M3", "M4"]
    assert result["milestones"][3]["requires_approval"] is True
    assert result["approval_gates"][0]["status"] == "pending"


def test_validate_cli_demo(capsys):
    assert cli.main(["validate", str(DEMO)]) == 0
    assert capsys.readouterr().out.startswith("PASS: ")


def test_validate_cli_json(capsys):
    assert cli.main(["validate", str(DEMO), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True and doc["passed"] is True
    assert len(doc["milestones"]) == 4


# ----- validate: malformed ------------------------------------------------ #

def test_missing_directory(tmp_path, capsys):
    assert cli.main(["validate", str(tmp_path / "nope")]) == 1
    assert "workspace directory not found" in capsys.readouterr().out


def test_missing_files(tmp_path, capsys):
    assert cli.main(["validate", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "PLAN.md: file not found" in out and "STATE.md: file not found" in out


def test_missing_task_card(workspace):
    edit(workspace / "PLAN.md", "## 0. Task card", "## 0. Overview")
    result = validate_workspace(workspace)
    assert not result["ok"]
    assert "missing 'Task card' section" in messages(result, "error")


def test_milestone_without_verification(workspace):
    edit(workspace / "PLAN.md", "- Verification (inspect): open release_notes.md and check that every commit hash from commits.json appears once\n", "")
    result = validate_workspace(workspace)
    assert "M2: no verification step" in messages(result, "error")


def test_verification_without_method(workspace):
    edit(workspace / "PLAN.md", "Verification (reconcile): totals of grouped entries", "Verification: make sure totals of grouped entries")
    result = validate_workspace(workspace)
    assert any(m.startswith("M3: verification does not name an executable method") for m in messages(result, "error"))


def test_duplicate_milestone(workspace):
    edit(workspace / "PLAN.md", "### M3: Reconcile counts", "### M2: Reconcile counts")
    result = validate_workspace(workspace)
    assert "M2: duplicate milestone id" in messages(result, "error")


def test_state_missing_field(workspace):
    edit(workspace / "STATE.md", "- Blockers: none\n", "")
    result = validate_workspace(workspace)
    assert "missing 'Blockers' field" in messages(result, "error")


def test_approval_gate_missing_for_gated_milestone(workspace):
    edit(workspace / "STATE.md", "  - M4 publish release notes: pending\n", "")
    result = validate_workspace(workspace)
    assert any("M4 requires approval" in m for m in messages(result, "error"))


def test_gate_refers_to_unknown_milestone(workspace):
    edit(workspace / "STATE.md", "  - M4 publish release notes: pending", "  - M4 publish release notes: pending\n  - M9 unknown: pending")
    result = validate_workspace(workspace)
    assert any("approval gate refers to M9" in m for m in messages(result, "error"))


def test_waiting_without_pending_gate(workspace):
    edit(workspace / "STATE.md", "- Current: M3 - reconciling grouped entries against commits.json", "- Current: waiting for approval")
    edit(workspace / "STATE.md", "  - M4 publish release notes: pending", "  - M4 publish release notes: approved")
    result = validate_workspace(workspace)
    assert any("no approval gate is pending" in m for m in messages(result, "error"))


def test_current_at_pending_gate_without_waiting_note(workspace):
    edit(workspace / "STATE.md", "- Current: M3 - reconciling grouped entries against commits.json", "- Current: M4 - publishing")
    result = validate_workspace(workspace)
    assert result["ok"]
    assert any("does not say it is waiting for approval" in m for m in messages(result, "warning"))


def test_strict_mode_fails_on_warning(workspace, capsys):
    edit(workspace / "STATE.md", "- Current: M3 - reconciling grouped entries against commits.json", "- Current: M4 - publishing")
    assert cli.main(["validate", str(workspace)]) == 0
    assert cli.main(["validate", str(workspace), "--strict"]) == 1


def test_task_card_missing_entry_is_warning(workspace):
    edit(workspace / "PLAN.md", "- Constraints: read-only access to git history; publishing the notes requires approval.\n", "")
    result = validate_workspace(workspace)
    assert result["ok"]
    assert "task card has no 'Constraints' entry" in messages(result, "warning")


# ----- init --------------------------------------------------------------- #

def test_init_creates_templates(tmp_path, capsys):
    target = tmp_path / "new"
    assert cli.main(["init", str(target), "--title", "Demo project"]) == 0
    plan = (target / "PLAN.md").read_text(encoding="utf-8")
    state = (target / "STATE.md").read_text(encoding="utf-8")
    assert plan.startswith("# PLAN - Demo project")
    assert "Task card" in plan and "Milestones" in plan
    assert state.startswith("# STATE - Demo project")
    for field in ["Completed:", "Current:", "Next:", "Blockers:", "Decisions:", "Approval gates:"]:
        assert field in state
    result = validate_workspace(target)
    assert result["ok"]
    assert result["warnings"] == 3  # unfilled milestone placeholders


def test_init_default_title(tmp_path):
    target = tmp_path / "my-task"
    assert cli.main(["init", str(target)]) == 0
    assert "# PLAN - my-task" in (target / "PLAN.md").read_text(encoding="utf-8")


def test_init_refuses_overwrite(tmp_path, capsys):
    target = tmp_path / "new"
    assert cli.main(["init", str(target)]) == 0
    before = (target / "PLAN.md").read_text(encoding="utf-8")
    (target / "PLAN.md").write_text(before + "\ncustom edit\n", encoding="utf-8")
    assert cli.main(["init", str(target)]) == 1
    assert "refusing to overwrite" in capsys.readouterr().err
    assert (target / "PLAN.md").read_text(encoding="utf-8").endswith("custom edit\n")


def test_init_refuses_when_only_state_exists(tmp_path):
    target = tmp_path / "partial"
    target.mkdir()
    (target / "STATE.md").write_text("# STATE\n", encoding="utf-8")
    assert cli.main(["init", str(target)]) == 1
    assert not (target / "PLAN.md").exists()


# ----- status ------------------------------------------------------------- #

def test_status_text(capsys):
    assert cli.main(["status", str(DEMO)]) == 0
    out = capsys.readouterr().out
    assert "Validation: PASS" in out
    assert "M1: (highest risk first): Collect commits" in out
    assert "[approval gate]" in out
    assert "Current:   M3" in out
    assert "[pending] M4 publish release notes: pending" in out


def test_status_json(capsys):
    assert cli.main(["status", str(DEMO), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["valid"] is True
    assert doc["current"][0].startswith("M3")
    assert doc["approval_gates"][0]["milestone"] == "M4"
    assert len(doc["decisions"]) == 2


def test_status_reports_invalid_workspace(workspace, capsys):
    edit(workspace / "STATE.md", "- Next:", "- Upcoming:")
    assert cli.main(["status", str(workspace)]) == 0
    out = capsys.readouterr().out
    assert "Validation: FAIL" in out
    assert "missing 'Next' field" in out


def test_status_missing_files(tmp_path):
    assert cli.main(["status", str(tmp_path)]) == 1


def test_no_command_is_usage_error():
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2


def test_module_entrypoint():
    proc = subprocess.run(
        [sys.executable, "-m", "grok_agent_rules_kit", "validate", str(DEMO)],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("PASS")
