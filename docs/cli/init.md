# pantsagon init

Create a new monorepo.

```bash
pantsagon init <repo>
```

Common flags:

- `--lang python` (required in v1)
- `--services a,b` creates both services. Omitting this option creates a service named `service`.
- `--feature openapi` (repeatable)
- `--feature docker` (repeatable)
- `--strict`
- `--json`
- `--augmented-coding agents|claude|gemini|none`
