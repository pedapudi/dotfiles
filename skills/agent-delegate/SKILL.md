---
name: agent-delegate
description: Delegate a task to another command-line coding agent and bring the result back. Works from any agent. Covers Claude Code (`claude`), OpenAI Codex (`codex`) and Google Gemini Neon (`agy`), with quota checks before, during and after, isolated work, a self-contained brief, background launch, follow-ups, and result checks before anything is merged or pushed. Use only when the user asks for another agent by name, for example "delegate this to codex", "have neon review it", "run it with agy" or "ask claude to do it". Do not use it on your own initiative, or for your own built-in subagents.
---

# Delegating to another agent

You may be Claude, Codex, Gemini or another agent. Read "you" as the agent doing the delegating. Use your own tools for background jobs and alerts; this file names none of them. The agent you launch sees only its brief and the files it can read. Treat its result as unreviewed work.

**If you were launched by another agent, do not delegate further** unless your brief says to. `launch.py` refuses in that case (exit 75).

The scripts sit next to this file. Commands below use:

```sh
S=~/.agents/skills/agent-delegate/scripts
```

## Check and watch quota

Quota left when this skill loaded. If you see a command here and not numbers, run it yourself:

!`~/.agents/skills/agent-delegate/scripts/quota.py --min 10 2>&1 || true`

It makes no model calls. It covers Claude, Codex and Neon; name one or more to narrow it, such as `$S/quota.py neon`.

1. **Launch only through `launch.py`.** It checks quota, refuses to start below 10% of any window or when quota is unreadable (exit 73), logs quota during the run, and prints it before and after. Never lower `--min` or go around it unless the user says so. On a refusal, tell the user the number and reset time, and wait for their choice.
   - Add `--also <agent>` for any other agent whose quota the work uses, including your own.
2. **Start a live watch.** `launch.py` only logs. Right after a launch, run `$S/quota.py <agents> --watch --min 10` with whatever you have that reports new output lines as they appear. If you have nothing like that, rerun `$S/quota.py` every few minutes. Stop the watch when the work ends. Below 10%, launch nothing more, let running jobs finish, and tell the user. Stop a running job only if the user says so.
3. **Report the cost** from the before and after numbers. They can lag, and other work on the same account moves them too.

Windows seen on 2026-12-02: Neon has a **5-hour window** and a weekly one, shared by all Gemini models. Codex and Claude showed weekly windows; the checker prints any others that appear. Plan large Neon batches around the 5-hour reset. Never spend a Codex rate-limit reset credit, buy credits or change plans unless the user asks.

Your own sandbox may block this: the checker and the launched agent need network access and their own login files. If a read fails, say so; do not loosen your sandbox to get around it.

## 1. Isolate the work

Give the agent its own git worktree and branch in every repository it will change, so it cannot disturb the user's checkout or other agents.

```sh
git -C <repo> worktree add <worktree-path> -b <branch> <base>
```

Follow the repository's own rules for worktree locations and branch names (`AGENTS.md`, `CLAUDE.md`). Keep build output in a directory that belongs to the task.

## 2. Write the brief to a file

Put the brief in a file in a scratch directory. The agent has none of the conversation, so the brief must stand alone.

A brief passes on judgment, not only criteria. An agent without context treats every number and check in its brief as a fixed requirement, and designs to it. So give the purpose and the reasons, and say how firm each constraint is. A guess written as a limit becomes a limit downstream.

- **Rules first:** the project's hard rules, with the destructive-command rules in bold at the top. Read `AGENTS.md` or `CLAUDE.md` and memory, and copy the rules that apply. Typical entries: how to delete files, no assistant attribution lines in commits, no pushing, no merging into shared branches, and no access to hardware or services that only the coordinator may use.
- **Purpose:** what the work is for and why, in the user's own words where you have them. The agent should be able to make a sensible call on something the brief did not foresee.
- **Constraints with their reasons:** for each value or limit, say where it comes from (physics, a datasheet, the user, or a working guess) and how sure it is. Mark guesses as guesses. Tell the agent that a constraint without a firm basis may be relaxed when it gets in the way, as long as it reports which one and why.
- **Goal:** what "done" means, with the checks that show it. Checks confirm the result; they are not the purpose.
- **Stages and concerns:** deliver the answer to the user's actual question first, in its cheapest form (a render, a sketch, a number), before expensive completion work. Tell the agent what you are worried about and why (for example, a step that has failed before), rather than a threshold to obey, and let it judge. Watching is your job, not a rule's.
- **Locations:** a table of repositories, worktree paths, branches and base commits.
- **Reading list:** the files to read first, by path, without restating their content.
- **Order:** the order of work, with focused commits so a later rebase stays manageable.
- **Constraints:** builds, test commands, directories to use, writing style for docs and commit messages, and work that other agents are doing on the same files.
- **Final report:** ask for it to be written as the final message, under a word limit, with commit IDs, a table of what changed, the checks run and their results, the remaining work with file paths, and exact commands for the user or coordinator.

## 3. Launch it in the background

Check `--version` and `--help` for the agent first. Run the launch as a background job that tells you when it ends; a bare shell `&` may not. Set `D` to a scratch directory for this task. Confirm once that it started, then wait without polling. Tell the user it is running, with the branches and the full path of the report.

### Claude

```sh
cd <throwaway-copy-or-worktree> && $S/launch.py claude --log "$D/quota.log" -- claude -p \
  --permission-mode acceptEdits --output-format json < "$D/brief.md" > "$D/out.json" 2> "$D/err.txt"; echo "claude exit $?"
```

