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

tmux_at_least() {
  local version
  version="$(tmux -V | grep -oE '[0-9]+\.[0-9]+' | head -1)"
  awk -v have="$version" -v want="$1" 'BEGIN { exit !(have + 0 >= want + 0) }'
}

install_popup() {
  local current popup
  current="$(tmux list-keys -T root MouseDown1Status 2>/dev/null | tr -s ' ')"
  # Take over only tmux's default binding, or ours from an earlier run, so a custom one is never clobbered.
  case "$current" in
    "bind-key -T root MouseDown1Status select-window -t =" | *claude_usage*) ;;
    *) return ;;
  esac
  popup="display-popup -E -w 64 -h 70% -T ' Claude usage ' \"$CURRENT_DIR/scripts/claude_usage.sh --details | less -R\""
  tmux bind-key -T root MouseDown1Status \
    if-shell -F '#{==:#{mouse_status_range},claude_usage}' "$popup" 'select-window -t ='
  set_tmux_option @claude-usage-popup-installed 1
}

if [ "$(get_tmux_option @claude-usage-popup on)" = on ] && tmux_at_least 3.4; then
  install_popup
fi
