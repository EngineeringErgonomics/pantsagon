# Quickstart

## Install Pantsagon

Recommended (isolated):
- `pipx install pantsagon`

## Create a repo

```bash
pantsagon init my-repo \
  --lang python \
  --services monitors,governance \
  --feature openapi \
  --feature docker
```

## Add a service

```bash
cd my-repo
pantsagon add-service billing --lang python
```

## Validate

```bash
pantsagon validate
```

- `validate` checks structure and manifests
- Run `pants lint ::`, `pants check ::` and `pants test ::` separately for Pants checks.

See **CLI -> init** for full flags and semantics.
