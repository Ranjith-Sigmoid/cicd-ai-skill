# Seed case

The workshop asks each skill to name the delivered project its validator came from, so
the library traces back to real work.

**Status: to be filled.** The seed case comes from a delivered project in Siva's dataops
central folder. It hasn't been added yet.

When it arrives, record:

| Field | Value |
|---|---|
| Project | |
| Repository / workflow file | |
| What went wrong (or what the gate would have caught) | |
| Which rule catches it | |
| Fixture added | `assets/fixtures/seed-case.yml` |

Then add a line to `scripts/run_eval.sh` that expects the right GATE rule (or actionlint)
to reject `assets/fixtures/seed-case.yml`.

Until then, the validator is seeded from the station card's worked example (a deploy
job that lost its `needs:` line) and from the fixtures in `assets/fixtures/`.
