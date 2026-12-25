#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="${SCRIPT_DIR}/skills/social-science-monograph"
GLOBAL_SKILLS_DIR="${AGY_SKILLS_DIR:-${HOME}/.gemini/config/skills}"
TARGET_DIR="${GLOBAL_SKILLS_DIR}/social-science-monograph"

mkdir -p "${GLOBAL_SKILLS_DIR}"
rm -rf "${TARGET_DIR}"
cp -R "${SKILL_SRC}" "${TARGET_DIR}"
chmod +x "${TARGET_DIR}/scripts/"*.py

echo "✅ Installed 'social-science-monograph' to ${TARGET_DIR}"
echo "👉 In agy CLI, run '/skills reload' (or start a new session) and invoke '/social-science-monograph'."
