"""Valida o script completo, na mesma ordem usada pela interface."""
from pathlib import Path
import subprocess
import tempfile

web = Path(__file__).resolve().parents[1] / "web"
script = "".join((web / name).read_text(encoding="utf-8") for name in (
    "office.js", "skills-chat.js", "meetings-photos.js", "models-execution.js",
        "delivery-workspace.js", "management.js", "project-stages.js"
))
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "interface.js"
    path.write_text(script, encoding="utf-8")
    subprocess.run(["node", "--check", str(path)], check=True)
print("JavaScript válido.")
