"""Answers review items with a model behind an OpenAI-compatible chat completions endpoint.

BSTACK_LINT_MODEL_URL is the endpoint, BSTACK_LINT_MODEL the model, and BSTACK_LINT_MODEL_KEY an optional bearer
key. A verdict of fails becomes warnings at the places the model names, holds removes the item, and anything
else, a failed request included, leaves the item for a reader.
"""

import json
import os
import urllib.request

from .model import ConfigError, Finding

FILE_LIMIT, TOTAL_LIMIT, FILES = 12_000, 60_000, 20
SYSTEM = (
    "You review a code change against one rule of a team's handbook. Judge only that rule, only in the code shown. "
    "Answer with JSON: {\"verdict\": \"holds\" | \"fails\" | \"unclear\", \"violations\": [{\"path\": str, "
    "\"line\": int | null, \"reason\": str}]}. A violation quotes or names the code that breaks the rule. When you "
    "cannot tell from what is shown, answer unclear."
)


def endpoint():
    url, model = os.environ.get("BSTACK_LINT_MODEL_URL"), os.environ.get("BSTACK_LINT_MODEL")
    if not url or not model:
        raise ConfigError("--judge needs BSTACK_LINT_MODEL_URL and BSTACK_LINT_MODEL")
    return url, model, os.environ.get("BSTACK_LINT_MODEL_KEY")


def material(ctx, files):
    parts, total = [], 0
    for path in files[:FILES]:
        if ctx.base:
            text = ctx.repo.git("diff", "--no-color", "-U20", ctx.base, "--", path, check=False) or ctx.repo.read(path)
            label = "diff"
        else:
            text, label = ctx.repo.read(path), "file"
        text = text[:FILE_LIMIT]
        if total + len(text) > TOTAL_LIMIT:
            break
        total += len(text)
        parts.append(f"=== {label}: {path} ===\n{text}")
    return "\n\n".join(parts)


def ask(url, model, key, prompt):
    body = json.dumps({"model": model, "temperature": 0, "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=body.encode(), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=180) as response:
        content = json.loads(response.read())["choices"][0]["message"]["content"]
    start, end = content.find("{"), content.rfind("}")
    return json.loads(content[start:end + 1])


def judge(findings, ctx):
    url, model, key = endpoint()
    out = []
    for finding in findings:
        if finding.status != "review" or not finding.files:
            out.append(finding)
            continue
        rule = ctx.rules[finding.rule]
        prompt = f"Rule {rule.id} ({rule.source}): {rule.message}\n\n{material(ctx, finding.files)}"
        try:
            answer = ask(url, model, key, prompt)
        except Exception as error:
            finding.reason = f"the model did not answer: {error}"
            out.append(finding)
            continue
        verdict = answer.get("verdict")
        if verdict == "holds":
            continue
        if verdict == "fails" and answer.get("violations"):
            for v in answer["violations"]:
                out.append(Finding(rule=rule.id, level="warning", message=f"{v.get('reason', '').strip()} (judged by {model})",
                                   source=rule.source, path=v.get("path"), line=v.get("line"), fix=rule.fix))
            continue
        finding.reason = f"{model} could not tell"
        out.append(finding)
    return out
