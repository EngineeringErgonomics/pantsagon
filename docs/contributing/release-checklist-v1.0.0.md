# v1.0.0 release checklist

The release owner records the candidate commit, Python version, PEX checksum,
test results and rollback location before deciding whether to publish. Run these
checks on the same candidate you intend to distribute.

## Go or no-go

- [ ] Confirm the version in `pyproject.toml` and the generated lock. Check the
  release notes and CLI documentation against the candidate.
- [ ] Confirm CI passed for the candidate. Run `PANTSAGON_DETERMINISTIC=1 pants test ::`
  and the four bundled pack checks with
  `PYTHONPATH=services/pantsagon/src python -m pantsagon.tools.validate_packs --bundled`.
- [ ] Verify the workload and recovery checks below. No original files may change
  after successful rollback. Each concurrent job must write only its own repository.
- [ ] Regenerate schema and diagnostic references, check the diff for unexpected
  changes and run `mkdocs build --strict`.
- [ ] Build the PEX and run the smoke test outside the source tree. Preserve the
  previous working CLI and its matching packs, checksums and runtime instructions
  if replacing an existing installation.
- [ ] Check a copy of a representative existing repository with the candidate.
  Compare its lock, service files and contracts to a clean snapshot. Confirm that
  the snapshot can be restored without losing unrelated edits.

**Hold the release** if a required check fails, evidence is missing, or the
rollback rehearsal cannot restore the snapshot. Record the failed command, exit
code and diagnostic. Publish only after all checks pass and the release owner
approves. Then tag the approved commit, publish the notes and verify the
versioned documentation and `latest` link.

## Workload and recovery rehearsal

The following tests use temporary directories and require no production data.

```sh
pants test \
  services/pantsagon/tests/adapters/test_workspace_batch.py \
  services/pantsagon/tests/adapters/test_workspace_atomic.py \
  services/pantsagon/tests/entrypoints/test_cli_workload.py \
  services/pantsagon/tests/entrypoints/test_cli_recovery.py
```

- The batch writes 128 files of 4 KiB across eight services. Half replace existing
  files. Interrupting the final write must restore the complete original file set,
  preserve handwritten notes and leave no transaction directories. The retry must
  produce all expected bytes.
- Two independent processes initialise repositories in parallel, add services
  and validate each result. Each repository must keep its own service names,
  Dockerfiles, contracts and edited README. Use only one writer per repository.
- An interrupted commit must restore the original files. If an individual restore
  fails, the CLI must return exit code 3, report the recovery location and keep
  the backup. The test copies the original lock back and repeats generation.

## Packaged CLI smoke test

Run in a clean shell with a supported Python interpreter on the path. Use a new
temporary directory for each run. Keep it for inspection if a step fails.

```sh
set -eu
pants package services/pantsagon:cli
candidate="$PWD/dist/services.pantsagon/cli.pex"
sha256sum "$candidate"
trial="$(mktemp -d)"
(
  unset PANTS_BUILDROOT PYTHONPATH
  cd "$trial"
  "$candidate" init demo --lang python --services orders-api --feature openapi --feature docker --json
  cd demo
  "$candidate" add-service orders-worker --json
  "$candidate" validate --strict --json
  test -f services/orders-api/Dockerfile
  test -f shared/contracts/openapi/orders-worker.yaml
)
```

Expect exit code 0 and empty diagnostics for each command. Confirm that the
lock lists both services exactly once.

## Roll back an installation

1. Pause generation if a command leaves unexpected changes or validation fails.
   Save the failing version, diagnostic and workspace diff. Keep backups private.
2. Restore the previous approved CLI and matching pack set from their recorded
   location. Verify their checksums before resuming use. If this is the first
   installation, leave generation paused and withdraw the candidate.
3. Follow [interrupted write recovery](../cli/index.md#recover-from-an-interrupted-write)
   for an incomplete rollback. For a completed generation, compare against the
   pre-run snapshot and restore only the affected files and lock. Switching CLI
   versions alone does not undo generated files.
4. Compare the restored repository against the snapshot, then repeat the smoke
   test in a separate temporary directory with the previous approved version.
   Resume generation only after the owner confirms the results.
