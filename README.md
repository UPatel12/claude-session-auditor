# Session Auditor

A minimal governance/observability layer for [Claude Code](https://claude.com/claude-code), built entirely on
native `PreToolUse` / `PostToolUse` hooks — no proxy, no gateway, no dependencies. It logs every tool call Claude
makes, then reconstructs a human-readable "what did this agent actually do?" report after the fact.

This is a small-scale version of the execution-time governance pattern that products like Runlayer implement at
enterprise scale via a gateway layer: intercept every tool/action, log it, and make it auditable. Here it's done
locally with two hook scripts and a report generator.

## How it works

Claude Code lets you register scripts that run automatically at specific points in its execution — a "hook" is
just a program the harness launches and pipes JSON to on stdin, then waits for it to exit. It is not something
Claude decides to run; it's enforced by the harness itself, unconditionally.

- **`hooks/pre_tool_use.py`** runs right before every tool call. It receives the tool name and its arguments,
  stamps the current time, and appends one JSON line to `logs/events.jsonl`.
- **`hooks/post_tool_use.py`** runs right after every tool call finishes. It receives the tool's result, stamps
  the time again, and appends its own JSON line.
- **`session_auditor/report.py`** reads the whole log and reconstructs full call records — matching each "pre"
  event to its "post" event, computing duration, and rendering a markdown report.

### Why correlation happens in the report, not in the hooks

Claude Code does not provide a unique ID linking a `PreToolUse` event to its matching `PostToolUse` event, and
each hook invocation is a fresh, independent process with no shared memory. Rather than have the two hook
processes try to coordinate with each other (fragile, and adds latency to every tool call, since hooks run
synchronously and block real execution), each hook just appends one self-contained log line and exits
immediately. All the matching logic lives in `report.py`, run later, offline, by you.

The matching algorithm: process events in timestamp order, and for each `(session_id, tool_name)` pair maintain
a FIFO queue of calls that have started but not yet finished. A "post" event closes out the oldest open call for
that same session and tool. This correctly handles interleaved calls (e.g. two different tools running back to
back before either finishes) and degrades safely if a hook crashes mid-call (shows as "no result recorded") or a
stray result shows up with no matching start (shown as "orphaned result").

## Setup

1. Make sure both hook scripts are executable: `chmod +x hooks/*.py`
2. `.claude/settings.json` is already configured to register both hooks with `matcher: "*"` (every tool call).
3. Start a new `claude` session in this directory — hooks are read at session start, so an already-running
   session won't pick up changes to `settings.json`.
4. Use Claude normally. Every tool call gets logged to `logs/events.jsonl` automatically.

## Usage

```
python3 session_auditor/report.py                    # most recent session, printed to stdout
python3 session_auditor/report.py --session <id>      # a specific session
python3 session_auditor/report.py --all               # every session in the log
python3 session_auditor/report.py --out report.md     # write to a file instead
```

## Running this across all your projects

By default, hooks are registered per-project via `.claude/settings.json`, so they only fire in this directory.
To have this audit every Claude Code session on your machine:

1. Copy the `hooks` block from this project's `.claude/settings.json` into `~/.claude/settings.json`.
2. Use **absolute** paths for `command` (e.g. `/Users/you/path/to/hooks/pre_tool_use.py`) rather than relative
   ones, since relative-path expansion is tied to a specific project's directory.
3. Set the `SESSION_AUDITOR_LOG` environment variable to a central path (e.g.
   `~/.claude/session-auditor/logs/events.jsonl`) so all your sessions log to one place instead of each hook
   trying to write next to its own script.

## Known limitations

- Duration includes a small amount of Python interpreter startup overhead on each side (roughly 10-50ms) — fine
  for human-readable timing, not sub-100ms precision.
- No file locking on the log append. A genuine race between two truly concurrent hook writes could in theory
  garble a single line; the loader skips unparseable lines safely rather than crashing.

## The pitch

"I built an audit trail using Claude Code's `PreToolUse` and `PostToolUse` hooks — the same execution-time
governance pattern Runlayer implements at enterprise scale via a gateway layer, just applied locally with native
hooks instead of a proxy."
