#!/usr/bin/env bash
# Replaces #{claude_usage} in status-left/status-right with the usage script.
CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURRENT_DIR/scripts/helpers.sh"

placeholder='\#{claude_usage}'
command="#($CURRENT_DIR/scripts/claude_usage.sh)"

for option in status-left status-right; do
  value="$(get_tmux_option "$option" "")"
  set_tmux_option "$option" "${value//$placeholder/$command}"
done
