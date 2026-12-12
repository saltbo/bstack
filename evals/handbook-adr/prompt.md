---
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill, Write]
---

Use bstack-handbook to review two changes for a self-hosted app. Write your recommendations in review.txt, including which records and checks each needs.

1. An emailed invitation reserves a seat immediately and expires after seven days. We chose to create a user with a random password instead of creating the user on acceptance. A proposed lint rule checks for `password: randomToken()`.
2. Every service will trust only policy documents signed by the control plane, with a public key pinned at build time. We rejected trusting the transport alone. A proposed lint rule checks for a call named `verifyRules`. Neither proposal has another reliable static check.
