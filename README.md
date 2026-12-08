# tmux-claude-usage

Claude account usage and running Claude Code agents in your tmux status bar.

```
󰚩 5h 64% ↻1h09m · 7d 16% · today $185.71 ·  1/20
```

| Segment  | Meaning | Source |
|----------|---------|--------|
| `5h 64% ↻1h09m` | Share of the 5-hour session limit used, and time until it resets | claude.ai OAuth usage endpoint (the one `/usage` shows) |
| `7d 16%` | Share of the weekly limit used | same |
| `today $185.71` | API-list-price equivalent of today's Claude Code usage (not what a subscription bills) | local transcripts in `~/.claude/projects` |
| ` 1/20` | Claude Code sessions working right now / running in total | `~/.claude/sessions` |

## Requirements

- tmux 3.0+
- python3 (standard library only)
- Claude Code logged in with a claude.ai account for the plan segment

## Install

With [tpm](https://github.com/tmux-plugins/tpm):

```tmux
set -g @plugin '<you>/tmux-claude-usage'
set -ag status-right ' #{claude_usage}'
```

Or from a local checkout, after the line that runs tpm:

```tmux
set -ag status-right ' #{claude_usage}'
run-shell ~/path/to/tmux-claude-usage/claude-usage.tmux
```

The plugin replaces `#{claude_usage}` in `status-left` / `status-right`, so it must run after those options are set.

### catppuccin/tmux

A ready-made status module is included. After catppuccin has loaded:

```tmux
source ~/path/to/tmux-claude-usage/catppuccin/claude_usage.conf
set -agF status-right "#{E:@catppuccin_status_claude_usage}"
run-shell ~/path/to/tmux-claude-usage/claude-usage.tmux
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `@claude-usage-segments` | `plan,cost,agents` | Which segments to show, in order |
| `@claude-usage-plan-interval` | `120` | Seconds between calls to the usage endpoint |
| `@claude-usage-show-reset` | `on` | Show the 5-hour reset countdown |
| `@claude-usage-agents-icon` | `` | Icon before the agent count |

## How it works

- **Plan:** reads the access token from `~/.claude/.credentials.json` and calls the usage endpoint at most once per interval, caching the answer in `~/.cache/tmux-claude-usage/`. The token is sent from Python, so it never appears in a process list. The plugin **never refreshes the token** — rotating it would log Claude Code out — so when the token has expired the plan segment is hidden until Claude Code renews it. The endpoint is undocumented and may change.
- **Cost:** scans transcripts modified today, deduplicates repeated usage lines per message, and prices tokens per model (input, output, 5m/1h cache writes, cache reads; fast mode doubled). Only new bytes are read on each refresh. Prices live in `PRICES` in `scripts/claude_usage.py`.
- **Agents:** counts live sessions (pid still running) in `~/.claude/sessions/*.json`, one per session name; a session counts as working when its status is `busy`.

## License

MIT
