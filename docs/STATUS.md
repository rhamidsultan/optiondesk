# Status

Update in every PR that changes what runs, what is covered, or work in progress. Newest first.

## Sprint 0 — delivery setup (started 30 Nov 2026)
- Repo bootstrapped: delivery docs, issue and PR templates, backlog-reviewer and test-designer agents, CI checks
  (secrets, PR title, lint, tests, traceability), 22 seed PBIs (8 sprint 0, 14 for v0.1 Foundations), refined over two backlog-reviewer rounds.
- Bootstrapped ahead of its PBI: the CI checks of S0-02 (file-name secret scan, PR title, lint, types, tests,
  traceability). The S0-02 PR adds the content scan and the self-tests.
- 1 Dec: bootstrap pushed (c5d726f, CI green); 22 PBIs seeded as issues #1–#22 (`backlog/issue-map.json`); the seeding
  script now uses GitHub's REST API.
- Nothing runs on any server yet. No staging server yet (PBI S0-06). No product code yet.
- Next: owner moves sprint-0 PBIs to Ready; S0-04 (environment guard) first.
