#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.gemini-api-oneclick.cookie-watchdog"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$PLIST_DIR/${LABEL}.plist"
STATE_DIR="$ROOT_DIR/state"
ENV_PATH="$STATE_DIR/cookie-watchdog.env"
LOG_PATH="$STATE_DIR/cookie-watchdog.log"

mkdir -p "$PLIST_DIR" "$STATE_DIR"

WATCHDOG_PANEL_TOKEN="${WATCHDOG_PANEL_TOKEN:-TxiAdmin_21116}"
SYNC_SUDO_PASSWORD="${SYNC_SUDO_PASSWORD:-texi}"
WATCHDOG_GATEWAY_URL="${WATCHDOG_GATEWAY_URL:-http://1.95.80.155:21116}"
SYNC_REMOTE="${SYNC_REMOTE:-texi@1.95.80.155}"
SYNC_REMOTE_ROOT="${SYNC_REMOTE_ROOT:-/home/texi/migrated-src/gemini-api-oneclick}"
WATCHDOG_ACCOUNT="${WATCHDOG_ACCOUNT:-1}"
WATCHDOG_ACCOUNT_INDEX="${WATCHDOG_ACCOUNT_INDEX:-2}"
WATCHDOG_FAILURE_THRESHOLD="${WATCHDOG_FAILURE_THRESHOLD:-2}"
WATCHDOG_COOLDOWN_SECONDS="${WATCHDOG_COOLDOWN_SECONDS:-2700}"
WATCHDOG_SYNC_TIMEOUT="${WATCHDOG_SYNC_TIMEOUT:-180}"

cat > "$ENV_PATH" <<EOF
WATCHDOG_PANEL_TOKEN=$WATCHDOG_PANEL_TOKEN
SYNC_SUDO_PASSWORD=$SYNC_SUDO_PASSWORD
WATCHDOG_GATEWAY_URL=$WATCHDOG_GATEWAY_URL
SYNC_REMOTE=$SYNC_REMOTE
SYNC_REMOTE_ROOT=$SYNC_REMOTE_ROOT
WATCHDOG_ACCOUNT=$WATCHDOG_ACCOUNT
WATCHDOG_ACCOUNT_INDEX=$WATCHDOG_ACCOUNT_INDEX
WATCHDOG_FAILURE_THRESHOLD=$WATCHDOG_FAILURE_THRESHOLD
WATCHDOG_COOLDOWN_SECONDS=$WATCHDOG_COOLDOWN_SECONDS
WATCHDOG_SYNC_TIMEOUT=$WATCHDOG_SYNC_TIMEOUT
WATCHDOG_STATE_FILE=$STATE_DIR/cookie_watchdog_state.json
EOF
chmod 600 "$ENV_PATH"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>RunAtLoad</key>
  <true/>
  <key>StartInterval</key>
  <integer>120</integer>
  <key>WorkingDirectory</key>
  <string>$ROOT_DIR</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>cd '$ROOT_DIR' &amp;&amp; set -a &amp;&amp; source '$ENV_PATH' &amp;&amp; set +a &amp;&amp; /usr/bin/python3 scripts/cookie_watchdog.py &gt;&gt; '$LOG_PATH' 2&gt;&amp;1</string>
  </array>
</dict>
</plist>
EOF

launchctl bootout "gui/$(id -u)" "$PLIST_PATH" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_PATH"
launchctl enable "gui/$(id -u)/$LABEL"
launchctl kickstart -k "gui/$(id -u)/$LABEL"

echo "Installed $LABEL"
echo "plist: $PLIST_PATH"
echo "env:   $ENV_PATH"
echo "log:   $LOG_PATH"
