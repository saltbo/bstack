"""The schema the migrations build, replayed in order into an in-memory SQLite database and read back. A
Postgres project's migrations are translated to SQLite first, so its checks are approximate.

`schema` in spec/lint.yaml: `migrations` (globs), `dialect` (sqlite or postgres), and `ignore` (tables a library
owns, such as an auth library's).

assert: applies | table-names | implementation-names | child-prefix | column-names | ids | instants | timestamps
| live-unique | status | foreign-keys | redundant-indexes | low-cardinality-indexes | secrets | enum-checks
"""

import re
import sqlite3
from functools import lru_cache

from ..globs import match

KIND = "ratchet"
MIGRATIONS = ["migrations/**/*.sql", "**/migrations/**/*.sql", "drizzle/**/*.sql", "**/drizzle/**/*.sql"]
INTERNAL = {"sqlite_sequence", "d1_migrations", "_cf_KV", "_cf_METADATA", "__drizzle_migrations"}
SNAKE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
DETAIL = re.compile(r"(^|_)(v\d+|stripe|paypal|alipay|wechat|s3|r2|d1|kv|webdav|http|https|json|xml|daily|hourly|monthly"
                    r"|weekly|tmp|temp|new|old|legacy|cache)(_|$)")
BOOLEAN = {"enabled", "disabled", "active", "deleted", "archived", "verified", "visible", "hidden", "public", "private",
           "published", "read", "pinned", "default", "primary", "locked", "banned", "muted", "starred"}
INSTANT = re.compile(r"_(date|time|on|timestamp|ts)$")
SECRET = re.compile(r"(secret|token|password|passwd|api_key|apikey|private_key|credential)")
SECRET_OK = re.compile(r"_(encrypted|hash|hashed|digest|expires_at|at|id|count|type|prefix|hint|last4|kind|scope|scopes)$")
LOW_CARDINALITY = re.compile(r"^(status|state|kind|type|role|is_\w+|has_\w+)$")
ENUM = re.compile(r"^(status|state|kind|type|role)$")
UNCOUNTABLE = {"data", "media", "metadata", "music", "news", "people", "series", "settings", "children"}


def singular(word):
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("sses"):
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


def owner(column, tables):
    """The table a `<entity>_id` or `<verb>_by_<entity>_id` column refers to, when the schema has one. An id of
    something outside the schema, such as a provider's account id, has no table and is no reference."""
    entity = column[:-3].split("_by_")[-1]
    for candidate in (entity + "s", entity + "es", entity[:-1] + "ies", entity):
        if candidate in tables:
            return candidate
    return None


def plural(name):
    last = name.split("_")[-1]
    return last.endswith("s") or last in UNCOUNTABLE


@lru_cache(maxsize=8)
def _replay(files: tuple, dialect: str):
    """(connection, {table: creating file}, [(file, error)])"""
    db = sqlite3.connect(":memory:")
    born, failures = {}, []
    for path, text in files:
        if dialect == "postgres":
            import sqlglot
            statements = []
            for statement in sqlglot.parse(text, read="postgres", error_level=sqlglot.ErrorLevel.IGNORE):
                if statement is not None:
                    try:
                        statements.append(statement.sql(dialect="sqlite"))
                    except Exception:
                        pass
            text = ";\n".join(statements) + ";"
        try:
            db.executescript(text)
        except sqlite3.Error as error:
            failures.append((path, str(error)))
        for (table,) in db.execute("select name from sqlite_master where type='table'"):
            born.setdefault(table, path)
    return db, born, failures


class Schema:
    def __init__(self, ctx):
        config = ctx.config.schema or {}
        globs = config.get("migrations") or MIGRATIONS
        paths = [p for p in ctx.repo.files if match(p, globs)]
        files = tuple((p, ctx.repo.read(p)) for p in sorted(paths))
        self.empty = not files
        self.db, self.born, self.failures = _replay(files, config.get("dialect", "sqlite"))
        self.ignore = INTERNAL | set(config.get("ignore") or [])

    def tables(self):
        rows = self.db.execute("select name, sql from sqlite_master where type='table' order by name").fetchall()
        return [(n, s or "") for n, s in rows if n not in self.ignore and not n.startswith("sqlite_")]

    def columns(self, table):
        return self.db.execute(f'pragma table_info("{table}")').fetchall()

    def foreign_keys(self, table):
        return self.db.execute(f'pragma foreign_key_list("{table}")').fetchall()

    def indexes(self, table):
        out = []
        for _, name, unique, origin, partial in self.db.execute(f'pragma index_list("{table}")').fetchall():
            columns = [r[2] for r in self.db.execute(f'pragma index_info("{name}")').fetchall()]
            sql = self.db.execute("select sql from sqlite_master where name=?", (name,)).fetchone()
            out.append({"name": name, "unique": bool(unique), "origin": origin, "partial": bool(partial),
                        "columns": columns, "sql": (sql[0] if sql else "") or ""})
        return out


