#!/usr/bin/env bash
# Create or update the LinkedIn intake status comment on an issue.
#
# Usage: upsert-comment.sh <issue-number> <body-file>
# Env:   GH_TOKEN, GITHUB_REPOSITORY
#
# Updates the newest comment by github-actions[bot] that contains the
# intake marker; posts a new comment if there is none.
set -euo pipefail

if [[ $# -ne 2 || ! "$1" =~ ^[0-9]+$ || ! -f "$2" ]]; then
  echo "usage: $0 <issue-number> <body-file>" >&2
  exit 2
fi

issue="$1"
body_file="$2"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is not set}"

comment_id="$(
  gh api --paginate "repos/${repo}/issues/${issue}/comments?per_page=100" \
    --jq '.[] | select(.user.login == "github-actions[bot]" and (.body // "" | contains("<!-- linkedin-intake -->"))) | .id' |
    tail -n 1
)"

if [[ -n "$comment_id" ]]; then
  gh api --method PATCH "repos/${repo}/issues/comments/${comment_id}" -F "body=@${body_file}" >/dev/null
else
  gh issue comment "$issue" --repo "$repo" --body-file "$body_file"
fi
