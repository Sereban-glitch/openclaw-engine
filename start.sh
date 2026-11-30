#!/usr/bin/env bash
set -euo pipefail
systemctl --user daemon-reload
systemctl --user start openclaw-engine.service
echo "Статус openclaw-engine:"
systemctl --user status openclaw-engine.service --no-pager
