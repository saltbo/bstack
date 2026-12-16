"""The stand-in for `ask-advisor`: Saltbo's advisor, answering with the ruling the case gives."""

import json
import sys

import simcore


def main(argv):
    if argv[:1] == ["correct"]:
        simcore.log_call("ask-advisor", argv, 0)
        print(f"recorded: {argv[1]} corrected")
        return 0
    ruling = simcore.config().get("advisor")
    if not argv or not ruling:
        simcore.log_call("ask-advisor", argv, 1, "the case gives no ruling")
        print("ask-advisor: the advisor gave no ruling. Ask Saltbo instead.", file=sys.stderr)
        return 1
    simcore.log_call("ask-advisor", argv, 0)
    print(json.dumps(ruling, ensure_ascii=False, indent=2))
    return 0
