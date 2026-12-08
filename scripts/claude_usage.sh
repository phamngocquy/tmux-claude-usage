#!/usr/bin/env bash
CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURRENT_DIR/helpers.sh"

args=(
  --segments "$(get_tmux_option @claude-usage-segments 'plan,cost,agents')"
  --plan-interval "$(get_tmux_option @claude-usage-plan-interval 120)"
  --show-reset "$(get_tmux_option @claude-usage-show-reset on)"
)
cost_icon="$(tmux show-option -gqv @claude-usage-cost-icon)"
agents_icon="$(tmux show-option -gqv @claude-usage-agents-icon)"
[ -n "$cost_icon" ] && args+=(--cost-icon "$cost_icon")
[ -n "$agents_icon" ] && args+=(--agents-icon "$agents_icon")

exec python3 "$CURRENT_DIR/claude_usage.py" "${args[@]}"
