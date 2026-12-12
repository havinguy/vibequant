# Snapshots

Every raw data pull lives in its own dated folder here, for example `data/snapshots/20260101_source/`. The contents of each snapshot are gitignored
(only this file and each folder's `MANIFEST.sha256`, which holds hashes and names and no data, are tracked): raw vendor data is never committed or published.

## Rules
- A snapshot folder is **never edited and never overwritten**. A new pull goes into a new dated folder.
- Each folder carries a SHA-256 manifest (`MANIFEST.sha256`, one `<hash>  ./<relative path>` line per file, the format `shasum -a 256 -c` reads).
- Verify before any analysis; a changed, missing or unlisted file stops the run.
- Analysis reads from a snapshot, never from a live pull.

## With vibequant
```python
from vibequant.integrity import write_manifest, verify_manifest

write_manifest(
    "data/snapshots/20260101_source"
)  # writes MANIFEST.sha256 inside the folder; refuses to overwrite one
result = verify_manifest("data/snapshots/20260101_source/MANIFEST.sha256")
assert result.ok, result.report()  # MISSING / CHANGED / UNLISTED are listed by name
```

`shasum -a 256 -c MANIFEST.sha256` run inside the folder accepts the same file.

If new rows may be appended to a file that must otherwise stay as it was (a live logger, for example), use
`vibequant.integrity.check_prefix_unchanged` and `DataCap` to refuse a rewrite of the rows you already hold.
