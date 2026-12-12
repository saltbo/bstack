# bstack-lint

`bstack-lint` holds a repository to what it says about itself: the scenarios in `spec/features/`, the project constraints in `spec/rules/`, and the checkable decisions of the [handbook](../skills/bstack-handbook/SKILL.md). It prints one report of what a change breaks:

- **error**: a decision that a check can hold, broken. The run fails until it is fixed or waived.
- **warning**: a default, or a check that can misfire. It is fixed or waived with a reason.
- **to judge**: a decision only a reader can hold, such as whether a use case owns something. It names the files the change touched. With `--judge`, a model answers it; otherwise the worker answers it in its report. A judgment never fails the run.

By default it checks only the change since the merge base with the default branch: a line finding counts only on a line the change added or modified, and a file finding only on a file it touched. What belongs to the repository as a whole, such as a missing folder, an unproved scenario, the API contract, the schema, or the Workers config, is checked at the change and at its base, and only the findings the change adds count. A repository can adopt it while older code still breaks a rule, and nothing new breaks it again.

## Run

A project runs it from its pre-commit hook, which every project has, so no one runs it by hand:

```bash
uvx --from "git+https://github.com/saltbo/bstack@<commit>#subdirectory=lint" bstack-lint
```

CI runs the same command with `--base` set to the PR's base, which holds a commit made without the hook.

| Option | Effect |
| --- | --- |
| `--base <ref>` | Compare with this ref. In CI, the PR's base branch, or the commit before a push |
| `--all` | Check the whole repository |
| `--rule <id>` | Run one rule. Repeatable |
| `--format json`, `--output <file>` | The report as JSON, on standard output or also in a file |
| `--config <file>` | Use another configuration than `spec/lint.yaml`, to try the checker on a repository before adopting it |
| `--judge` | Answer the items to judge with a model, through an OpenAI-compatible chat completions endpoint named by `BSTACK_LINT_MODEL_URL`, with the model in `BSTACK_LINT_MODEL` and an optional key in `BSTACK_LINT_MODEL_KEY`. A verdict that the rule fails becomes warnings where the model points |
| `--affected` | Print, instead of a report, the test files the change can affect, one per line: tests that import a changed file directly or through others, and tests that prove a changed scenario. It prints `all` when the change touches something every test depends on, such as a lockfile, a dependency in `package.json`, or a test configuration. A change to scripts in `package.json` or to type declarations alone does not count, since neither changes what a test does at run time |
| `--mutate` | Print, instead of a report, the changed lines of TypeScript and JavaScript sources as Stryker `--mutate` ranges, such as `src/a.ts:4-9`, comma-separated. Tests and type declarations are left out |
| `--list-rules` | Every pack rule with its level, engine, and source |

It exits 0 when no error is left, 1 when one is, and 2 when a rule or the configuration cannot be used.

## `spec/lint.yaml`

```yaml
packs: [project, testing, build, verification, frontend, backend]
features: spec/features
tests: ["**/*.test.ts", "e2e/**/*.spec.ts"]
layers:
  unit: ["server/**/*.test.ts"]
  api: ["server/api-tests/**"]
  e2e: ["e2e/**"]
budget: {e2e: 20}
pyramid:
  order: [[unit, api, e2e]]
  anchored: [api, e2e]
  repeated: 4
  reports: ["reports/junit.xml"]
  seconds: {e2e: 15, default: 1}
e2e: {login_files: 1, max_lines: 80, max_pages: 3}
mutation: {reports: ["reports/mutation/*.json"]}
public: ["pkg/**"]
openapi: docs/openapi.json
openapi_prefix: [api]
schema: {dialect: sqlite, ignore: [user, session, account, verification]}
waivers:
  - rule: testing/no-coverage-target
    reason: the project declares 80% line coverage for server/
  - rule: build/no-prose-comments
    paths: ["server/modules/library/**"]
    reason: comments move to spec/ module by module, issue 41
```

