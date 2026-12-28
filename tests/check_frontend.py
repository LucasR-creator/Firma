"""Valida a sintaxe do JavaScript embutido usando Node.js."""
from pathlib import Path
import subprocess
import tempfile

html = (Path(__file__).resolve().parents[1] / "web/index.html").read_text(encoding="utf-8")
script = html.split("<script>", 1)[1].rsplit("</script>", 1)[0]
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "interface.js"
    path.write_text(script, encoding="utf-8")
    subprocess.run(["node", "--check", str(path)], check=True)
print("JavaScript válido.")
