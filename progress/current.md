# Current session

- **Feature in progress:** _none_ — the harness core is complete and no feature
  is active.
- **Started:** 2026-10-31
- **Agent:** leader

## Plan

1. Link the harness into the first target repository:
   `bin/harness init /path/to/project --name project`.
2. Fill the target's `.agents/*.md` docs and `harness.config.json` checks.
3. Change the harness itself only through features in this repo; run
   `./init.sh` before closing.

## Bitácora

- Harness core, installer, validator, schemas and self-test generated.
  `./init.sh` is the verification gate.
- The self-test covers link mode, vendor mode and the `sdd: true` spec gate.

## Next step

- Link the harness into the first target project and run `./init.sh` there.
