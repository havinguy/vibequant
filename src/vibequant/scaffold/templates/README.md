# {{TITLE}}

Scaffolded {{DATE}} by `vibequant init`. Start with `CLAUDE.md` (house rules) and `docs/preregistration-v1.md`.

One-time setup in a fresh clone:

```
pip install pre-commit      # and install vibequant (it provides the `vibequant` command)
pre-commit install
```

Checks you can run at any time (they only report, they never write):

```
vibequant check claims   # every row of CLAIMS_REGISTER.md has a valid status, a CI and existing evidence files
vibequant check locks    # a locked pre-registration changed only with a new dated deviation row
```
