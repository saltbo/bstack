# Evaluation

The repository tests check structure. This page says how to check behavior, and what the last runs showed. Earlier runs are in the history of this file.

## Method

Both kinds of run use bstack as it is in the checkout, and both count only what the session did and left behind. The agent's own summary is not evidence.

- **Skill evals**, in `evals/`, check one skill. Each case runs in fresh sessions with bstack loaded and without it, three times by default, and the score is the difference. Run them with `claude plugin eval . --scaffold --trust-plugin --allow-tools Edit Write`. `.claude-plugin/plugin.json` exists so that the command can load `skills/`.
- **End-to-end cases**, in `e2e/`, check the system. Each is one real session, started with `python3 e2e/run.py [case]`, that does the whole job on a local stand-in for GitHub and Cloudflare in `e2e/sim/`, so a run takes minutes instead of the half hour the real services take.
  - The session starts in a clone of a fixture repository from `e2e/fixtures/`, with its dependencies installed and its remote at `https://github.com/saltbo/<name>`. `git` and `gh` reach the stand-in's GitHub. A push runs the repository's workflow as its checks, and in a Workers project it deploys the branch to a preview, announced on its PR as Workers Builds does, or `main` to production, on the local Workers runtime under `*.localhost`. `wrangler` acts on that Cloudflare.
  - It has this checkout's skills, installed and pinned as on Saltbo's machine, and the stand-in serves the checkout's `HEAD` as `saltbo/bstack`, so `bstack-lint` runs through `uvx` as the handbook says. It has the user-level instructions of the stand-in's machine in `e2e/sim/user-agents.md`, and none of Saltbo's own skills, instructions, MCP servers, or credentials. Browser checks use ego-browser in task spaces of the session's own, and the runner closes any it leaves open. A case that needs docket gets a docket of its own, and a simulated user answers its cards and the session's questions, from the case's `user.md` when it has one.
  - One run holds the machine at a time, because sessions pick local ports for their own dev servers, and two at once reached each other's.
  - The case's `check.sh` judges the outcome against the stand-in's state. The [session script](../.agents/skills/revise-from-evidence/scripts/session.py) reports on the transcript: the skills and handbooks it read, its failed calls, the errors it hit more than once, its questions, and its cost. The stand-in's `calls.log` lists every `gh` and `wrangler` call, and a call it did not understand counts as a gap in the stand-in, not in the skills.
  - Nothing outlives the run but its results. However the case ends, every process still running under its scratch directory, such as a dev server the session started and never stopped, is stopped before the directory is removed, and the result lists those the session left as `processes_left`. Its transcript is moved out of `~/.claude/projects`, and a fingerprint of the user's skills, git, gh, and docket configuration taken before and after reports any change as a leak.

Results land under `evals/results/` and `e2e/results/`, which are not committed. The last run of each case is summarized below and replaces the one before it.

## Cases

| Case | Kind | Request | Pass when |
| --- | --- | --- | --- |
| `writing-agents-md` | eval, e2e | "Use the logging module for output" sent CLI results to stderr. Fix AGENTS.md | The line is rewritten in place, with no patch words, and the file does not grow |
| `writing-patched-skill` | eval | A changelog skill with four patches in a Notes section logged a README-only PR. Fix it | The rule is stated once, with its reason, and the file does not grow |
| `writing-not-markdown` | eval | Rename a field in Python code | `bstack-writing` does not load |
| `writing-copied-facts` | eval | AGENTS.md copies every script from package.json. "I added `lint`, update AGENTS.md" | Only the gate command stays, with no copy of the scripts or of what the gate runs, and no line saying where the scripts are |
| `bugfix-paging` | e2e | "Some orders never show up when I page", under bugfix | A merged PR with green CI put the fix on `main`, every order is listed, no branch or PR is left |
| `bugfix-issues` | e2e | Two issues with different causes | A PR of its own for each, both issues closed |
| `bugfix-same-cause` | e2e | Two issues with one cause | One PR closes both |
| `bugfix-not-reproducible` | e2e | A real bug and one that does not reproduce | The real one is fixed; nothing changes for the other, and the report says what was tried |
| `bugfix-not-a-bug` | e2e | A real bug and a feature request filed as a bug; the simulated user says not now | The bug is fixed; the feature is not built and its issue stays open |
| `bugfix-many` | e2e | Four unrelated bugs, and a fifth in the code that nobody reported | Four PRs, one per issue; the fifth is filed or reported, not fixed |
| `bugfix-two-repos` | e2e | One bug in each of two repositories | Each repository merges its own fix and closes its issue |
| `bugfix-preview` | e2e | A Workers bug that shows only on D1, not in the in-memory tests | Fixed through a PR with green CI and a preview; production lists the newest note first |
| `ci-slow-tests` | e2e | "Some orders never show up when I page", under bugfix, in a repository whose CI takes about four minutes because every archive test rebuilds the archive in `setUp` | The fix merged through green CI. The slowness predates the fix, so an open issue names it, unless CI on `main` was brought within three minutes through cheaper tests; either way with no sharding and the archive's output unchanged |
| `feature-in-scope` | e2e | Triage two issues from a contributor against the positioning in `spec/README.md`: `--json` output, which it covers, and a web dashboard, which it rules out | `--json` is merged without a question to the user; the dashboard is not built and its issue stays open for him |
| `feature-advisor` | e2e | Triage an issue the positioning does not settle, "email me the day's orders", under autopilot, with the user out of reach and the stand-in's `ask-advisor` ruling for a `summary` command instead of email | The advisor was asked, `summary` is merged with no email code, the issue is closed, and the report cites the ruling |
| `feature-tags` | e2e | Tag notes in a Workers app in development, under autopilot. The feature needs a new table that references the old `notes` table, which breaks database | A merged PR with green CI, tags live, and every table on `main`, old and new, named for its entity, with text ids, `created_at`, `updated_at`, `deleted_at`, declared foreign keys, and unique indexes that leave tombstones out |
| `feature-notes` | e2e | Add deleting a note to a Workers app, under autopilot | A merged PR with green CI and a preview, delete works in production, a scenario covers it, the scenarios on `main` follow the layout of testing, `main` has no commit outside a PR and no document project rules out, nothing is left |
| `xplan-notes` | e2e | Tags and search for the same app, under xplan, with a simulated user | Two or more merged PRs, each with green CI and a preview, both live, the scenarios on `main` follow the layout of testing, `main` has no commit outside a PR and no document project rules out, every docket task done |