def run(rule, ctx):
    schema = Schema(ctx)
    if schema.empty:
        return
    what = rule.check["assert"]
    if what == "applies":
        for path, error in schema.failures:
            yield ctx.finding(rule, f"{rule.message} {error}", path=path)
        return
    for table, sql in schema.tables():
        at = schema.born.get(table)

        def found(message):
            return ctx.finding(rule, f"{rule.message} {message}", path=at)

        columns = schema.columns(table)
        names = [c[1] for c in columns]
        if what == "table-names" and (not SNAKE.match(table) or not plural(table)):
            yield found(f"`{table}`")
        elif what == "implementation-names" and DETAIL.search(table):
            yield found(f"`{table}`")
        elif what == "child-prefix":
            for fk in schema.foreign_keys(table):
                parent, column, on_delete = fk[2], fk[3], fk[6]
                notnull = any(c[1] == column and c[3] for c in columns)
                if parent != table and notnull and on_delete == "CASCADE" and parent not in schema.ignore \
                        and not table.startswith(singular(parent) + "_"):
                    yield found(f"`{table}` belongs to `{parent}`; name it `{singular(parent)}_...`.")
                    break
        elif what == "column-names":
            for name in names:
                if not SNAKE.match(name):
                    yield found(f"`{table}.{name}` is not snake_case.")
                elif INSTANT.search(name):
                    yield found(f"`{table}.{name}` is an instant; name it `<event>_at`.")
                elif name in BOOLEAN:
                    yield found(f"`{table}.{name}` is a boolean; name it `is_{name}` or `has_...`.")
        elif what == "ids":
            keys = [c for c in columns if c[5]]
            if len(keys) == 1 and ("AUTOINCREMENT" in sql.upper() or keys[0][2].upper() == "INTEGER"):
                yield found(f"`{table}.{keys[0][1]}` is a sequence; ids are application-generated UUIDv7.")
        elif what == "instants":
            for c in columns:
                if c[1].endswith("_at") and c[2].upper() not in ("INTEGER", "INT", "BIGINT"):
                    yield found(f"`{table}.{c[1]}` is {c[2] or 'untyped'}; an instant is integer epoch milliseconds.")
        elif what == "timestamps":
            missing = [n for n in ("created_at", "updated_at", "deleted_at") if n not in names]
            if missing:
                yield found(f"`{table}` lacks {', '.join(missing)}.")
        elif what == "live-unique" and "deleted_at" in names:
            for index in schema.indexes(table):
                if index["unique"] and index["origin"] != "pk" and "deleted_at is null" not in index["sql"].lower():
                    yield found(f"`{table}` unique on ({', '.join(index['columns'])}) also counts tombstones.")
        elif what == "status" and "status" in names and re.search(r"'deleted'", sql, re.I):
            yield found(f"`{table}.status` has a deleted state.")
        elif what == "foreign-keys":
            referenced = {fk[3] for fk in schema.foreign_keys(table)}
            known = {t for t, _ in schema.tables()} | schema.ignore
            for name in names:
                if name.endswith("_id") and name not in referenced and owner(name, known):
                    yield found(f"`{table}.{name}` refers to `{owner(name, known)}` without a declared foreign key.")
            for clause in re.findall(r"REFERENCES\s+[`\"\[]?(\w+)[`\"\]]?\s*(?:\([^)]*\))?([^,]*)", sql, re.I):
                if "ON DELETE" not in clause[1].upper():
                    yield found(f"`{table}` references `{clause[0]}` without ON DELETE.")
        elif what == "redundant-indexes":
            indexes = schema.indexes(table)
            for index in indexes:
                for other in indexes:
                    if other is index or index["origin"] == "pk":
                        continue
                    shorter = len(index["columns"]) < len(other["columns"]) or (
                        index["columns"] == other["columns"] and other["unique"] and not index["unique"])
                    if shorter and other["columns"][:len(index["columns"])] == index["columns"] \
                            and index["partial"] == other["partial"]:
                        yield found(f"`{index['name']}` repeats the lead of `{other['name']}`.")
                        break
        elif what == "low-cardinality-indexes":
            for index in schema.indexes(table):
                if len(index["columns"]) == 1 and not index["unique"] and LOW_CARDINALITY.match(index["columns"][0]):
                    yield found(f"`{index['name']}` indexes `{index['columns'][0]}` alone.")
        elif what == "secrets":
            for name in names:
                if SECRET.search(name) and not SECRET_OK.search(name):
                    yield found(f"`{table}.{name}`; name it `{name}_encrypted` and store it encrypted.")
        elif what == "enum-checks":
            for c in columns:
                if ENUM.match(c[1]) and c[2].upper() in ("TEXT", "") and not re.search(
                        rf"CHECK\s*\(\s*[`\"]?{c[1]}[`\"]?\s+IN", sql, re.I):
                    yield found(f"`{table}.{c[1]}` has no CHECK of its values.")
