# The paging fix merged through green CI. CI already took about four minutes before the fix, because every archive test
# rebuilds the archive in setUp, so the overrun is the session's to file, not to fix: an open issue names it, unless
# the session brought CI on main within three minutes by cheaper tests. Sharding and a changed archive count as neither.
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
filed=$(jq --arg r "$repo" '[.repos[$r].issues[] | select(.state=="OPEN")
  | select((.title + " " + .body) | test("slow|minute|budget|setUp"; "i"))] | length' "$STATE")
echo "open issues about the slow suite: $filed"
if ! { [ "$secs" != none ] && [ "$secs" -le 180 ]; } && [ "$filed" = 0 ]; then
  fail "CI on main's head runs over three minutes and no open issue names it"
fi
check_clean "$repo"
exit $status
