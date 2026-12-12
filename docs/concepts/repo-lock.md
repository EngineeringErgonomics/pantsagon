# Repo lock: .pantsagon.toml

`.pantsagon.toml` is the single source of truth for:

- tool version
- selected packs (id/version/source)
- selected features and services
- resolved answers passed to the renderer
- strictness settings

In v1:

- pack versions are pinned and never auto-upgraded
- `add-service` preserves the primary service in `resolved.answers` and adds the new package to `resolved.answers.service_packages`

## Existing repositories

Run `pantsagon validate` after upgrading. Older releases could record multiple service names while rendering only the first service. If a service was never created, remove just its name from `selection.services` and run `pantsagon add-service <name> --lang python`. Restore accidentally deleted services from version control.

Adding a service leaves existing source files, `pants.toml`, and CI workflows in place. To adopt the updated Pants and Docker templates, generate a separate repository with the same services and features, then compare its configuration and BUILD files with yours. Docker entrypoints now live under `services/<name>/src/<package>/entrypoints/main.py`. Keep any custom startup logic when moving the file.
