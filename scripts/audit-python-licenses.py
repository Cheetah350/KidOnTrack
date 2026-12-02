#!/usr/bin/env python3
"""Read-only inventory of installed Python distribution metadata; no imports of dependencies."""
import hashlib
import importlib.metadata as metadata
import json
import platform
from pathlib import PurePosixPath

def describe(dist):
    meta = dist.metadata
    files = sorted(dist.files or (), key=str)
    declared = set(meta.get_all("License-File") or ())
    notices = []
    native = []
    for entry in files:
        name = str(entry).replace("\\", "/")
        path = PurePosixPath(name)
        leaf = path.name.lower()
        if (leaf.startswith(("license", "licence", "copying", "notice", "copyright"))
                or any(name.endswith("/" + item) or name == item for item in declared)):
            try:
                local = dist.locate_file(entry)
                if local.is_file():
                    notices.append({"path": name, "sha256": hashlib.sha256(local.read_bytes()).hexdigest()})
            except OSError:
                notices.append({"path": name, "error": "unreadable"})
        if leaf.endswith((".so", ".dll", ".pyd", ".dylib")) or ".so." in leaf:
            native.append(name)
    return {
        "name": meta.get("Name") or "UNKNOWN",
        "version": dist.version,
        "license_expression": meta.get("License-Expression"),
        "legacy_license": meta.get("License"),
        "license_classifiers": [c for c in meta.get_all("Classifier") or () if c.startswith("License ::")],
        "declared_license_files": sorted(declared),
        "notice_files": notices,
        "native_libraries": native,
        "file_inventory_available": dist.files is not None,
    }

def main():
    distributions = sorted((describe(d) for d in metadata.distributions()),
                           key=lambda d: (d["name"].lower(), d["version"]))
    print(json.dumps({"python": platform.python_version(),
                      "architecture": platform.machine(),
                      "distributions": distributions}, indent=2, ensure_ascii=True))

if __name__ == "__main__":
    main()
