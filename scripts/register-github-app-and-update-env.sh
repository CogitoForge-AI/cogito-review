#!/usr/bin/env bash
# Register a GitHub App via manifest flow and append credentials to .env
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ROOT}/.env"
MANIFEST="${ROOT}/scripts/github-app-manifest.yml"
OUTPUT="$(mktemp)"

echo "Opening browser to register GitHub App for org CogitoForge-AI..."
echo "Complete the flow in the browser, then credentials will be written to .env"
echo

npx --yes register-github-app-cli@1.0.0 \
  --manifest "$MANIFEST" \
  --org CogitoForge-AI | tee "$OUTPUT"

APP_ID="$(python3 -c "import json,sys; d=json.load(open('$OUTPUT')); print(d['id'])" 2>/dev/null || true)"
WEBHOOK_SECRET="$(python3 -c "import json,sys; d=json.load(open('$OUTPUT')); print(d['webhook_secret'])" 2>/dev/null || true)"
SLUG="$(python3 -c "import json,sys; d=json.load(open('$OUTPUT')); print(d['slug'])" 2>/dev/null || true)"
PEM_FILE="$(mktemp).pem"

python3 - <<'PY' "$OUTPUT" "$PEM_FILE"
import json, sys
data = json.load(open(sys.argv[1]))
open(sys.argv[2], "w").write(data["pem"])
PY

if [[ -z "${APP_ID}" ]]; then
  echo "Could not parse CLI output. Paste JSON from terminal into scripts/github-app-register-output.json"
  exit 1
fi

PRIVATE_KEY_B64="$(base64 < "$PEM_FILE" | tr -d '\n')"
rm -f "$PEM_FILE" "$OUTPUT"

python3 - <<PY
from pathlib import Path
import re

env_path = Path("${ENV_FILE}")
text = env_path.read_text()
replacements = {
    "COGITO_REVIEW_GITHUB_APP_ID": "${APP_ID}",
    "COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET": "${WEBHOOK_SECRET}",
    "COGITO_REVIEW_GITHUB_APP_SLUG": "${SLUG}",
    "COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY": "${PRIVATE_KEY_B64}",
}
for key, value in replacements.items():
    pattern = rf"^{re.escape(key)}=.*$"
    line = f"{key}={value}"
    if re.search(pattern, text, flags=re.M):
        text = re.sub(pattern, line, text, flags=re.M)
    else:
        text = text.rstrip() + "\n" + line + "\n"
env_path.write_text(text)
print("Updated ${ENV_FILE}")
PY
