"""Command-line interface: init, validate, status."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import __version__
from .parser import PLAN_FILE, STATE_FILE, validate_workspace
from .templates import render_plan, render_state


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-agent-rules",
        description="Initialize, validate and summarize PLAN.md / STATE.md files for multi-step agent tasks.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="create PLAN.md and STATE.md templates in a directory")
    p_init.add_argument("directory", help="workspace directory (created if missing)")
    p_init.add_argument("--title", help="project title (default: directory name)")

    p_val = sub.add_parser("validate", help="check PLAN.md and STATE.md structure and approval-gate consistency")
    p_val.add_argument("directory", nargs="?", default=".", help="workspace directory (default: current)")
    p_val.add_argument("--json", action="store_true", help="print the full result as JSON")
    p_val.add_argument("--strict", action="store_true", help="treat warnings as failures")

    p_status = sub.add_parser("status", help="summarize milestones, progress and approval gates")
    p_status.add_argument("directory", nargs="?", default=".", help="workspace directory (default: current)")
    p_status.add_argument("--json", action="store_true", help="print the status as JSON")
    return parser


def cmd_init(args: argparse.Namespace) -> int:
    directory = Path(args.directory)
    existing = [name for name in (PLAN_FILE, STATE_FILE) if (directory / name).exists()]
    if existing:
        print(
            f"error: refusing to overwrite existing {', '.join(existing)} in {directory}",
            file=sys.stderr,
        )
        return 1
    try:
        directory.mkdir(parents=True, exist_ok=True)
        title = args.title or directory.resolve().name
        with (directory / PLAN_FILE).open("x", encoding="utf-8") as fh:
            fh.write(render_plan(title))
        with (directory / STATE_FILE).open("x", encoding="utf-8") as fh:
            fh.write(render_state(title))
    except OSError as exc:
        print(f"error: cannot initialize {directory}: {exc.strerror}", file=sys.stderr)
        return 1
    print(f"created {directory / PLAN_FILE}")
    print(f"created {directory / STATE_FILE}")
    print("fill in the <placeholders>, then run: grok-agent-rules validate " + str(directory))
    return 0


def _print_issues(result: dict) -> None:
    for issue in result["issues"]:
        print(f"  [{issue['level']}] {issue['file']}: {issue['message']}")


def cmd_validate(args: argparse.Namespace) -> int:
    result = validate_workspace(args.directory)
    failed = (not result["ok"]) or (args.strict and result["warnings"] > 0)
    if args.json:
        result = dict(result, strict=args.strict, passed=not failed)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        verdict = "FAIL" if failed else "PASS"
        print(f"{verdict}: {result['workspace']} ({result['errors']} error(s), {result['warnings']} warning(s))")
        _print_issues(result)
    return 1 if failed else 0


def status_document(result: dict) -> dict:
    state = result["state"]
    return {
        "workspace": result["workspace"],
        "valid": result["ok"],
        "errors": result["errors"],
        "warnings": result["warnings"],
        "milestones": result["milestones"],
        "completed": state["completed"],
        "current": state["current"],
        "next": state["next"],
        "blockers": state["blockers"],
        "decisions": state["decisions"],
        "approval_gates": result["approval_gates"],
    }


def _join(values: list[str]) -> str:
    values = [v for v in values if v]
    return "; ".join(values) if values else "-"


def cmd_status(args: argparse.Namespace) -> int:
    result = validate_workspace(args.directory)
    missing = any(i["message"] in ("file not found", "workspace directory not found") for i in result["issues"])
    doc = status_document(result)
    if args.json:
        print(json.dumps(doc, indent=2, ensure_ascii=False))
        return 1 if missing else 0

    print(f"Workspace: {doc['workspace']}")
    print(f"Validation: {'PASS' if doc['valid'] else 'FAIL'} ({doc['errors']} error(s), {doc['warnings']} warning(s))")
    print()
    print("Milestones:")
    if not doc["milestones"]:
        print("  (none found)")
    for ms in doc["milestones"]:
        methods = ", ".join(ms["methods"]) or "no method"
        gate = "  [approval gate]" if ms["requires_approval"] else ""
        label = re.sub(rf"^{ms['id']}\s*", "", ms["title"], flags=re.IGNORECASE).strip().lstrip(":").strip() or ms["title"]
        print(f"  {ms['id']}: {label}  (verify: {methods}){gate}")
    print()
    print(f"Completed: {_join(doc['completed'])}")
    print(f"Current:   {_join(doc['current'])}")
    print(f"Next:      {_join(doc['next'])}")
    print(f"Blockers:  {_join(doc['blockers'])}")
    print()
    print("Approval gates:")
    if not doc["approval_gates"]:
        print("  (none)")
    for gate in doc["approval_gates"]:
        print(f"  [{gate['status']}] {gate['text']}")
    if doc["decisions"]:
        print()
        print("Decisions:")
        for d in doc["decisions"]:
            print(f"  - {d}")
    if not doc["valid"]:
        print()
        print("Issues:")
        _print_issues(result)
    return 1 if missing else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init":
        return cmd_init(args)
    if args.command == "validate":
        return cmd_validate(args)
    if args.command == "status":
        return cmd_status(args)
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
