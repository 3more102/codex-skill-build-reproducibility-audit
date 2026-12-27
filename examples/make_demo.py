"""Create original synthetic artifact fixtures in a new directory only."""
from pathlib import Path
import sys

root=Path(sys.argv[1])
root.mkdir(parents=False,exist_ok=False)
for tree in ("baseline","identical","different"):
    p=root/tree
    p.mkdir(mode=0o755)
    (p/"empty").mkdir(mode=0o755)
    (p/"bundle").mkdir(mode=0o755)
    for name,content in [("bundle/alpha.txt",b"demo artifact alpha\n"),("bundle/beta.bin",b"demo binary\x00\x01")]:
        f=p/name
        f.write_bytes(content)
        f.chmod(0o644)
    (p/"empty").chmod(0o755)
    (p/"bundle").chmod(0o755)
p=root/"different"
(p/"bundle/alpha.txt").write_bytes(b"demo artifact omega\n")
(p/"bundle/beta.bin").unlink()
(p/"extra.txt").write_text("new synthetic artifact\n")
(p/"extra.txt").chmod(0o644)
