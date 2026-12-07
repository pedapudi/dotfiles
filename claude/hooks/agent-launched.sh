#!/bin/bash
# PostToolUse on Agent: when a delegated agent starts, put supervision in front of the model at the moment it matters.
# The purpose: the model watches the agent's evidence itself instead of relying on rules handed to the agent.
cat >/dev/null
cat <<'J'
{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"You just delegated work. Supervising it is your job: arrange to see its evidence as it appears (a Monitor on its output files or logs), look at that evidence at each update before reporting status, and step in when it has stopped converging, not on a clock or a try count. If the brief handed it thresholds instead of the goal and your concern, send a correction."}}
J
