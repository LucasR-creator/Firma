import ast
import base64
import io
from pathlib import Path
import re
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "firma.py").read_text(encoding="utf-8")
tree = ast.parse(source)
# Executa apenas funções puras selecionadas, sem iniciar o servidor.
names = {"classify", "decode_lesson", "skill_spec", "inspect_lessons", "SkillError"}
selected = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
import urllib.parse as url
scope = dict(re=re, io=io, zipfile=zipfile, url=url)
exec(compile(ast.Module(body=selected, type_ignores=[]), "selected", "exec"), scope)

class SourceTests(unittest.TestCase):
    def test_provider_errors(self):
        classify = scope["classify"]
        self.assertEqual(classify("unavailable", 503), "busy")
        self.assertEqual(classify("invalid key", 401), "auth")
        self.assertEqual(classify("too many tokens"), "context")

    def test_skill_command(self):
        result = scope["skill_spec"]("npm install superpowers@git+https://github.com/obra/superpowers.git#v6.4.1")
        self.assertEqual(result["repo"], "obra/superpowers")
        self.assertEqual(result["ref"], "v6.4.1")

    def test_reject_shell_commands(self):
        with self.assertRaises(scope["SkillError"]):
            scope["skill_spec"]("npm install pacote; echo teste")

    def test_utf8_validation(self):
        with self.assertRaises(scope["SkillError"]):
            scope["decode_lesson"](bytes([97, 0]))

    def test_zip_import(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("a/SKILL.md", "Aula")
            z.writestr("../SKILL.md", "Ignorar")
        rows = scope["inspect_lessons"]("a.zip", b.getvalue())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "Aula")

    def test_interface_present(self):
        from firma import load_page
        html = load_page().decode()
        self.assertIn("stages38", html)
        self.assertIn("</html>", html)

if __name__ == "__main__":
    unittest.main()
