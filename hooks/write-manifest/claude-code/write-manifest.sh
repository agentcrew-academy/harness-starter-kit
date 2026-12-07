#!/bin/bash
# write-manifest.sh
#
# This one is ground truth for a question that comes up constantly in a
# multi-session workflow: "which files did *this* conversation actually
# touch?" It writes two records every time the AI writes or edits a file:
#
#   1. write-manifests/<session-id>.list  -- every file path this session's
#      Write/Edit/MultiEdit tools touched
#   2. edit-logs/<session-id>.jsonl       -- for Edit/MultiEdit, the exact
#      old_string/new_string pairs; for Write, a marker that the whole file
#      was rewritten
#
# Why this exists: when you run more than one Claude Code session against
# the same repo at once, or resume a session after a break, "what did I
# change" and "what changed while I wasn't looking" get mixed up. A file
# already dirty before this session touched it might be someone else's
# in-progress work, not yours to stage. The write-manifest tells a later
# checkpoint/closure step exactly which paths this session is responsible
# for, and the edit log lets it reconstruct *only this session's edits* on
# top of HEAD for a file another session also modified -- see the neighboring
# stage-own-edits.sh script, which replays this log instead of staging (and
# silently overwriting) the whole file.
#
# Silent by design: no stdout, zero context cost. Fails open (missing
# session_id or file_path just means "nothing to log," not an error).
#
# Privacy: logs are 0600, records older than WRITE_MANIFEST_KEEP_DAYS (14)
# are deleted, and edits whose text looks like a credential are logged as a
# content-free "write" marker instead of the raw old/new strings.

INPUT=$(cat)
SID=$(printf '%s' "$INPUT" | jq -r '.session_id // ""')
FP=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // .tool_input.notebook_path // ""')
TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // ""')
[ -z "$SID" ] && exit 0
[ -z "$FP" ] && exit 0

case "$SID" in */*|*..*) exit 0 ;; esac

umask 077
STATE="$HOME/.claude/state"
mkdir -p "$STATE/write-manifests" "$STATE/edit-logs"
LIST="$STATE/write-manifests/$SID.list"
LOG="$STATE/edit-logs/$SID.jsonl"

# Retention: edit logs hold real file content, so they must not pile up
# forever. Drop other sessions' records untouched for KEEP days (default 14;
# override with WRITE_MANIFEST_KEEP_DAYS). The current session's files are
# written right below, so they are always fresh.
KEEP="${WRITE_MANIFEST_KEEP_DAYS:-14}"
case "$KEEP" in ''|*[!0-9]*) KEEP=14 ;; esac
find "$STATE/edit-logs" "$STATE/write-manifests" -type f \( -name '*.jsonl' -o -name '*.list' \) \
  -mtime +"$KEEP" -delete 2>/dev/null

grep -qxF -- "$FP" "$LIST" 2>/dev/null || printf '%s\n' "$FP" >> "$LIST"

# Masking: if an edit's old/new text looks like it carries a credential, do
# not copy the text into the log. Record it as a whole-file write instead;
# stage-own-edits.sh already treats "write" as "hold for a human", so replay
# stays safe and the secret never lands in ~/.claude/state.
SECRET_RE='(sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(api[_-]?key|secret|token|passw(or)?d)["'"'"' ]*[:=] *["'"'"']?[A-Za-z0-9_+/=-]{16,})'

case "$TOOL" in
  Edit)
    printf '%s' "$INPUT" | jq -c --arg re "$SECRET_RE" '
      if ((.tool_input.old_string // "") + "\n" + (.tool_input.new_string // "") | test($re; "i"))
      then {f: .tool_input.file_path, op: "write", redacted: true}
      else {f: .tool_input.file_path, op: "edit",
        old: .tool_input.old_string, new: .tool_input.new_string,
        all: (.tool_input.replace_all // false)} end' >> "$LOG"
    ;;
  MultiEdit)
    printf '%s' "$INPUT" | jq -c --arg re "$SECRET_RE" '.tool_input.file_path as $f | .tool_input.edits[]? |
      if ((.old_string // "") + "\n" + (.new_string // "") | test($re; "i"))
      then {f: $f, op: "write", redacted: true}
      else {f: $f, op: "edit", old: .old_string, new: .new_string, all: (.replace_all // false)} end' >> "$LOG"
    ;;
  Write|NotebookEdit)
    printf '%s' "$INPUT" | jq -c '{f: (.tool_input.file_path // .tool_input.notebook_path), op: "write"}' >> "$LOG"
    ;;
esac
exit 0
