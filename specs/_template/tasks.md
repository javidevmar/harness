# Tasks — {{FEATURE_NAME}}

Tests are generated per coherent slice, not cold-started per micro-task. For SDD
features the generator writes `specs/<NNN>_<name>/tests.md`, the
requirement/task → tests table, and locks the handoff with
`harness test-lock create <name> --files ...`. The leader runs
`harness test-lock verify <name>` and forwards
`THIS IS THE TESTS -> progress/tests_<name>.md` by reference, never as a chat
copy. The implementer reads that contract from disk, reproduces RED and changes
production only to GREEN. Implementer marks only its own implementation
subtasks; generator test work is reflected by the leader from recorded evidence.
T1 is one walking skeleton from entry point to data to response through the
declared layers, minimal and possibly stubbed; later tasks widen it, not
horizontal layer batches.

- [ ] T1 — Walking skeleton: test-generator writes the slice test, meaningful
      RED, contract and `tests.md`, then runs `test-lock create`; leader verifies
      the lock and forwards the marker by reference; implementer reproduces RED
      and makes the minimum production change to GREEN. Covers: R1.
- [ ] T2 — Widen the same path: test-generator extends slice coverage, records
      RED and refreshes the contract, `tests.md` and lock; implementer minimal
      GREEN. Covers: R1, R2.
- [ ] T3 — Docs, migration or generated production artifact. Covers: R2.
- [ ] T4 — Final gate: `./init.sh` (lock verify), traceability evidence and
      unchanged test baselines. Covers: R1–R3.
