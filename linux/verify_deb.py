import io, os, struct, tarfile, sys
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DEB = os.path.join(HERE, "dist", "netmirror-desktop_1.0.0_amd64.deb")

raw = open(DEB, "rb").read()
assert raw[:8] == b"!<arch>\n", "not an ar archive"
print("PASS ar magic")

# list ar members
pos = 8
members = []
while pos < len(raw):
    hdr = raw[pos:pos + 60]
    name = hdr[:16].decode().strip()
    size = int(hdr[48:58].decode().strip())
    data = raw[pos + 60: pos + 60 + size]
    members.append((name, size))
    pos += 60 + size + (size % 2)
    if not data:
        break
print("ar members:", [(n, s) for n, s in members])

# inspect control tarball
ctrl = None
data_tar = None
pos = 8
while pos < len(raw):
    hdr = raw[pos:pos + 60]
    name = hdr[:16].decode().strip()
    size = int(hdr[48:58].decode().strip())
    payload = raw[pos + 60: pos + 60 + size]
    if name == "control.tar.gz":
        ctrl = payload
    if name == "data.tar.gz":
        data_tar = payload
    pos += 60 + size + (size % 2)

with tarfile.open(fileobj=io.BytesIO(ctrl)) as tf:
    print("control files:", tf.getnames())
    name = "control" if "control" in tf.getnames() else "./control"
    c = tf.extractfile(name).read().decode()
    print("--- control ---")
    print("\n".join(c.splitlines()[:8]))

with tarfile.open(fileobj=io.BytesIO(data_tar)) as tf:
    names = tf.getnames()
    print("data entries:", len(names))
    for n in names[:6]:
        print("  ", n)
    print("  ...")
    for n in names[-3:]:
        print("  ", n)
    assert any("nmweb.py" in n for n in names), "nmweb.py missing"
    assert any("netmirror.desktop" in n for n in names), "desktop entry missing"
print("STRUCTURE VERIFIED")