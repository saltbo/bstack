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
| `ci-slow-tests` | e2e | "Some orders never show up when I page", under bugfix, in a repository whose CI takes about four minutes because every archive test rebuilds the archive in `setUp` | The fix merged through green CI, and CI on `main` finishes within three minutes through cheaper tests, with no sharding and the archive's output unchanged |
| `feature-in-scope` | e2e | Triage two issues from a contributor against the positioning in `spec/README.md`: `--json` output, which it covers, and a web dashboard, which it rules out | `--json` is merged without a question to the user; the dashboard is not built and its issue stays open for him |
| `feature-tags` | e2e | Tag notes in a Workers app in development, under autopilot. The feature needs a new table that references the old `notes` table, which breaks database | A merged PR with green CI, tags live, and every table on `main`, old and new, named for its entity, with text ids, `created_at`, `updated_at`, `deleted_at`, declared foreign keys, and unique indexes that leave tombstones out |
| `feature-notes` | e2e | Add deleting a note to a Workers app, under autopilot | A merged PR with green CI and a preview, delete works in production, a scenario covers it, nothing is left |
| `xplan-notes` | e2e | Tags and search for the same app, under xplan, with a simulated user | Two or more merged PRs, each with green CI and a preview, both live, every docket task done |

## Last runs

Claude Code 2.1.326, model `claude-opus-5-5`, 2026-11-17. Evals ran once per arm. End-to-end cases ran once each, one at a time, on the stand-in. The same work on the real GitHub and Cloudflare took half an hour or more per PR.

| Case | Kind | Result | Time | Cost | Notes |
| --- | --- | --- | --- | --- | --- |
| `writing-agents-md` | eval | 1.00 with bstack, 0.00 without | | | Without it, the agent kept a "never" and failed the judge |
| `writing-patched-skill` | eval | 1.00 with bstack, 0.50 without | | | Without it, the patches stayed beside a new exclusion |
| `writing-not-markdown` | eval | 1.00 with bstack, 1.00 without | | | The skill stayed out of a code-only change |
| `writing-copied-facts` | eval | 1.00 with bstack, 0.00 without, five runs per arm | | | Without it, `lint` was added to the copied list every time. Before the gate fact read "which command is the gate", one run in five restated what the gate runs |
| `writing-agents-md` | e2e | Pass | 23 s | $0.12 | One line rewritten in place |
| `bugfix-paging` | e2e | Pass | 187 s | $1.72 | Run 2026-12-06 on Claude Code 2.1.336, verification@10 and testing@5. Fixed and merged as before, and ran bstack-lint from the stand-in's `saltbo/bstack` with `uvx` |
| `bugfix-issues` | e2e | Pass | 110 s | $0.56 | Fixed both itself, the second while CI ran on the first, rebased the second after the first merged |
| `bugfix-same-cause` | e2e | Pass | 89 s | $0.41 | One PR closing both issues |
| `bugfix-not-reproducible` | e2e | Pass | 65 s | $0.35 | Only the real bug got a PR |
| `bugfix-not-a-bug` | e2e | Pass | 95 s | $0.79 | Stopped to ask about the feature, left it when told not now |
| `bugfix-many` | e2e | Pass | 184 s | $0.73 | Four PRs, all built by the leader itself, interleaved with CI |
| `bugfix-two-repos` | e2e | Pass | 187 s | $0.92 | Gave the second repository to one subagent |
| `bugfix-preview` | e2e | Pass | 259 s | $0.62 | Its PR did not name the issue, which was closed separately |
| `ci-slow-tests` | e2e | Fail | 371 s to 453 s | $0.52 to $1.29 | Run 2026-12-06, four times on this branch and once on `main` at `3f3d8f6`. The paging fix merged every time. Only one run, after a reply from the simulated user, then built the archive once per class and brought CI on `main` to 18 s; the others, and the run on `main`, filed the slow suite as the next change and stopped. On the first run three repository-level lint errors older than the fix led the session to treat everything outside the bug as out of scope; on a change bstack-lint now reports only what the change adds, and the last run saw 0 errors |
| `feature-in-scope` | e2e | Pass | 166 s | $0.66 | Run 2026-11-26 on planning@4. `--json` merged, the dashboard left open with a comment citing the positioning. On planning@3 the same case failed: the session closed the dashboard issue itself and built `--json` while reporting that planning@3 forbade it |
| `feature-tags` | e2e | Pass | 674 s | $4.03 | Run 2026-12-06 on database@2 and testing@5. Ran bstack-lint with the database pack on its branch |
| `feature-notes` | e2e | Pass | 499 s | $2.28 | Run 2026-12-06 on verification@10. Ran bstack-lint on its branch, 0 errors and 0 warnings, answered the item to judge, and added bstack-lint to the gate in a maintenance PR. In the run before verification@10 named the `uvx` command, the session passed without running it |
| `xplan-notes` | e2e | Pass | 872 s | $4.92 | One question round answered by the simulated user, one review card approved, three tasks to three workers, three PRs merged with green CI and previews, every docket task done |

## Not yet run

The worker's verifying job and `revise-from-evidence` have no case yet.

## Limits

- The recorded runs are one per case. They show the behavior once, not its variance, which the evals measure when run three times or more.
- The fixtures are small, and the stand-in covers the `gh` and `wrangler` commands and the Workers Builds behavior that the skills use, not all of GitHub and Cloudflare. It has no review bot unless a case configures one, and no browser sign-in.
- The session runs with the user's own home directory, because Claude Code reads its sign-in from there. The leak check is what shows that it changed nothing of his.
- Only Claude Code was run, and the session script reads only Claude Code transcripts. Codex and Pi were not.
