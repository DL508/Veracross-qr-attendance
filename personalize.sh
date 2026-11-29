#!/usr/bin/env bash
# Stamp your name and GitHub handle into the project.
# Usage: ./personalize.sh "Ada Lovelace" "adalovelace" [repo-name]
set -euo pipefail
NAME="${1:?Usage: ./personalize.sh \"Your Name\" your-github-username [repo-name]}"
USER="${2:?Usage: ./personalize.sh \"Your Name\" your-github-username [repo-name]}"
REPO="${3:-veracross-qr-attendance}"

# Replace placeholders in all text files (skip .git and binaries).
grep -rlI --exclude-dir=.git -e 'David Lee' -e 'DL508' -e 'veracross-qr-attendance' . | while read -r f; do
  sed -i.bak \
    -e "s/DL508/${USER}/g" \
    -e "s/veracross-qr-attendance/${REPO}/g" \
    -e "s/David Lee/${NAME}/g" "$f"
  rm -f "${f}.bak"
done
echo "Personalized as: ${NAME} (github.com/${USER}/${REPO})"
echo "Review 'git diff', then commit."
