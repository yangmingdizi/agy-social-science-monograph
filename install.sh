#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="${SCRIPT_DIR}/skills/social-science-monograph"
GLOBAL_SKILLS_DIR="${AGY_SKILLS_DIR:-${HOME}/.gemini/config/skills}"
TARGET_DIR="${GLOBAL_SKILLS_DIR}/social-science-monograph"

if [[ -z "${AGY_SKILLS_DIR:-}" && -f "${HOME}/.gemini/config/plugins/social-science-monograph/plugin.json" ]]; then
  echo "⚠️  [warn] Native plugin already installed at ${HOME}/.gemini/config/plugins/social-science-monograph."
  echo "    Installing a standalone copy into ${TARGET_DIR} as well may cause duplicate skill discovery."
  echo "    Prefer updating the plugin directly via: agy plugin install ."
fi

mkdir -p "${GLOBAL_SKILLS_DIR}"
rm -rf "${TARGET_DIR}"
cp -R "${SKILL_SRC}" "${TARGET_DIR}"
chmod +x "${TARGET_DIR}/scripts/"*.py

echo "✅ Installed 'social-science-monograph' to ${TARGET_DIR}"
echo "👉 In agy CLI, run '/skills reload' (or start a new session) and invoke '/social-science-monograph'."
