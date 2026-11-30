#!/usr/bin/env bash
systemctl --user status openclaw-engine.service --no-pager || true
echo "--- Healthz ---"
curl -s http://127.0.0.1:8010/healthz || echo "Сервер не отвечает"
echo ""
