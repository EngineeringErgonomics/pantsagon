# CLI overview

v1 commands:

- `pantsagon init`
- `pantsagon add-service`
- `pantsagon validate`

All commands support structured diagnostics and stable exit codes.

## Generated files

`init` and `add-service` check all planned paths before copying files into the
repository. Use ordinary directories and regular files. A symbolic link, directory
junction or conflicting file type at a generated path stops the commit with exit
code 3. Use `--json` for the `WORKSPACE_COMMIT_FAILED` diagnostic. Links elsewhere in
the repository are left alone.

Each file is replaced atomically. Run one generator at a time in a workspace
you control and use trusted packs. These checks do not isolate Copier or pack hooks.

## Recover from an interrupted write

If a write fails or you interrupt a commit with Ctrl+C, Pantsagon tries to
restore the original files and remove new output. If any of those steps fail,
it keeps the backup directory and reports `WORKSPACE_ROLLBACK_INCOMPLETE` with
exit code 3.

1. Pause generation and check the paths in the error. In JSON output,
   `details.failed_operations` lists the action, relative path and error type.
2. For each failed restore, compare the current file with its original under
   `details.backup_dir`. The paths match the repository layout. Resolve any
   permission or space issues, then copy the original back to the same path.
3. Review any files and directories that Pantsagon could not remove. Keep
   unrelated files and remove only the unwanted generated output.
4. Check your changes and `.pantsagon.toml` before you retry. Keep the backup
   out of version control and discard it only after verifying recovery.
