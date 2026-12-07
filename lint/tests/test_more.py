"""The ratchet, the model-backed judge, and the selection of affected tests."""

import io
import json
import os
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from bstack_lint.cli import main
from test_cli import Repository


class Model(BaseHTTPRequestHandler):
    answer = {}
    prompts = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.prompts.append(body["messages"][1]["content"])
        reply = {"choices": [{"message": {"content": json.dumps(Model.answer)}}]}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def run(repo, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main([str(repo.root), *args])
    return code, out.getvalue()


class RatchetTests(unittest.TestCase):
    def test_a_change_answers_only_for_the_schema_findings_it_adds(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": "packs: [database]\n",
                        "migrations/0001.sql": "CREATE TABLE note (id TEXT PRIMARY KEY);\n"})
            repo.commit()
            repo.write({"migrations/0002.sql": "CREATE TABLE tag (id TEXT PRIMARY KEY);\n"})
            _, out = run(repo, "--base", "HEAD", "--rule", "database/table-names", "--format", "json")
            messages = [f["message"] for f in json.loads(out)["findings"]]
            self.assertEqual(["A table is a plural snake_case noun. `tag`"], messages)
            repo.commit()
            _, out = run(repo, "--all", "--rule", "database/table-names", "--format", "json")
            self.assertEqual(2, len(json.loads(out)["findings"]))


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = mock.patch.dict(os.environ, {
            "BSTACK_LINT_MODEL_URL": f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions",
            "BSTACK_LINT_MODEL": "test-model"})
        self.env.start()
        Model.prompts.clear()

    def tearDown(self):
        self.env.stop()
        self.server.shutdown()

    def repo(self, repo):
        repo.write({"spec/lint.yaml": "packs: [build]\n", "src/a.ts": "export const a = () => 1\n"})
        repo.commit()
        repo.write({"src/a.ts": "export const a = () => { try { return f() } catch { return 0 } }\n"})

    def test_a_failing_verdict_becomes_warnings_where_the_model_points(self):
        Model.answer = {"verdict": "fails", "violations": [{"path": "src/a.ts", "line": 1, "reason": "catch returns 0"}]}
        with Repository() as repo:
            self.repo(repo)
            code, out = run(repo, "--base", "HEAD", "--rule", "build/no-fallbacks", "--judge", "--format", "json")
            report = json.loads(out)
            self.assertEqual(0, code)
            self.assertEqual([("warning", "open", "src/a.ts")],
                             [(f["level"], f["status"], f["path"]) for f in report["findings"]])
            self.assertIn("catch { return 0 }", Model.prompts[0])

    def test_a_holding_verdict_clears_the_item(self):
        Model.answer = {"verdict": "holds", "violations": []}
        with Repository() as repo:
            self.repo(repo)
            _, out = run(repo, "--base", "HEAD", "--rule", "build/no-fallbacks", "--judge", "--format", "json")
            self.assertEqual([], json.loads(out)["findings"])

    def test_judging_without_a_model_is_a_configuration_error(self):
        with Repository() as repo, mock.patch.dict(os.environ, {"BSTACK_LINT_MODEL_URL": ""}):
            self.repo(repo)
            code, _ = run(repo, "--base", "HEAD", "--judge")
            self.assertEqual(2, code)


