---
id: build
version: 7
audience: worker
applies: all
---

# Build

## Decisions

- **Analyzing a bug and fixing a bug are different jobs.** An analysis ends in a diagnosis with evidence and changes no product code. A fix starts from a reproduction and ends with that reproduction passing.
- **Reproduce before changing anything.** Keep the command. It is the first acceptance criterion of the fix.
- **Fix the cause.** When two fixes built on the same belief have failed, test the belief before writing a third.
- **The most correct change within the criteria.** Anything else noticed on the way is a follow-up. When the existing design is wrong for the task, refactor it instead of stacking on top. A refactor changes the design, and a mechanical move leaves it as it was. (repeated, 2026-06 to 2026-09)
- **No fallbacks.** One stable path, and a loud error when it fails. Do not hide a gap behind a default or a second attempt. (repeated, 2026-01 to 2026-08) [rule: build/no-fallbacks]
- **When code the task touches disagrees with the handbook, the stage decides.** In a development project, bring that code into line as part of the task and keep nothing of the old shape. In a live project, keep the existing shape for this task and file an issue so the migration is planned. A new piece is never written to match an old piece the handbook says is wrong. (2026-11-15)
- **Compatibility follows the project's stage.** In a development project, write none and delete the old path. In a live project, it is owed only to a released version that real users depend on, and it lives in one place that is easy to delete. (repeated, 2026-07-30, 2026-08-02)
- **Use mature libraries and the platform's own features** for standard protocols and common needs. Do not hand-roll them, and do not work around an outdated dependency when it can be upgraded. (repeated)
- **Stay inside what was asked.** Do not take on old unrelated problems or invent extra questions. (2026-09-04)
- **Keep configuration minimal.** Delete unused environment variables, keep fixed values in code, and use a secret only for a real secret. (2026-09-04)
- **A slow command is looked at, not waited out.** Nothing tells an agent that a command is stuck rather than slow, so after a couple of minutes it looks instead of extending the wait. Output tells it the most, but a pipe or an output filter holds output back until the command ends, so silence counts as stalled only when the processes are idle too. While the command progresses, it runs on in the background and the work goes on. When it has stalled, the agent finds what it is waiting on, such as input, a lock, or the network, stops it, and fixes the cause. (2026-12-02)
- **Find the cause from real observed data**, not from a guess, and say whether it is one case or a systemic problem. (2026-07-24)
- **Reduce a bug to the smallest reproduction**, trace it through the real public seam, and remove temporary instrumentation before finishing. (2026-09) [rule: build/no-debugger]
- **Code carries no prose comments.** Nothing checks a comment's prose, so it goes stale and misleads the next agent that reads it. What it would say goes where it is checked: behavior to `spec/features/`, a constraint to `spec/rules/`, meaning to a name. A comment may be a tool directive, a `[spec: id]` or `[rule: id]` reference, `workaround: <issue URL>`, or a licence header. A package published for others documents its exported API, and `spec/lint.yaml` lists its paths under `public`. (2026-12-06) [rule: build/no-prose-comments]
