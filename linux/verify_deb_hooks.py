import io, os, tarfile, sys
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DEB = os.path.join(HERE, "dist", "netmirror-desktop_1.0.0_amd64.deb")
raw = open(DEB, "rb").read()

# pull control.tar.gz + data.tar.gz
pos = 8
ctrl = data = None
while pos < len(raw):
    hdr = raw[pos:pos + 60]
    name = hdr[:16].decode().strip()
    size = int(hdr[48:58].decode().strip())
    payload = raw[pos + 60:pos + 60 + size]
    if name == "control.tar.gz":
        ctrl = payload
    elif name == "data.tar.gz":
        data = payload
    pos += 60 + size + (size % 2)

with tarfile.open(fileobj=io.BytesIO(ctrl)) as tf:
    for m in tf.getmembers():
        if m.name.endswith("postinst"):
            print(f"postinst mode={oct(m.mode)} size={m.size}")
            assert m.mode & 0o100, "postinst not executable"

with tarfile.open(fileobj=io.BytesIO(data)) as tf:
    names = tf.getnames()
    for n in ("/opt/netmirror/run.sh",):
        member = tf.getmember("." + n)
        print(f"{n} mode={oct(member.mode)} size={member.size}")
        assert member.mode & 0o100, "run.sh not executable"
    print("run.sh content head:", tf.extractfile("." + n).read(90).decode())

print("INSTALL HOOKS VERIFIED")