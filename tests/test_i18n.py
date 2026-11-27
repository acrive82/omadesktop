"""Check catalog and launcher coverage against the app's translatable messages."""
import ast
from configparser import ConfigParser
import json
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
# Omacalc's src/i18n catalog set. Additional Omadesktop catalogs are allowed.
OMACALC_LANGUAGES = set("""
ar bg bn ca cs da de el es-MX et fa fi fil fr ga he hi hr hu id is it ja ko lt lv ms
nl no pl pt-BR pt ro ru si sk sl sr sv sw ta th tr uk ur uz vi zh-CN zh-TW
""".split())
LAUNCHER_DESCRIPTION = "Save and restore desktop layouts"
PLACEHOLDER = re.compile(r"%[1-9]\d*")


def application_messages():
    qml = (SRC / "Main.qml").read_text(encoding="utf-8")
    cpp = (SRC / "backend.cpp").read_text(encoding="utf-8")
    messages = set(re.findall(r'qsTr\("([^"]+)"', qml))
    messages.update(re.findall(r'QT_TR_NOOP\("([^"]+)"', cpp))
    worker = ast.parse((SRC / "layouts.py").read_text(encoding="utf-8"))
    for node in ast.walk(worker):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "LayoutError":
            messages.add(ast.literal_eval(node.args[0]))
    return messages | {LAUNCHER_DESCRIPTION}


class CatalogTest(unittest.TestCase):
    def test_every_omacalc_language_has_an_embedded_catalog(self):
        catalogs = {path.stem for path in (SRC / "i18n").glob("*.json")}
        self.assertFalse(OMACALC_LANGUAGES - catalogs, "Missing Omacalc locales")
        resources = ElementTree.parse(SRC / "resources.qrc")
        embedded = {Path(node.text).stem for node in resources.iter("file") if node.text.startswith("i18n/")}
        self.assertEqual(embedded, catalogs)

    def test_every_catalog_covers_the_ui_worker_and_launcher(self):
        messages = application_messages()
        desktop = ConfigParser(interpolation=None)
        desktop.read(ROOT / "pkgbuild/omadesktop.desktop", encoding="utf-8")
        for path in sorted((SRC / "i18n").glob("*.json")):
            with self.subTest(language=path.stem):
                catalog = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(set(catalog), messages)
                for source, translation in catalog.items():
                    self.assertIsInstance(translation, str, source)
                    self.assertTrue(translation.strip(), source)
                    self.assertEqual(sorted(PLACEHOLDER.findall(translation)),
                                     sorted(PLACEHOLDER.findall(source)), source)
                locale = "nb" if path.stem == "no" else path.stem.replace("-", "_")
                self.assertEqual(desktop["Desktop Entry"][f"Comment[{locale}]"], catalog[LAUNCHER_DESCRIPTION])
