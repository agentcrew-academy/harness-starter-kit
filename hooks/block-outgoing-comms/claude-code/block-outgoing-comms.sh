#!/bin/bash
# Purpose: stop before any MCP tool that sends something out (email, chat, social posts)
#   and make the user confirm the draft first: draft -> show -> confirm -> send.
# Event: PreToolUse. Which tools it stops is decided by the matcher in the plugin
#   registration (send / reply / forward / broadcast / publish / schedule / push in the
#   tool name); this script itself names no tools and asks for any tool it receives.
# Decision: ask (permissionDecision "ask" raises a confirmation prompt, even in auto mode).
# Requires: jq. Without jq it still asks, with a generic reason (fail closed).

if ! command -v jq >/dev/null 2>&1; then
  # No jq: still ask (fail closed). A silent pass would let the message go out unseen.
  printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"Outgoing message (jq is missing, so the tool name is not shown). Check the draft before allowing it to send."}}'
  exit 0
fi
INPUT=$(cat)
TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // ""' 2>/dev/null)

jq -n \
  --arg tool "$TOOL" \
  '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: ("Outgoing message: " + $tool + ". Check the draft (recipient, wording, attachments) before allowing it to send.")
    }
  }'

exit 0
