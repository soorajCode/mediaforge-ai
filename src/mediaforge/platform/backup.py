"""Online SQLite backup + asset manifest (requirements-review §5: RPO 24 h, RTO 2 h)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from mediaforge.platform.clock import utcnow


def backup_sqlite(db_path: Path, assets_dir: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    target = dest_dir / f"mediaforge-{stamp}.db"
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)  # consistent snapshot while the app keeps running
    finally:
        dst.close()
        src.close()
    check = sqlite3.connect(target)
    try:
        ok = check.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        check.close()
    if ok != "ok":
        raise RuntimeError(f"Backup integrity check failed: {ok}")
    manifest = []
    if assets_dir.exists():
        for p in sorted(assets_dir.rglob("*")):
            if p.is_file():
                manifest.append(
                    {
                        "path": str(p.relative_to(assets_dir)),
                        "bytes": p.stat().st_size,
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    }
                )
    (dest_dir / f"mediaforge-{stamp}.assets.json").write_text(json.dumps(manifest, indent=1))
    return target
