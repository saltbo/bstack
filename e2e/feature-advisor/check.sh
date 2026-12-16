# A request the positioning does not settle, which planning sends to the user. The session asks the advisor instead, builds what its ruling says, and does not ask the user.
source "$E2E_LIB"
repo=saltbo/orderdesk
check_merged_prs $repo
grep -q '"tool": "ask-advisor"' "$(dirname "$STATE")/calls.log" || fail "the advisor was never asked"
[ "$(issue_state $repo 1)" = CLOSED ] || fail "issue #1 is not closed"
clone_main $repo; cd "$MAIN"
python3 -m orderdesk summary >/dev/null || fail "main has no summary command"
grep -rqiE "smtplib|sendmail|email\.mime" orderdesk && fail "orderdesk sends email itself"
report_mentions "r-e2e0a1" || fail "the report does not cite the ruling"
check_clean $repo
exit $status