class AffectedTests(unittest.TestCase):
    def files(self):
        return {
            "spec/lint.yaml": "packs: []\n",
            "tsconfig.json": '{"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"]}}}',
            "src/money.ts": "export const cents = (n) => n * 100\n",
            "src/price.ts": "import { cents } from './money'\nexport const price = cents\n",
            "src/price.test.ts": "import { price } from '@/price'\n",
            "src/other.test.ts": "import { x } from './other'\n",
            "src/other.ts": "export const x = 1\n",
            "e2e/buy.spec.ts": "test('[spec: shop/buy] buys', () => {})\n",
            "spec/features/shop.feature": "Feature: Shop\n  @shop/buy\n  Scenario: buy\n    Given x\n\n  @shop/browse\n  Scenario: browse\n    Given y\n",
        }

    def affected(self, repo):
        _, out = run(repo, "--affected", "--base", "HEAD", "--format", "json")
        return json.loads(out)

    def test_a_change_reaches_tests_through_imports_and_aliases(self):
        with Repository() as repo:
            repo.write(self.files())
            repo.commit()
            repo.write({"src/money.ts": "export const cents = (n) => Math.round(n * 100)\n"})
            self.assertEqual(["src/price.test.ts"], self.affected(repo)["tests"])

    def test_a_changed_scenario_reaches_the_tests_that_prove_it(self):
        with Repository() as repo:
            repo.write(self.files())
            repo.commit()
            repo.write({"spec/features/shop.feature": self.files()["spec/features/shop.feature"].replace("Given x", "Given z")})
            self.assertEqual(["e2e/buy.spec.ts"], self.affected(repo)["tests"])

    def test_a_shared_dependency_affects_everything(self):
        with Repository() as repo:
            repo.write(self.files())
            repo.commit()
            repo.write({"package.json": '{"dependencies": {"x": "1"}}'})
            result = self.affected(repo)
            self.assertTrue(result["all"])
            _, out = run(repo, "--affected", "--base", "HEAD")
            self.assertEqual("all", out.strip())

    def test_a_manifest_change_to_scripts_alone_affects_nothing(self):
        with Repository() as repo:
            repo.write({**self.files(), "package.json": '{"scripts": {"a": "x"}, "dependencies": {"x": "1"}}'})
            repo.commit()
            repo.write({"package.json": '{"scripts": {"a": "y"}, "dependencies": {"x": "1"}}',
                        "src/types.d.ts": "declare module '*.wasm'\n"})
            result = self.affected(repo)
            self.assertFalse(result["all"])
            self.assertEqual([], result["tests"])

    def test_mutation_targets_are_the_changed_source_lines(self):
        with Repository() as repo:
            repo.write({"src/a.ts": "a\nb\nc\nd\ne\n", "src/a.test.ts": "x\n", "src/b.d.ts": "x\n"})
            repo.commit()
            repo.write({"src/a.ts": "a\nB\nC\nd\nE\n", "src/a.test.ts": "y\n", "src/b.d.ts": "y\n"})
            _, out = run(repo, "--mutate", "--base", "HEAD")
            self.assertEqual("src/a.ts:2-3,src/a.ts:5-5", out.strip())

    def test_a_change_is_not_judged_on_the_worth_of_each_test(self):
        report = ('{"files": {"src/a.ts": {"mutants": [{"id": "0", "status": "Killed", "location": {"start": {"line": 1}},'
                  ' "killedBy": ["t0", "t1"], "coveredBy": ["t0", "t1"]}]}}, "testFiles": {"src/a.test.ts": {"tests":'
                  ' [{"id": "t0", "name": "a"}, {"id": "t1", "name": "b"}]}}}')
        with Repository() as repo:
            repo.write({"spec/lint.yaml": "packs: [testing]\nmutation: {reports: [reports/m.json]}\n",
                        "src/a.ts": "export const a = 1\n"})
            repo.commit()
            repo.write({"src/a.ts": "export const a = 2\n", "reports/m.json": report})
            _, out = run(repo, "--base", "HEAD", "--rule", "testing/test-adds-nothing", "--format", "json")
            self.assertEqual([], json.loads(out)["findings"])
            _, out = run(repo, "--all", "--rule", "testing/test-adds-nothing", "--format", "json")
            self.assertEqual(1, len(json.loads(out)["findings"]))


class RepositoryRuleTests(unittest.TestCase):
    def test_a_change_answers_for_what_it_breaks_not_for_what_it_found(self):
        feature = "Feature: Shop\n  @shop/buy\n  Scenario: buy\n    Given x\n"
        with Repository() as repo:
            repo.write({"spec/features/shop.feature": feature, "src/a.test.ts": "it('buys [spec: shop/buy]', () => {})\n",
                        "src/a.ts": "export const a = 1\n"})
            repo.commit()
            repo.write({"src/a.ts": "export const a = 2\n"})
            _, out = run(repo, "--base", "HEAD", "--rule", "project/adr-folder", "--rule", "testing/scenario-proved",
                         "--rule", "testing/gate-runs-bstack-lint", "--format", "json")
            self.assertEqual([], json.loads(out)["findings"])
            repo.write({"src/a.test.ts": "it('buys', () => {})\n"})
            _, out = run(repo, "--base", "HEAD", "--rule", "testing/scenario-proved", "--format", "json")
            self.assertEqual(["testing/scenario-proved"], [f["rule"] for f in json.loads(out)["findings"]])

    def test_every_change_answers_for_a_missing_pre_commit_hook(self):
        with Repository() as repo:
            repo.write({"src/a.ts": "export const a = 1\n"})
            repo.commit()
            repo.write({"src/a.ts": "export const a = 2\n"})
            _, out = run(repo, "--base", "HEAD", "--rule", "project/pre-commit-hook", "--format", "json")
            self.assertEqual(["project/pre-commit-hook"], [f["rule"] for f in json.loads(out)["findings"]])
            repo.write({".githooks/pre-commit": "uvx bstack-lint\n"})
            _, out = run(repo, "--base", "HEAD", "--rule", "project/pre-commit-hook", "--format", "json")
            self.assertEqual([], json.loads(out)["findings"])


class OpenApiSourceTests(unittest.TestCase):
    def test_the_contract_is_read_only_from_a_committed_document(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": "packs: [openapi]\nopenapi: {run: node print-openapi.js}\n"})
            repo.commit()
            code, _ = run(repo, "--all")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
