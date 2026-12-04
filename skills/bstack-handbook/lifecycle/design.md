---
id: design
version: 4
audience: worker
applies: all
---

# Design

Principles that hold for any design. The conventions for each area are in [openapi](openapi.md), [database](database.md), [backend](backend.md), and [frontend](frontend.md).

## Decisions

- **Design for the end state.** Do not justify a design with "for now", and do not ship a cut-down "V1". (2026-08-28)
- **Keep it simple.** Fewer tables, fields, options, and abstractions. Do not add complexity for rare cases or for needs nobody has stated. Leave a manual exit for the rare case. (repeated)
- **Standards over custom.** Integrate through standard protocols such as OIDC and OAuth exactly as specified. API rules rest on RFCs, not habit. (2026-08-02)
- **Get the data model right first.** A flawed base makes everything built on it need rework. (2026-10-19)
- **The product's name appears in few places.** Code, identifiers, packages, modules, routes, tables, environment variables, and file names say what a part is, such as `app`, `server`, `client`, or `api`, not what the product or project is called. The name is written only where a user or another system sees it, such as the displayed title, the domain, the published package or image, and the README. A rename then touches those few places instead of the whole codebase. (2026-12-04)