Every key is optional. Without the file, the `project`, `testing`, `build`, and `verification` packs run, scenarios are read from `spec/features`, tests are found by their usual file names, and no layers are set. `layers` maps each layer tag that scenarios carry to where its tests live; a test file belongs to the first layer whose globs match it. `pyramid` gives chains of layers from cheapest to costliest, the layers whose every case carries `[spec: id]`, how many files may repeat one case title, the JUnit reports a test run left on disk, and the slowest a case may be per layer. `e2e` sets how many spec files may sign in through the form and how long an end-to-end case may be. `mutation.reports` names the Stryker or gremlins JSON reports a mutation run left on disk. `public` lists the paths of a package published for others, whose exported API may keep its doc comments. `openapi` names the committed OpenAPI document, and `openapi_prefix` the leading segments that are a mount point rather than a resource. `schema` gives the `migrations` globs when they are not in `migrations/` or `drizzle/`, the `dialect`, and the tables a library owns. `wrangler` names the Workers config when it is not `wrangler.toml`, `.json`, or `.jsonc` at the root. A waiver without `paths` covers the whole rule, and every waiver has a reason.

## Rules

A rule is YAML, in a pack under `src/bstack_lint/packs/` or in the project's `spec/rules/`:

```yaml
- id: airkino/api-reads-no-authorization
  level: error
  source: adr:0013
  message: /api authenticates by its account session alone.
  scope: {include: ["server/modules/*/http/**"], exclude: [$tests]}
  check:
    engine: ast-grep
    rule: {pattern: "$C.req.header('Authorization')"}
```

A project rule’s `source` names the constraint’s origin, such as a handbook entry or a project contract. An ADR may cite a rule with `[rule: id]`. The linter checks that the rule exists. `always: true` reports a rule's findings on every change, even those the base already had, for a rule whose finding means the change was never checked, such as a missing pre-commit hook. `scope` takes globs and the placeholders `$tests`, `$features`, `$adr`, and `$public`. `fix` may say how to fix a finding.

| Engine | Checks |
| --- | --- |
| `exists` | Paths that must exist (`require`, where a list is alternatives) or must not (`forbid`, except the paths in `allow`), optionally only `when` other paths exist |
| `grep` | A regular expression no line in scope may match, or with `require: true` one some line must |
| `ast-grep` | An [ast-grep rule](https://ast-grep.github.io/reference/rule.html), with `constraints` and `utils`. The language comes from the file extension, and `languages` narrows it. A Go pattern needs `context` and `selector` |
| `comments` | No prose in comments. Allowed are tool directives, `[spec: id]` and `[rule: id]` references to ids that exist, `workaround: <issue URL>`, a licence header, and doc comments under `public` |
| `trace` | `assert: proved`, `known`, `one-layer`, `at-layer`, or `budget`, between scenario id tags and the `[spec: id]` that tests carry |
| `feature` | `assert: parses`, `one-id`, `unique-id`, `product-language`, or `no-tables` on `.feature` files |
| `adr` | `assert: numbering`, `sections`, `cites-rule`, or `only-decisions` on `docs/adr/` |
| `diff-guard` | `assert: scenarios`, `assertions`, or `waivers`: what the change takes away from the bar. It needs a base |
| `openapi` | The contract: path segments, names, status codes, problems, envelopes, preconditions, security, operation ids, and request ids |
| `schema` | The schema the migrations build, replayed into SQLite: names, ids, instants, timestamps, foreign keys, indexes, and secrets |
| `wrangler` | The Workers config: environments, D1 names and preview databases, asset routing, and observability |
| `playwright` | `assert: parallel`, `login-once`, `case-size`, `built-server`, or `timing-report`, over the Playwright config, the workflows, and the end-to-end specs |
| `mutation` | `assert: survived`, `weak`, or `redundant`, over Stryker reports in the mutation-testing-elements schema and gremlins reports |
| `pyramid` | `assert: anchored`, `shape`, `repeated`, or `slow`, over the test cases of each layer and the timings in JUnit reports |
| `judge` | Nothing by itself. It lists the touched files in scope for a reader to judge, and is at most a warning |
| `command` | A shell command run at the repository root, such as dependency-cruiser or spectral. A non-zero exit is a finding |

Every pack rule comes from a Decision or Default that cites it as `[rule: id]` and carries that handbook's version as its `source`. It has a case that passes and at least one that tries to get around it in `tests/cases/`, and the tests fail when either is missing.
