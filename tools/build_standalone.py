"""Gera a distribuição de arquivo único em dist/."""
import base64
from pathlib import Path
import zlib

root = Path(__file__).resolve().parents[1]
source = (root / "firma.py").read_text(encoding="utf-8")
original = "page=(Path(__file__).resolve().parent/'web'/'index.html').read_bytes()"
html = (root / "web/index.html").read_bytes()
packed = base64.b64encode(zlib.compress(html, 9)).decode("ascii")
assert source.count(original) == 1
source = source.replace(original, "page=zlib.decompress(base64.b64decode('" + packed + "'))")
compile(source, "Firma-OpenCode.py", "exec")
out = root / "dist"
out.mkdir(exist_ok=True)
(out / "Firma-OpenCode.py").write_text(source, encoding="utf-8")
print(out / "Firma-OpenCode.py")
