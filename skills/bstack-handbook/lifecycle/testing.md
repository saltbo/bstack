---
id: testing
version: 5
audience: worker
applies: all
---

# Testing

What tests a project has and how they are written. Who checks what, and when, is in [verification](verification.md).

## Decisions

- **Each behavior is tested once, at the cheapest layer that can prove all of it.** The full set of cases lives at the layer that owns the rule. Higher layers prove the wiring and one representative outcome. A scenario names its layer with a tag, such as `@api` or `@e2e`, and `spec/lint.yaml` maps each layer to where its tests live, with a budget for an expensive one. (2026-08-08, 2026-12-06) [rule: testing/scenario-one-layer] [rule: testing/proved-at-its-layer] [rule: testing/layer-budget]
- **The suite keeps the shape of a pyramid.** `pyramid` in `spec/lint.yaml` orders the layers from cheapest to costliest and sets how slow a case at each may be. (2026-12-06) [rule: testing/pyramid-shape] [rule: testing/costly-case-proves-a-scenario] [rule: testing/check-tested-once] [rule: testing/case-within-its-time]
  - Each layer holds fewer cases than the cheaper layer below it.
  - Every case at a costly layer, `@api` and `@e2e` unless the project says otherwise, carries the scenario it proves. A case that proves none is moved to a cheaper layer or deleted.
  - A check that many routes or pages share, such as authentication, is tested once where it is implemented, with one test that it is wired everywhere, not once per route.
  - Cases slower than their layer allows are made cheaper or moved down.
- **Unit tests go through a module's public contract**, with in-memory fakes that ship with the interface they stand in for. (2026-08-02)
- **An integration test names one real boundary** and runs the production schema, codec, and middleware for it. Repository tests run on the production database engine with the real migrations. (2026-09)
- **End-to-end tests enter through the product's real entry point and mock nothing inside the project.** Only dependencies outside the project may be faked. Each run has its own database, config, and ports, starts clean, and never shares state with the development environment. It uses a seeded test account. (2026-05-20, 2026-08-02)
- **No retries, quarantine, fixed sleeps, or skips in required tests.** Fix the race or wait on observable state. Clocks, random values, and identifiers are injected. (2026-09) [rule: testing/no-skip-or-focus] [rule: testing/no-skip-go] [rule: testing/no-fixed-sleep] [rule: testing/no-fixed-sleep-go] [rule: testing/no-retries]
- **A scenario states behavior in product language**, with no tables, HTTP paths, selectors, or mocks. It carries one `@area/name` id tag of its own and is proved by ordinary tests that carry `[spec: area/name]`, and no separate BDD runner is required. A refactor leaves scenarios unchanged. (2026-07-06, 2026-09) [rule: testing/feature-parses] [rule: testing/scenario-has-one-id] [rule: testing/scenario-id-unique] [rule: testing/scenario-product-language] [rule: testing/scenario-no-tables] [rule: testing/scenario-proved] [rule: testing/spec-reference-known]
- **While iterating, run only the tests for what changed**, frontend and backend separately. `bstack-lint --affected` lists them: the tests that import a changed file, directly or through others, and the tests that prove a changed scenario. The full suite runs in CI. (2026-08-05, 2026-08-30)
- **CI finishes within three minutes of a push.** Every PR waits on it, usually more than once, so its time is paid on all work. A slower run is a defect of the project, fixed in this order. (2026-08-30, 2026-12-01, 2026-12-06)
  1. Run independent jobs in parallel. Cache toolchains, browsers, and system packages instead of installing them on every run. Skip the jobs a change cannot affect, such as the tests on a change to documentation only.
  2. Make the tests cheaper. Move each case to the cheapest layer that proves it, start an expensive fixture such as a server or a browser once per worker rather than once per test, and remove setup a test does not need. An end-to-end case walks one journey, signs in with a session stored by a setup project rather than through the form, and runs against the built app, because a development server compiles each page on its first visit. [rule: testing/e2e-case-size] [rule: testing/e2e-sign-in-once] [rule: testing/e2e-against-build]
  3. Run the end-to-end suite with several workers on one machine, each with its own database and ports. Shard it across machines only when it is lean and still does not fit, and say in the PR why it could not be made cheaper. Every shard pays for install and startup again, and sharding first spends more machines on slow tests and lets them keep growing. [rule: testing/e2e-parallel]
- **A test earns its place by failing on a bug, which mutation testing measures and coverage does not.** (2026-09, 2026-12-06) [rule: testing/no-coverage-target] [rule: testing/mutant-survives] [rule: testing/test-checks-nothing] [rule: testing/test-adds-nothing]
  - No coverage target unless the project declares one. Business logic is not reclassified or left to higher layers to get around one. A declared target is a waiver of the rule, with the target as its reason.
  - Each PR mutates the lines it changed: `npx stryker run --mutate "$(bstack-lint --mutate --base origin/main)"` for TypeScript, skipped when that prints nothing, and `gremlins unleash --diff origin/main` for Go. A mutant no test fails on gets the assertion that catches it.
  - Once a week a full run on trunk, with Stryker's `disableBail` and `perTest` coverage, is read by `bstack-lint --all`, which lists the tests that fail on no mutant and the tests whose every mutant a cheaper or stronger test also catches. They are strengthened or deleted. A PR's run mutates too little to judge a single test this way.
  - `mutation.reports` in `spec/lint.yaml` names where the reports are written.
- **The gate runs the same commands locally and in CI**, so CI also runs the bstack-lint of the pre-commit hook in [project](project.md), with `--base` set to the PR's base, and holds a commit that skipped the hook. The rule packs and `spec/rules/` are the project's lint, so a project writes no lint script of its own for what they cover, and a check they lack is added as a rule in `spec/rules/`, or in a pack when it holds across projects. A rule has a fixture that passes and one that tries to get around it. Every suite writes a JUnit report, which bstack-lint reads for slow cases, and the gate fails on a missing one. (2026-09, 2026-12-06) [rule: testing/gate-runs-bstack-lint] [rule: testing/e2e-timing-report]
- **Script names.** `test` runs unit tests and `test:e2e` runs end-to-end tests. No other test entry points. (2026-05-25) [rule: testing/script-names]
- **A failed end-to-end run keeps its evidence**, such as the trace, screenshots, and boundary logs, before cleanup. PR screenshots are not stored in the repository. (2026-07-05, 2026-09)
- **One end-to-end suite serves every environment.** The target and identity are injected. The subset that may run against production is picked by an explicit tag and never resets, seeds, or changes business data. (2026-06-07, 2026-09-03)
