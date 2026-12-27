# Build reproducibility audit — Codex skill

Compare two explicitly selected, ordinary local build artifact trees. The read-only CLI produces deterministic relative-path JSON manifests and exact missing/extra/changed evidence. Each regular file has a SHA-256 content digest, size and permission mode; directories (including empty ones) have a type and mode. The manifest digest hashes canonical JSON sorted by keys, UTF-8 with ASCII escapes and no whitespace.

## Install and invoke

Clone this repository in a project, or copy `.agents/skills/build-reproducibility-audit/` into that project's `.agents/skills/`. Open a new Codex session:

> $build-reproducibility-audit Compare these two admitted build output directories with exact manifests. Report missing, extra and changed paths without modifying the originals.

See [official Codex skill locations](https://developers.openai.com/api/reference/cli) and [skill evaluation guide](https://developers.openai.com/blog/eval-skills).

## Reproduce the demo

Linux, Python 3.10+; standard library only. From the repo root:

```sh
python examples/make_demo.py /tmp/repro-audit-demo
python .agents/skills/build-reproducibility-audit/scripts/audit.py /tmp/repro-audit-demo/baseline /tmp/repro-audit-demo/identical
python .agents/skills/build-reproducibility-audit/scripts/audit.py /tmp/repro-audit-demo/baseline /tmp/repro-audit-demo/different
python -m unittest discover -s tests -v
```

The generator requires a nonexistent demo directory. The second comparison intentionally exits 1. It uses synthetic files only, no actual project builds.

## Scope and limits

Exit 0 MATCH; exit 1 DIFFERENT; exit 2 INVALID. Default per-tree limits: 10,000 entries, 128 MiB file bytes, depth 20. The options allow tightening these or increasing to capped maxima (100,000 entries, 1 GiB, depth 50). Nonrecursive path names are preserved exactly in escaped JSON. Symlinks and special files are rejected. Descriptor-relative no-follow traversal and before/after metadata checks reduce races; no atomic snapshot is promised. Use quiescent artifact directories, not concurrently updated ones. The implementation refuses detected cross-device traversal but is not a sandbox or proof of mount topology: same-device bind mounts, hard links, and hostile concurrent changes may not be distinguishable. It does not change bytes or modes, but normal filesystem access-time updates may occur.

The root container's mode, ownership, timestamps, ACLs, xattrs, signatures and sparse layout are not part of equivalence. The program cannot establish authenticated source provenance, toolchain equivalence, functional correctness, or real-device behavior. Stronger provenance requires independently recorded build inputs, commands, exit results and environment. The tool compares observed output trees only. No network, uploads, actual reproducible build claim or Codex model invocation.