- **Permissions:** `acceptEdits` covers file edits. Other tools the task needs, such as shell commands, go in `--allowedTools`. Do not skip permissions (`--dangerously-skip-permissions`, `bypassPermissions`) unless the user asks for it for Claude.
- **Model:** the default, unless the user asks; then `--model` and `--effort`.
- **Follow-ups:** the same command with `--resume <session_id>`, from the JSON output.
- **Result:** check that `is_error` is false, `result` is not empty, and `permission_denials` is empty.

### Codex

Checked on `codex-cli` 0.164.0, and the launch command again on 0.173.0. The model and effort come from `~/.codex/config.toml`; override them only when the user asks, with `-m <model>` or `-c model_reasoning_effort="<level>"`.

```sh
D=<scratchpad>/codex-<task>
$S/launch.py codex --log "$D/quota.log" -- codex exec \
  -C <primary-worktree> \
  --add-dir <second-worktree> \
  --add-dir <shared-build-or-cache-dir> \
  --add-dir <main-repo>/.git \
  -s workspace-write \
  --color never \
  -o "$D/report.md" \
  - < "$D/brief.md" > "$D/codex.log" 2>&1
echo "codex exit $?"
```

- **`-s workspace-write`:** Codex can write only the `-C` directory, the `--add-dir` directories and temporary directories. Add every directory it must write to, including the main repository's `.git` directory when it works in a linked worktree, because the worktree's git metadata lives there.
- **Network:** network access in this sandbox is normally off. If the task needs it, enable it with `-c sandbox_workspace_write.network_access=true`, and only when the user's request allows it.
- **Bypassing the sandbox:** never pass `--dangerously-bypass-approvals-and-sandbox` unless the user asks for it by name.
- **Confirming the start:** check once that the log begins with the Codex banner and the brief. The banner lists the working directory, model, sandbox and session id. Then wait for the background-task notification. Do not poll the log or sleep in a loop.

**Follow-ups.** The log header shows `session id: <id>`. To continue with the same context, run this as a background job too.

`codex exec resume` takes no `-C`, `-s` or `--add-dir`. Change into the worktree first, and set the sandbox through config keys. Then check that the new log's banner shows the same sandbox as the first run.

```sh
cd <primary-worktree> && $S/launch.py codex --log "$D/quota.log" -- codex exec resume <session-id> \
  -c sandbox_mode='"workspace-write"' \
  -c 'sandbox_workspace_write.writable_roots=["<second-worktree>","<shared-dir>","<main-repo>/.git"]' \
  -o "$D/report-2.md" - < "$D/followup.md" > "$D/codex-2.log" 2>&1
```

`codex exec resume --last` resumes the most recent session, which is unsafe when several Codex runs exist.

### Gemini Neon through `agy`

A trivial prompt at `low` effort used up to about 1% of the 5-hour window. Launch a first big job alone when its cost is unknown, or watch parallel jobs closely.

```sh
cd <throwaway-copy-or-worktree> && $S/launch.py neon --log "$D/quota.log" -- agy -p "Read BRIEF.md and carry it out fully. Finish every step before replying." \
  --model gemini-4-neon-high --dangerously-skip-permissions \
  --output-format json --print-timeout 60m > "$D/out.json" 2> "$D/err.txt"; echo "agy exit $?"
```

The model name includes the effort: `gemini-4-neon-low`, `-medium`, `-high`, `-xhigh`.

- **Permissions:** the user asked on 2026-12-02 for agy's most permissive mode, `--dangerously-skip-permissions`. Nothing then stops it changing files or running commands, so always run it in a throwaway copy or its own worktree, and put the destructive-command rules at the top of the brief.
- **Without that flag:** print mode refused shell commands and writes outside the folder, then returned an empty response with exit 0.
- **`--mode plan`** stops to wait for approval, so it does not suit print mode. **`--mode auto`** was unavailable here because AppArmor blocks user namespaces. Do not change that system setting.
- **Follow-ups:** the same launch command with `--conversation <conversation_id>` added, with the id from the JSON output. Avoid `--continue` when several runs exist.

Exit 0 and `"status":"SUCCESS"` do not prove that work happened. Check that `response` is not empty, that `denied_actions` is absent, and that the report file exists. Ask for the report in a file, and check `git status` in the real repository for stray changes. Then follow section 4.

While it runs, look at the agent's own progress evidence (logs, intermediate results) at each update before reporting status, and step in when it has stopped converging.

## 4. Check the result before using it

1. **Read the report:** read `report.md`. Agents sometimes write the full report to another file and links to it from the final message, so read any file it links to.
2. **Check both branches:** in every worktree, check `git log --oneline <base>..HEAD` and `git status --short`.
3. **Fix a stale index if needed:**
   - The sandbox can block writes to the git index while commits still succeed. Then `git status` shows staged or modified paths even though the commits hold the work.
   - Only when the report says all work is committed, and the files on disk match `HEAD`, run `git -C <worktree> read-tree HEAD`. Then confirm that `git status --short` is empty.
   - If that is not the case, ask the user before touching the index.
4. **Check attribution:** confirm the commits carry no attribution lines the project forbids. Use the project's pre-push hook or a grep over `git log --format=%B`.
5. **Review:** review or test the change at the level the project requires. The agent's own check results are evidence, but not a review. Also look for constraints the agent added or tightened on its own, such as extra margins, new limits or narrower scopes. Keep only the ones with a stated reason.
6. **Relay the result:** tell the user what changed, what passed, what failed or was not run, and what is left. Merge or push only under the project's normal rules. A push to a shared branch or another repository needs the user's approval.