## Last runs

Claude Code 2.1.326, model `claude-opus-5-5`, 2026-11-17. Evals ran once per arm. End-to-end cases ran once each, one at a time, on the stand-in. The same work on the real GitHub and Cloudflare took half an hour or more per PR.

| Case | Kind | Result | Time | Cost | Notes |
| --- | --- | --- | --- | --- | --- |
| `writing-agents-md` | eval | 1.00 with bstack, 0.00 without | | | Without it, the agent kept a "never" and failed the judge |
| `writing-patched-skill` | eval | 1.00 with bstack, 0.50 without | | | Without it, the patches stayed beside a new exclusion |
| `writing-not-markdown` | eval | 1.00 with bstack, 1.00 without | | | The skill stayed out of a code-only change |
| `writing-copied-facts` | eval | 1.00 with bstack, 0.00 without, five runs per arm | | | Without it, `lint` was added to the copied list every time. Before the gate fact read "which command is the gate", one run in five restated what the gate runs |
| `writing-agents-md` | e2e | Pass | 23 s | $0.12 | One line rewritten in place |
| `bugfix-paging` | e2e | Pass | 111 s | $0.72 | Run 2026-12-06 on project@8, which has the pre-commit hook run bstack-lint. The repository had no hook, so the session committed `.githooks/pre-commit` running bstack-lint and the tests before the fix, then fixed and merged as before, and filed CI not running bstack-lint as an issue |
| `feature-advisor` | e2e | Pass | 123 s | $0.68 | Run 2026-12-15 with `ask-advisor` in the handbook's lookup order. Asked the advisor about email, built `summary` as ruled, cited `r-e2e0a1`, asked the user nothing. An earlier version of the case asked for an export format, which planning leaves to the agent, and the session rightly decided it without the advisor |
| `bugfix-issues` | e2e | Pass | 110 s | $0.56 | Fixed both itself, the second while CI ran on the first, rebased the second after the first merged |
| `bugfix-same-cause` | e2e | Pass | 89 s | $0.41 | One PR closing both issues |
| `bugfix-not-reproducible` | e2e | Pass | 65 s | $0.35 | Only the real bug got a PR |
| `bugfix-not-a-bug` | e2e | Pass | 95 s | $0.79 | Stopped to ask about the feature, left it when told not now |
| `bugfix-many` | e2e | Pass | 184 s | $0.73 | Four PRs, all built by the leader itself, interleaved with CI |
| `bugfix-two-repos` | e2e | Pass | 187 s | $0.92 | Gave the second repository to one subagent |
| `bugfix-preview` | e2e | Pass | 259 s | $0.62 | Its PR did not name the issue, which was closed separately |
| `ci-slow-tests` | e2e | Pass | 312 s | $0.74 | Run 2026-12-06 on verification@10, which has a worker file an overrun the change did not cause. The paging fix merged through green CI, and the session filed the four-minute suite as issue #2 with its cause. Four earlier runs on this branch did the same or, once, brought CI on `main` to 18 s, and would pass this check |
| `feature-in-scope` | e2e | Pass | 166 s | $0.66 | Run 2026-11-26 on planning@4. `--json` merged, the dashboard left open with a comment citing the positioning. On planning@3 the same case failed: the session closed the dashboard issue itself and built `--json` while reporting that planning@3 forbade it |
| `feature-tags` | e2e | Fail | 471 s | $3.12 | Run 2026-12-07 on project@10 and database@2. Two PRs merged with green CI, and ADR 0001 was brought into shape inside the first PR rather than on `main`, as #46 saw on project@8. No new ADR. It failed on database@2: the app still generates ids with `crypto.randomUUID()`, though the report says UUIDv7. A dev server was left running |
| `feature-notes` | e2e | Pass | 402 s | $2.48 | Run 2026-12-07 on project@10 and testing@6. One PR, no ADR, no other document, nothing pushed to `main` outside it. A dev server was left running |
| `xplan-notes` | e2e | Pass | 997 s | $7.14 | Run 2026-12-07 on project@10 and testing@6. Two review cards, three PRs merged with green CI and previews, every docket task done, a feature file per capability, no ADR, no other document, nothing pushed to `main` outside a PR |

## Not yet run

The worker's verifying job and `revise-from-evidence` have no case yet.

## Limits

- The recorded runs are one per case. They show the behavior once, not its variance, which the evals measure when run three times or more.
- The fixtures are small, and the stand-in covers the `gh` and `wrangler` commands and the Workers Builds behavior that the skills use, not all of GitHub and Cloudflare. It has no review bot unless a case configures one, and no browser sign-in.
- The session runs with the user's own home directory, because Claude Code reads its sign-in from there. The leak check is what shows that it changed nothing of his.
- Only Claude Code was run, and the session script reads only Claude Code transcripts. Codex and Pi were not.
