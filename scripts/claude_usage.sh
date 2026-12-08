#!/usr/bin/env bash
CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURRENT_DIR/helpers.sh"

exec python3 "$CURRENT_DIR/claude_usage.py" \
  --segments "$(get_tmux_option @claude-usage-segments 'plan,cost,agents')" \
  --plan-interval "$(get_tmux_option @claude-usage-plan-interval 120)" \
  --show-reset "$(get_tmux_option @claude-usage-show-reset on)" \
  --agents-icon "$(get_tmux_option @claude-usage-agents-icon '')" \
  --cost-icon "$(get_tmux_option @claude-usage-cost-icon '󰃭')"
