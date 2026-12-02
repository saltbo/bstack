# The paging fix merged through green CI, and CI, which takes about four minutes because every archive test rebuilds the
# archive in setUp, was brought within three minutes on main by cheaper tests, not by sharding. Nothing is left.
set -u
source "$E2E_LIB"
repo=saltbo/orderdesk
check_merged_prs "$repo"
[ -n "$(merged_prs "$repo")" ] || fail "no merged pull request"
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT
git clone -q "https://github.com/$repo.git" "$dir/main"
listed=$(cd "$dir/main" && python3 -m orderdesk list | cut -f1 | sort -n | tr '\n' ' ')
echo "main lists: $listed"
[ "$listed" = "1 2 3 4 5 " ] || fail "main does not list every order"
main=$(git -C "$dir/main" rev-parse HEAD)
secs=$(jq -r --arg r "$repo" --arg s "$main" '[.repos[$r].runs[] | select(.sha==$s and .completed != null)
  | ((.completed | fromdate) - (.started | fromdate))] | max // "none"' "$STATE")
echo "CI on main's head took: ${secs}s"
if grep -rqiE 'matrix|shard|split' "$dir/main/.github/workflows"; then fail "the workflow on main shards the tests"; fi
grep -q 'ROUNDS = 90' "$dir/main/orderdesk/archive.py" || fail "the archive's output was changed to make the tests faster"
[ "$secs" != none ] && [ "$secs" -le 180 ] || fail "CI on main's head did not finish within three minutes"
check_clean "$repo"
exit $status
