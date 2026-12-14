# AGENTS.md

This is Ivan Lagunov's personal Hugo site. Read `docs/architecture.md` before making changes.

## Principles

- **Secure by default.** Keep the strict CSP. Use no third-party scripts, iframes, fonts, trackers or hot-linked images; self-host everything. Let Hugo escape all external data. Never commit secrets.
- **Minimal.** Make the smallest change that solves the problem. Don't add frameworks or dependencies: use vanilla JS for the browser, the Python standard library for tooling, and Hugo built-ins for the build.
- **Few, focused tests.** Test what can realistically break or is security-relevant; the production build is the template test. Don't test every branch or handle inputs that can't occur.
- **Repo = what builds and runs the site.** Plus `docs/` for general architecture and design. Per-feature specs, plans, mockups and screenshots go in GitHub issues, never in the repo.
- **Keep docs current.** When the architecture changes, update `docs/architecture.md` in the same change.
- **Hardened CI.** Pin actions by commit SHA, verify downloaded tool checksums, and give each job only the permissions it needs. Pass untrusted input (issue text, titles) through `env:`, never inline in `run:`.

## Workflow

- `source` is the default branch. Work on a feature branch and reference the GitHub issue in commit messages.
- Before committing, check that `hugo --gc --minify` builds without errors or warnings, and run any tests that exist.
