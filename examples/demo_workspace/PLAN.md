# PLAN - Release notes generator

## 0. Task card

- Goal: generate a Markdown release notes file from the git history of a sample project.
- Sources (read only these): the local sample repository under examples/ and its CHANGELOG draft.
- Deliverables: release_notes.md and a short summary printed to the terminal.
- Constraints: read-only access to git history; publishing the notes requires approval.
- Deadline: none
- Time budget: 45 minutes
- Reporting: after every milestone

## 1. Milestones

### M1 (highest risk first): Collect commits

- Deliverable: commits.json with one entry per commit since the last tag
- Verification (re-run): run the extraction command again and confirm the commit count is identical

### M2: Group and draft notes

- Deliverable: release_notes.md grouped into Features, Fixes and Other
- Verification (inspect): open release_notes.md and check that every commit hash from commits.json appears once

### M3: Reconcile counts

- Deliverable: a reconciliation line in the summary output
- Verification (reconcile): totals of grouped entries must equal the number of commits in commits.json

### M4 (requires approval): Publish release notes

- Deliverable: release notes published to the project page after approval
- Verification (screenshot): capture the published page and confirm the title and version match release_notes.md

## 2. Verification methods

- re-run, inspect, reconcile, screenshot
