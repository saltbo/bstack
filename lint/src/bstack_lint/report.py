import json

MARK = {"error": "✖ error", "warning": "▲ warn ", "info": "ℹ info "}


def summary(result) -> dict:
    count = {"error": 0, "warning": 0, "info": 0, "review": 0, "waived": 0}
    for f in result["findings"]:
        if f.status == "open":
            count[f.level] += 1
        else:
            count[f.status] += 1
    return count


def failed(result) -> bool:
    return summary(result)["error"] > 0


def as_json(result) -> str:
    return json.dumps({
        "mode": result["mode"], "base": result["base"], "rules": result["rules"], "summary": summary(result),
        "findings": [f.to_dict() for f in result["findings"]],
    }, indent=2, ensure_ascii=False)


def as_text(result) -> str:
    lines = []
    open_ = [f for f in result["findings"] if f.status == "open"]
    review = [f for f in result["findings"] if f.status == "review"]
    for f in open_:
        where = f"{f.path}:{f.line}" if f.path and f.line else (f.path or "repository")
        head = f"{MARK[f.level]}  {f.rule}  {where}"
        lines.append(head + (f"  ← {f.source}" if f.source else ""))
        lines += ["         " + m for m in f.message.splitlines()]
        if f.fix:
            lines.append("         fix: " + f.fix)
    if review:
        lines.append("")
        lines.append("For a reader to judge (each one is fixed, or answered in the report):")
        for f in review:
            lines.append(f"  ? {f.rule}  ← {f.source}" + (f"  ({f.reason})" if f.reason else ""))
            lines += ["    " + m for m in f.message.splitlines()]
    s = summary(result)
    scope = f"changes since {result['base'][:12]}" if result["mode"] == "changed" else "whole repository"
    lines.append("")
    lines.append(f"{s['error']} errors, {s['warning']} warnings, {s['info']} info, {s['review']} to judge, "
                 f"{s['waived']} waived · {result['rules']} rules · {scope}")
    return "\n".join(lines)
