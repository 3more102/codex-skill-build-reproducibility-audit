---
name: build-reproducibility-audit
description: Compare two explicitly admitted local build artifact directory trees with bounded SHA-256 manifests, exact missing/extra/changed paths, and byte/mode reproducibility evidence. Use after two isolated builds or to audit supplied artifact directories; not for whole-machine scans, remote archives, or physical verification.
---

# Build reproducibility audit

1. Confirm which two local **artifact output directories** the user permits reading, plus the definition of reproducibility. Never scan the home directory, credentials, unrelated repositories or caches. This check does not need network access or publication.
2. If the user wants to establish reproducible builds, execute the project's actual build in two distinct empty output directories, only using permitted source, dependencies and toolchains. Record revision, tool versions, exact commands, input checksums where relevant, environment controls and exit results. Compare the complete intended artifact outputs, not a hand-picked list. Ensure writers have finished; do not claim a stable snapshot from actively changing files. Never delete outputs to force a clean build without authorization.
3. Run the bundled read-only checker:
   `python path/to/build-reproducibility-audit/scripts/audit.py first-build second-build`.
   Optional bounds: `--max-entries 10000 --max-bytes 134217728 --max-depth 20` (defaults, per tree). The checker accepts distinct non-overlapping local roots and ordinary regular files/directories only, rejecting symlinks, special entries, crossing filesystems and detected changes during scanning. It hashes raw file bytes and compares relative path, type, size, SHA-256 and file/directory permission mode; directory entries include empty directories. The root's metadata is excluded. Modification times and ownership are deliberately excluded from equivalence.
4. Exit 0/MATCH means both admitted trees' observed manifests match and contain regular artifacts. Exit 1/DIFFERENT identifies missing, extra or changed paths. Exit 2/INVALID means an input or bound prevented trustworthy comparison or no regular artifact was observed. Do not silently omit unsupported entries, overwrite files or retry with weaker guards.
5. Inspect mismatch evidence without altering original files. Report exact manifest digests, missing/extra/changed paths and concrete reasons (e.g. bytes, mode, entry type). If a non-bitwise encoding is expected, explain its reason and use a separately justified comparison, retaining the raw mismatch. Avoid uploading manifests that contain sensitive names.
6. A match is a bounded comparison of supplied observed files, not proof builds used the same source or toolchain. It does not guarantee a coherent filesystem snapshot under concurrent writes, authenticated provenance, security, semantics, hardware or physical operation. If actual builds were not run, state that explicitly.

Use `examples/make_demo.py` for synthetic demonstration only. It creates fixtures in a new caller-selected path and never touches existing build outputs.
