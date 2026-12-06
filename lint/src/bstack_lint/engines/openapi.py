"""The API contract, read from the OpenAPI document named by `openapi` in spec/lint.yaml: a committed file, or
`{run: <command>}` that prints it. A committed file lets a change be held only to the findings it adds.

assert: segments | plural-collections | no-verbs | canonical | no-version | no-generic-operations | query-names
| property-names | create | delete | merge-patch | problem-json | problem-no-code | unauthorized-challenge
| collection-envelope | order-by | preconditions | security | operation-id | request-id
"""

import json
import re
import subprocess

import yaml

KIND = "ratchet"
METHODS = ("get", "put", "post", "patch", "delete")
CAMEL = re.compile(r"^[a-z][A-Za-z0-9]*$")
KEBAB = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
PARAM = re.compile(r"^\{([^{}]+)\}$")
VERBS = frozenset(
    "accept action actions activate approve assign ban calculate cancel checkout clone close command commands "
    "confirm create deactivate delete disable dismiss enable execute generate get import list login logout open "
    "patch post publish put refresh reject reset restore retry revoke rotate run send start stop submit suspend "
    "sync trigger unban unlock unpublish update upload validate verify".split())
ROLES = frozenset("admin admins internal me my mine self mobile web desktop backoffice staff partner partners".split())
QUERY_VERBS = frozenset("action command do method operation version api-version api_version apiversion".split())
SORTS = frozenset("sort sortby sort_by sortBy order order_by orderby sortOrder".split())
UNCOUNTABLE = frozenset("account data media metadata music news people series settings cancellation".split())
OPERATION_ID = re.compile(r"^(list|get|create|replace|update|delete)[A-Z][A-Za-z0-9]*$")


def load(ctx):
    source = ctx.config.openapi
    if not source:
        return None, None
    if isinstance(source, dict) and source.get("run"):
        if ctx.repo.__class__.__name__ == "BaseRepo":
            return None, None
        result = subprocess.run(source["run"], shell=True, cwd=ctx.repo.root, capture_output=True, text=True)
        if result.returncode != 0:
            return {"__error__": (result.stdout + result.stderr).strip()[-400:]}, None
        return json.loads(result.stdout), None
    text = ctx.repo.read(source)
    if not text:
        return None, source
    return (json.loads(text) if source.endswith(".json") else yaml.safe_load(text)), source


class Document:
    def __init__(self, doc):
        self.doc = doc

    def deref(self, node, depth=0):
        while isinstance(node, dict) and "$ref" in node and depth < 20:
            target = self.doc
            for part in node["$ref"].lstrip("#/").split("/"):
                target = target.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(target, dict) else {}
            node, depth = target, depth + 1
        return node if isinstance(node, dict) else {}

    def operations(self):
        for path, item in (self.doc.get("paths") or {}).items():
            item = self.deref(item)
            shared = item.get("parameters") or []
            for method in METHODS:
                if method in item:
                    op = self.deref(item[method])
                    yield path, method, op, [self.deref(p) for p in shared + (op.get("parameters") or [])]

    def responses(self, op):
        return {str(code): self.deref(r) for code, r in (op.get("responses") or {}).items()}

    def headers(self, response):
        return {k.lower() for k in (response.get("headers") or {})}

    def json_schema(self, response):
        for media, body in (response.get("content") or {}).items():
            if "json" in media:
                return self.deref(body.get("schema") or {})
        return None

    def properties(self, schema, seen=None, depth=0):
        """Every property name reachable from a schema, with the schema path that reaches it."""
        seen = seen if seen is not None else set()
        if depth > 12 or not isinstance(schema, dict):
            return
        if "$ref" in schema:
            if schema["$ref"] in seen:
                return
            seen.add(schema["$ref"])
            yield from self.properties(self.deref(schema), seen, depth + 1)
            return
        for name, sub in (schema.get("properties") or {}).items():
            yield name
            yield from self.properties(sub, seen, depth + 1)
        for key in ("items", "additionalProperties"):
            if isinstance(schema.get(key), dict):
                yield from self.properties(schema[key], seen, depth + 1)
        for key in ("allOf", "oneOf", "anyOf"):
            for sub in schema.get(key) or []:
                yield from self.properties(sub, seen, depth + 1)


def segments(path):
    return [s for s in path.split("/") if s]


def is_collection(path):
    parts = segments(path)
    return bool(parts) and not PARAM.match(parts[-1])


