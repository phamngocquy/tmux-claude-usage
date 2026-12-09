# tmux-claude-usage

[![CI](https://github.com/phamngocquy/tmux-claude-usage/actions/workflows/ci.yml/badge.svg)](https://github.com/phamngocquy/tmux-claude-usage/actions/workflows/ci.yml)

Claude account usage and running Claude Code agents in your tmux status bar.

![tmux-claude-usage with catppuccin](assets/claude_usage.png)

*With the catppuccin module: the purple segment between weather and date.*

```
[pie] 5h 65% 1h04m  7d 62%  [running] 1/20
```

Only the 5-hour usage and the working-agent count are drawn at full brightness. The reset countdown, the 7-day usage and the session total are dimmed. The 7-day usage stays hidden below 50% and lights up in the warn or critical colour once it crosses a threshold.

Click the segment to open a popup with the full picture: both limits with their reset times, today's API-equivalent cost, and every open session with whether it is working. Press `q` to close it.

![Details popup](assets/claude_usage_popup.png)

Icons are Nerd Font glyphs, so this page names them in brackets; your terminal shows the real icons, as in the screenshot.

| Segment | Meaning | Source |
|---------|---------|--------|
| `5h 65% 1h04m` | Share of the 5-hour session limit used, and time until it resets. The pie icon (`nf-md-circle_slice_1`–`8`) fills in eighths as usage grows | claude.ai OAuth usage endpoint (what `/usage` shows) |
| `7d 62%` | Share of the weekly limit used, shown from 50% (see `@claude-usage-7d-min`) | same |
| `1/20` | Claude Code sessions working right now / running in total. The icon is a running figure while any agent works and a sleep icon when none do | `~/.claude/sessions` |
| `$187.43` | *Off by default.* Today's Claude Code usage priced at API list rates — not what a subscription bills. Turn it on with `set -g @claude-usage-segments 'plan,cost,agents'` | local transcripts in `~/.claude/projects` |

## Requirements

- tmux 3.0+ (3.4+ for the click popup)
- python3, tested on 3.12 (standard library only)
- Claude Code logged in with a claude.ai account (for the 5h/7d segment)
- A [Nerd Font](https://www.nerdfonts.com/) for the default icons, or set your own (see [Options](#options))

## Install

### With tpm

```tmux
set -g @plugin 'phamngocquy/tmux-claude-usage'
```

Press `prefix` + `I` to install.

### Manually

```sh
git clone https://github.com/phamngocquy/tmux-claude-usage ~/.tmux/plugins/tmux-claude-usage
```

Then add this as the **last** line of `~/.tmux.conf`:

```tmux
run-shell ~/.tmux/plugins/tmux-claude-usage/claude-usage.tmux
```

## Usage

The plugin looks for the placeholder `#{claude_usage}` in `status-left` and `status-right` and swaps in the script. Put the placeholder in **before** the plugin runs, which means before `run '~/.tmux/plugins/tpm/tpm'` or the manual `run-shell` line.

### Plain tmux

```tmux
set -g status-right '#{claude_usage} | %H:%M'

set -g @plugin 'tmux-plugins/tpm'
set -g @plugin 'phamngocquy/tmux-claude-usage'
run '~/.tmux/plugins/tpm/tpm'
```

Style it like any other status text:

```tmux
set -g status-right '#[fg=#cba6f7]Claude #[fg=default]#{claude_usage} | %H:%M'
```

### With catppuccin/tmux

The repo includes a [catppuccin/tmux](https://github.com/catppuccin/tmux) v2 status module, so the segment gets the same pill shape as the theme's built-in modules. Catppuccin builds its modules when it loads, so put these lines **after** `run tpm`:

```tmux
run '~/.tmux/plugins/tpm/tpm'

source ~/.tmux/plugins/tmux-claude-usage/catppuccin/claude_usage.conf
set -agF status-right "#{E:@catppuccin_status_claude_usage}"
run-shell ~/.tmux/plugins/tmux-claude-usage/claude-usage.tmux
```

The last line runs the plugin a second time, which fills in the placeholder the module has just added.

The module reads catppuccin's usual options, so you can override them before sourcing it:

| Option | Default |
|--------|---------|
| `@catppuccin_claude_usage_icon` | robot, `nf-md-robot` (U+F06A9) |
| `@catppuccin_claude_usage_color` | `#{E:@thm_mauve}` |
| `@catppuccin_claude_usage_text` | ` #{l:#{claude_usage}}` |

The module looks for catppuccin in tpm's default location, `~/.tmux/plugins/tmux`. If you installed it somewhere else, change the `source` path in `catppuccin/claude_usage.conf`.

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `@claude-usage-segments` | `plan,agents` | Segments to show, in order: `plan`, `cost`, `agents` |
| `@claude-usage-plan-interval` | `120` | Seconds between calls to the usage endpoint |
| `@claude-usage-show-reset` | `on` | Show the 5-hour reset countdown |
| `@claude-usage-cost-icon` | calendar, `nf-md-calendar` (U+F00ED) | Shown before today's cost, e.g. `today` for a text label |
| `@claude-usage-agents-icon` | running figure, `nf-md-run_fast` (U+F046E) | Shown before the agent count while at least one agent is working |
| `@claude-usage-agents-idle-icon` | sleep, `nf-md-sleep` (U+F04B2) | Shown instead when no agent is working; the whole count is then dimmed |
| `@claude-usage-timezone` | system timezone | IANA zone that decides when "today" starts, e.g. `Asia/Ho_Chi_Minh` |
| `@claude-usage-warn-threshold` | `80` | 5h/7d percentage that turns the value the warn colour |
| `@claude-usage-warn-color` | `#f9e2af` | Warn colour (catppuccin yellow) |
| `@claude-usage-critical-threshold` | `95` | Percentage that turns the value the critical colour |
| `@claude-usage-critical-color` | `#f38ba8` | Critical colour (catppuccin red) |
| `@claude-usage-7d-min` | `50` | Hide the 7-day usage below this percentage; `0` always shows it |
| `@claude-usage-popup` | `on` | Open the details popup when the segment is clicked |

Example:

```tmux
set -g @claude-usage-segments 'plan,cost,agents'
set -g @claude-usage-cost-icon 'today'
set -g @claude-usage-timezone 'Asia/Ho_Chi_Minh'
```

To turn the colours off, set both thresholds above 100.

## How it works

- **Plan:** reads the access token from `~/.claude/.credentials.json` and calls the usage endpoint at most once per interval (failed calls included, so a dead endpoint is not hammered), caching the result in `~/.cache/tmux-claude-usage/`. The request is made from Python, so the token never appears in a process list. The plugin **never refreshes the token**, because rotating it would log Claude Code out. If the token has expired, this segment stays hidden until Claude Code renews it. The endpoint is undocumented and may change without notice.
- **Cost:** scans the transcripts modified today and counts each message once, even though Claude Code logs the same usage on several lines. Tokens are priced per model: input, output, 5-minute and 1-hour cache writes, and cache reads, with fast mode at double rate. Each refresh reads only the bytes added since the last one. Prices are in `PRICES` in `scripts/claude_usage.py`; update them when the published rates change.
- **Agents:** counts sessions in `~/.claude/sessions/*.json` whose process is still running, one per session name. On Linux the process start time is checked too, so a dead session whose pid was reused is not counted. A session counts as working while its status is `busy`.
- **Popup:** on tmux 3.4+ the plugin marks its text as a clickable status range and binds `MouseDown1Status` to open the popup there, falling back to tmux's default window switch elsewhere. It only takes over the default binding; if you have bound `MouseDown1Status` yourself, it leaves yours alone.

## Troubleshooting

| Symptom | Cause |
|---------|-------|
| Segment is empty | The placeholder was set after the plugin ran. Move it above the `run` line. |
| 5h/7d missing | Not logged in to a claude.ai account, the token has expired, or the endpoint is unreachable. Cost and agents still show. |
| Boxes instead of icons | No Nerd Font in the terminal. Install one or set the icon options. |
| Clicking does nothing | tmux older than 3.4, `mouse` is off, or `MouseDown1Status` already has a custom binding. |

## Development

```sh
python3 -m unittest discover -s tests
shellcheck -S warning claude-usage.tmux scripts/*.sh
```

CI runs both on every push and pull request.

## License

MIT
