#!/usr/bin/env bash
CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURRENT_DIR/helpers.sh"

args=(
  --segments "$(get_tmux_option @claude-usage-segments 'plan,cost,agents')"
  --plan-interval "$(get_tmux_option @claude-usage-plan-interval 120)"
  --show-reset "$(get_tmux_option @claude-usage-show-reset on)"
)
# Pass optional settings only when set, so the Python defaults apply otherwise.
for pair in \
  cost-icon:@claude-usage-cost-icon \
  agents-icon:@claude-usage-agents-icon \
  agents-idle-icon:@claude-usage-agents-idle-icon \
  timezone:@claude-usage-timezone \
  warn-threshold:@claude-usage-warn-threshold \
  warn-color:@claude-usage-warn-color \
  critical-threshold:@claude-usage-critical-threshold \
  critical-color:@claude-usage-critical-color; do
  value="$(tmux show-option -gqv "${pair#*:}")"
  [ -n "$value" ] && args+=("--${pair%%:*}" "$value")
done

exec python3 "$CURRENT_DIR/claude_usage.py" "${args[@]}"