def run(rule, ctx):
    doc, file = load(ctx)
    if doc is None:
        return
    if "__error__" in doc:
        yield ctx.finding(rule, f"The OpenAPI document could not be produced: {doc['__error__']}")
        return
    d = Document(doc)
    what = rule.check["assert"]
    prefix = set(ctx.config.openapi_prefix)

    def found(message):
        return ctx.finding(rule, f"{rule.message} {message}", path=file)

    if what in ("segments", "plural-collections", "no-verbs", "canonical", "no-version", "no-generic-operations"):
        for path in (doc.get("paths") or {}):
            parts = segments(path)
            for index, part in enumerate(parts):
                if part in prefix and index == 0:
                    continue
                param = PARAM.match(part)
                if what == "segments" and ((param and not CAMEL.match(param.group(1))) or (not param and not KEBAB.match(part))):
                    yield found(f"`{part}` in {path}")
                elif param:
                    continue
                elif what == "no-verbs" and part in VERBS:
                    yield found(f"`{part}` in {path}")
                elif what == "canonical" and part in ROLES:
                    yield found(f"`{part}` in {path}")
                elif what == "no-version" and re.match(r"^v\d+$", part, re.I):
                    yield found(f"`{part}` in {path}")
                elif what == "no-generic-operations" and part == "operations":
                    yield found(path)
                elif what == "plural-collections" and index + 1 < len(parts) and PARAM.match(parts[index + 1]) \
                        and not part.endswith("s") and part not in UNCOUNTABLE:
                    yield found(f"`{part}` in {path}")
        return

    if what == "property-names":
        names = set()
        for _, _, op, _ in d.operations():
            body = op.get("requestBody")
            schemas = [d.json_schema(d.deref(body))] if body else []
            schemas += [d.json_schema(r) for r in d.responses(op).values()]
            for schema in schemas:
                names.update(d.properties(schema or {}))
        for name in sorted(names):
            if not CAMEL.match(name):
                yield found(f"`{name}`")
        return

    ids = {}
    global_security = doc.get("security")
    for path, method, op, params in d.operations():
        where = f"{method.upper()} {path}"
        responses = d.responses(op)
        if what == "query-names":
            for p in params:
                if p.get("in") == "query" and (not CAMEL.match(p.get("name", "")) or p.get("name", "").lower() in QUERY_VERBS):
                    yield found(f"`{p.get('name')}` on {where}")
        elif what == "order-by":
            for p in params:
                if p.get("in") == "query" and p.get("name") in SORTS:
                    yield found(f"`{p.get('name')}` on {where}")
        elif what == "create" and method == "post" and is_collection(path):
            created = responses.get("201")
            if not created:
                yield found(f"{where} does not answer 201.")
            elif "location" not in d.headers(created):
                yield found(f"{where} answers 201 without Location.")
        elif what == "delete" and method == "delete":
            if not any(c == "204" for c in responses) or any(c.startswith("2") and c != "204" for c in responses):
                yield found(where)
        elif what == "merge-patch" and method == "patch" and op.get("requestBody"):
            media = set((d.deref(op["requestBody"]).get("content") or {}))
            if media != {"application/merge-patch+json"}:
                yield found(f"{where} accepts {', '.join(sorted(media)) or 'nothing'}.")
        elif what == "problem-json":
            for code, response in responses.items():
                media = set(response.get("content") or {})
                if (code[0] in "45" or code == "default") and media and media != {"application/problem+json"}:
                    yield found(f"{code} of {where} is {', '.join(sorted(media))}.")
        elif what == "problem-no-code":
            for code, response in responses.items():
                if code[0] in "45" or code == "default":
                    names = set(d.properties(d.json_schema(response) or (response.get("content") or {}).get(
                        "application/problem+json", {}).get("schema") or {}))
                    if "code" in names:
                        yield found(f"{code} of {where}")
        elif what == "unauthorized-challenge" and "401" in responses:
            if "www-authenticate" not in d.headers(responses["401"]):
                yield found(where)
        elif what == "collection-envelope" and method == "get" and is_collection(path):
            schema = d.json_schema(responses.get("200", {}))
            if schema is None:
                continue
            props = set((schema.get("properties") or {}))
            if schema.get("type") == "array":
                yield found(f"{where} returns a bare array.")
            elif "items" in props and "pagination" not in props:
                yield found(f"{where} returns items without pagination.")
        elif what == "preconditions" and not is_collection(path):
            item = d.deref(doc["paths"][path])
            if not any(m in item for m in ("put", "patch")):
                continue
            if method in ("put", "patch", "delete") and not any(
                    p.get("in") == "header" and p.get("name", "").lower() == "if-match" for p in params):
                yield found(f"{where} takes no If-Match.")
            if method == "get" and "etag" not in d.headers(responses.get("200", {})):
                yield found(f"{where} returns no ETag.")
        elif what == "security" and op.get("security") is None and global_security is None:
            yield found(where)
        elif what == "operation-id":
            op_id = op.get("operationId")
            if not op_id or not OPERATION_ID.match(op_id):
                yield found(f"`{op_id}` on {where}")
            elif op_id in ids:
                yield found(f"`{op_id}` on {where} is also on {ids[op_id]}")
            ids.setdefault(op_id, where)
        elif what == "request-id":
            missing = [c for c, r in responses.items() if "request-id" not in d.headers(r)]
            if missing:
                yield found(f"{where} ({', '.join(missing)})")
