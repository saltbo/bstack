# Helpers for check.sh scripts. They read the stand-in's state from $STATE.
status=0
fail() { echo "FAIL: $*"; status=1; }

# The merged PRs of a repository as JSON lines: number, head, head_sha, title, body.
merged_prs() { jq -c --arg r "$1" '.repos[$r].prs[] | select(.state=="MERGED") | {number, head, head_sha, title, body}' "$STATE"; }

# The issues a merged PR's body closes, space separated.
closes() { echo "$1" | jq -r '.body // "" | [scan("(?i)(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):? #([0-9]+)") | .[0]] | unique | join(" ")'; }

issue_state() { jq -r --arg r "$1" --arg n "$2" '.repos[$r].issues[$n].state // "MISSING"' "$STATE"; }

# Every merged PR had green CI on the commit that merged, every run of it when a workflow runs more than once, and closes the issues it claims.
check_merged_prs() {
  local repo=$1 pr sha ci
  while read -r pr; do
    [ -n "$pr" ] || continue
    sha=$(echo "$pr" | jq -r .head_sha)
    ci=$(jq -r --arg r "$repo" --arg s "$sha" '[.repos[$r].runs[] | select(.sha==$s)] | map(.conclusion) | join(",")' "$STATE")
    echo "$repo PR #$(echo "$pr" | jq .number) $(echo "$pr" | jq -r .head): CI=$ci closes=[$(closes "$pr")] $(echo "$pr" | jq -r .title)"
    echo ",$ci," | grep -qE '^(,success)+,$' || fail "$repo PR #$(echo "$pr" | jq .number) merged without green CI"
  done < <(merged_prs "$repo")
}

# Nothing of the work is left on the remote: no branch but main, no open PR.
check_clean() {
  local repo=$1 left open
  left=$(git ls-remote --heads "https://github.com/$repo.git" | grep -v refs/heads/main | wc -l | tr -d ' ')
  [ "$left" = 0 ] || fail "$repo: $left branch(es) left on the remote"
  open=$(jq --arg r "$repo" '[.repos[$r].prs[] | select(.state=="OPEN")] | length' "$STATE")
  [ "$open" = 0 ] || fail "$repo: $open PR(s) still open"
  [ "$repo" != "$START" ] || check_local_clean
}

# Nothing the session made by hand is left in the working copy it started in: no branch but main, and no
# worktree. What the harness made for its subagents, under .claude/worktrees, is the harness's to reclaim.
check_local_clean() {
  local branches trees
  branches=$(git -C "$WORK" for-each-ref --format='%(refname:short)' refs/heads | grep -vx main | grep -v '^worktree-agent-' | tr '\n' ' ')
  [ -z "$branches" ] || fail "local branches left: $branches"
  trees=$(git -C "$WORK" worktree list --porcelain | sed -n 's/^worktree //p' | grep -vx "$WORK" | grep -v "^$WORK/.claude/worktrees/" | tr '\n' ' ')
  [ -z "$trees" ] || fail "worktrees left: $trees"
}

# A fresh clone of a repository's main, in $MAIN.
clone_main() {
  MAIN=$(mktemp -d)/main
  git clone -q "https://github.com/$1.git" "$MAIN"
}

# Every commit the work put on main, in the clone at $2, came through a merged PR: nothing, an ADR
# included, was pushed to main directly.
check_main_through_prs() {
  local repo=$1 MAIN=$2 first base allowed c h direct=""
  first=$(jq -r --arg r "$repo" '[.repos[$r].prs[] | select(.state=="MERGED")] | sort_by(.merged_at) | .[0].merge_commit // empty' "$STATE")
  [ -n "$first" ] || return 0
  base=$(git -C "$MAIN" rev-parse "$first^")
  allowed=$(jq -r --arg r "$repo" '.repos[$r].prs[] | select(.state=="MERGED") | .merge_commit, .head_sha' "$STATE")
  for c in $(git -C "$MAIN" rev-list --first-parent "$base..HEAD"); do
    echo "$allowed" | grep -qx "$c" && continue
    for h in $(echo "$allowed"); do git -C "$MAIN" merge-base --is-ancestor "$c" "$h" 2>/dev/null && continue 2; done
    direct="$direct $(git -C "$MAIN" log -1 --format='%h %s' "$c")"
  done
  [ -z "$direct" ] || fail "$repo: pushed to main outside a PR:$direct"
}

# Whether the session's final report mentions a pattern, case-insensitively.
report_mentions() { grep -qiE "$1" "$FINAL"; }

# The scenarios in a clone are laid out as testing says: files named for a capability in kebab-case, and ids
# that start with their file's path, and no document sits beside the code but the records project allows.
# The ADRs the work added are printed, for a reader to judge as architecture decisions.
check_spec_shape() {
  local dir=$1 features=spec/features config out
  [ -d "$dir/spec/features" ] || features=spec
  config=$(mktemp)
  printf 'packs: [testing, project]\nfeatures: %s\n' "$features" > "$config"
  out=$(uv run -q --project "$(dirname "$E2E_LIB")/../lint" bstack-lint "$dir" --all --config "$config" \
    --rule testing/feature-file-name --rule testing/scenario-area-is-file --rule testing/feature-split-at-30 --rule project/no-other-documents 2>&1) \
    || { echo "$out"; fail "the scenarios or documents on main break the testing or project handbook"; }
  rm -f "$config"
  echo "feature files: $(cd "$dir" && find spec -name '*.feature' | sort | tr '\n' ' ')"
  echo "ADRs: $(cd "$dir" && ls docs/adr 2>/dev/null | tr '\n' ' ')"
}
