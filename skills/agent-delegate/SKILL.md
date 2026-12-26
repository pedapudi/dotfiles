---
name: agent-delegate
description: Delegate work to Claude Code (claude), Codex (codex) or Gemini Neon or Helium (agy) when the user asks for that agent by name. Covers the brief, permissions, quota, launch, follow-up and independent review. Excludes built-in subagents and unsolicited delegation.
---

# Delegate a task to a command-line agent

Use the agent the user requested. A delegated agent may delegate further only
if its brief explicitly allows it. The launcher rejects nested launches by
default (exit 75).

## Brief the agent

Write a self-contained brief in the task's scratch directory. Include the
user's question, relevant project instructions, scope of access, hazards and
what evidence the user needs. Highlight restrictions on destructive actions,
private data and shared resources. Explain which constraints are firm and why.

- For discovery, give the observations and uncertainties. Leave room for
  competing explanations and designs.
- For independent review, give the revision, scope and requirements. Ask the
  reviewer to reach their own conclusions and cite the evidence.
- For implementation, describe the required behavior, interfaces, file
  ownership, tests and who will integrate the changes.

Point to relevant sources and evidence by path. Share immutable artifacts
when the tasks need the same bytes. Independent reproduction may require
separate builds or observations.

## Choose the workspace and permissions

Follow the repository's checkout and branch rules. Give each writer its own
worktree and branch in each repository it changes. Keep concurrent writers
out of each other's outputs. A read-only reviewer can use `git show` and
`git diff` at fixed revisions. Use a separate checkout for `agy`.

A worktree separates edits. Process permissions determine what else an agent
can reach. Grant only access the task needs and the user has authorized here.
Use read-only access for reviews. Check the installed command's help for
permission and model options. Keep the configured model and effort unless
the user specifies them. Report blocked access. Never carry a permission
exception from another task or host into a launch or resume.

## Launch and supervise

Set `S` to the absolute path of the `scripts` directory beside this file and
`D` to the task's private scratch directory. Run from the assigned checkout.
Use `launch.py` for every launch and resume. Add `--also AGENT` before `--`
for each other account in use, including your own when applicable.

The launcher checks quota before starting, watches it during the job and
reports it again at exit. It refuses to start below 10% in any window or on
an unreadable result (exit 73). Report the reading and reset time or error.
Wait for the user's decision. Only the user can authorize a lower minimum,
a reset credit, a purchase or a plan change.

Run the appropriate command as a background job with completion notification.
These examples assume a readable `$D/brief.md`. For Gemini set `AGENT` to
`neon` or `helium` and choose the matching `MODEL` from `agy models`.
When the user names a Claude model, add `--model claude-opus-5-6` (Opus 5.6)
or `--model claude-sonnet-5-6` (Sonnet 5.6) after `claude -p`.

```sh
"$S/launch.py" claude --log "$D/quota.log" -- claude -p \
  --output-format json < "$D/brief.md" > "$D/out.json" 2> "$D/err.txt"
```

```sh
"$S/launch.py" codex --log "$D/quota.log" -- codex exec -s read-only \
  -o "$D/report.md" - < "$D/brief.md" > "$D/codex.log" 2>&1
```

For a read-only Neon or Helium review, run from the root of the assigned
checkout. Put the relevant paths in a short, non-sensitive brief. Print
mode cannot ask for shell approval, so use the built-in file reader and
search. Scope the read grant to this checkout for this invocation. Include
the brief in the prompt so the agent needs no access to the scratch directory.

```sh
review=$(python3 -c 'import json, os
print(json.dumps({"permissions": {
    "allow": ["read_file(" + os.getcwd() + ")"],
    "deny": ["write_file(*)", "command(*)"]}}))') || exit 1
"$S/launch.py" "$AGENT" --also codex --log "$D/quota.log" -- agy \
  --model "$MODEL" --settings "$review" --output-format json \
  -p "Your checkout is $(pwd -P). Read files directly with the native file reader and search. Do not use the terminal, including for directory listings. $(cat "$D/brief.md")" \
  > "$D/out.json" 2> "$D/err.txt" || exit $?
```

Adjust `--also` for the accounts in use. On resume, rebuild the session
settings from the assigned checkout. For a review of a specific revision,
ask for a source location and verify it against that revision. A blocked
command can produce exit zero and an empty response. Check the JSON before
accepting the report.

```sh
python3 - "$D/out.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    result = json.load(f)
if result.get("denied_actions"):
    sys.exit(f"Review permission denial: {result['denied_actions']}")
if result.get("status") != "SUCCESS" or not (result.get("response") or "").strip():
    sys.exit("No usable review. Check err.txt and the assigned checkout.")
PY
```

For authorized edits, Claude supports `--permission-mode acceptEdits` and
Codex supports `-s workspace-write`. A linked checkout may need separate
permission for Git metadata. Check the actual working directory, permissions
and session ID at startup. Tell the user where the job and report are.

Monitor `quota.log` for alerts. If live log notifications are unavailable,
check `"$S/quota.py" AGENT` periodically. Below the limit, start no further
jobs and notify the user. Let running jobs finish unless the user requests
a stop. Check progress against the agent's evidence before each update.

For follow-ups use the same checkout, fresh output paths and the specific
session ID. Claude takes `--resume ID`, Codex uses `codex exec resume ID`
and `agy` takes `--conversation ID`. Check resume permissions separately.
The most recent session may belong to a different task.

## Verify the handoff

Read the report and inspect the actual result. Check the exit status,
permission denials and missing outputs even when the CLI reports success.
In each checkout, review the commits since the agreed base, `git status
--short`, `git diff --cached` and `git diff`. Inspect untracked files.
A file can match HEAD while the index holds a unique edit. Preserve the
index and working files until ownership and intent are clear.

Review the changes independently, including project attribution rules.
Check what the evidence establishes and arrange required integration.
Report the revision, findings, checks, gaps and before/after quota readings.
Account activity and reporting delays can affect the readings. Merge only
as authorized. Pushing to a shared branch or another repository requires
the user's approval.
