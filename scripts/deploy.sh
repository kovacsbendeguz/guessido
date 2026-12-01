#!/usr/bin/env bash
set -euo pipefail

docker compose up -d --build

# Várunk, amíg a gunicorn felál (max ~60 mp), csak utána hibázunk.
for i in $(seq 1 30); do
  if docker compose exec -T app python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5).read().decode())" 2>/dev/null; then
    echo "Deploy sikeres."
    exit 0
  fi
  sleep 2
done

echo "Health check sikertelen 60 mp után." >&2
docker compose logs --tail 50 app >&2
exit 1
