"""Gera a distribuição portátil conservando a mesma interface do servidor."""
import base64
from pathlib import Path
import zlib

root = Path(__file__).resolve().parents[1]
source = (root / "firma.py").read_text(encoding="utf-8")
# Import only the loader, without starting OpenCode or the HTTP server.
import ast
tree = ast.parse(source)
loader = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "load_page")
scope = {"Path": Path, "__file__": str(root / "firma.py")}
exec(compile(ast.Module(body=[loader], type_ignores=[]), "loader", "exec"), scope)
html = scope["load_page"]()
packed = base64.b64encode(zlib.compress(html, 9)).decode("ascii")
original = "page = load_page()"
assert source.count(original) == 1
source = source.replace(original, "page = zlib.decompress(base64.b64decode('" + packed + "'))")
compile(source, "Firma-OpenCode.py", "exec")
out = root / "dist"
out.mkdir(exist_ok=True)
(out / "Firma-OpenCode.py").write_text(source, encoding="utf-8")
print(out / "Firma-OpenCode.py")
