"""Regenerate the embedded uBO host set (app/ubo_hosts_data.py).

Reads a host list (ublock-data/hosts.json beside this script, or passed
as argv[1]) and writes the Python module the app imports, so the
single-file build carries the block data inside the binary.

Usage:
    python build_ubo_module.py [path/to/hosts.json] [path/to/output.py]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    src = os.path.join(HERE, "ublock-data", "hosts.json")
    dst = os.path.join(HERE, "app", "ubo_hosts_data.py")
    if len(sys.argv) > 1:
        src = sys.argv[1]
    if len(sys.argv) > 2:
        dst = sys.argv[2]

    with open(src, encoding="utf-8") as f:
        hosts = json.load(f)
    assert isinstance(hosts, list) and len(hosts) > 4000, "unexpected hosts data"

    lines = ["# Auto-generated from uBlock Origin's compiled lists.",
             "# Host rules for the silent page-edge block. Regenerate with",
             "# build_ubo_module.py. Never edit by hand.",
             "UBO_HOSTS = ("]
    for i in range(0, len(hosts), 64):
        chunk = hosts[i:i + 64]
        lines.append("    " + " ".join(repr(h) + "," for h in chunk))
    lines.append(")")
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", dst, os.path.getsize(dst), "bytes,", len(hosts), "hosts")


if __name__ == "__main__":
    main()