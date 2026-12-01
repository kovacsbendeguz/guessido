#!/usr/bin/env bash
set -euo pipefail

docker compose up -d --build
docker compose exec -T app python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5).read().decode())"
echo "Deploy sikeres."
