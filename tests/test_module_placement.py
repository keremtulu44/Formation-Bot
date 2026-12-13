"""Whole-module relocation: body equivalence, module identity and import boundaries."""
import ast
from ast_compat import stable_ast_dump
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((Path(__file__).with_name('placement_baseline.json')).read_text())
CANONICAL = {v['target'][:-3].replace('/', '.'): k for k, v in BASELINE.items()}


class OriginalImports(ast.NodeTransformer):
    """Normalize only the reviewed import relocation; no expression/body exemptions."""

    def visit_ImportFrom(self, node):
        if node.module in CANONICAL:
            node.module = CANONICAL[node.module]
        elif node.module and all(f'{node.module}.{a.name}' in CANONICAL for a in node.names):
            return ast.Import(names=[ast.alias(name=a.name, asname=a.asname) for a in node.names])
        return node


@pytest.mark.parametrize('old', BASELINE)
def test_definition_bodies_and_signatures_are_preserved(old):
    entry = BASELINE[old]
    tree = OriginalImports().visit(ast.parse((ROOT / entry['target']).read_text()))
    actual = {
        n.name: hashlib.sha256(stable_ast_dump(n, include_attributes=False).encode()).hexdigest()
        for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    assert actual == entry['definitions']


@pytest.mark.parametrize('old', BASELINE)
def test_legacy_import_is_same_module_and_patch_owner(old, monkeypatch):
    canonical = BASELINE[old]['target'][:-3].replace('/', '.')
    legacy = importlib.import_module(old)
    owner = importlib.import_module(canonical)
    assert legacy is owner
    monkeypatch.setattr(legacy, '_placement_probe', object(), raising=False)
    assert owner._placement_probe is legacy._placement_probe


@pytest.mark.parametrize('canonical_first', [False, True])
def test_fresh_process_import_orders_and_pickle(canonical_first):
    pairs = [(old, e['target'][:-3].replace('/', '.')) for old, e in BASELINE.items()]
    code = f'''
import importlib, pickle
pairs = {pairs!r}
for old, new in pairs:
    a, b = (new, old) if {canonical_first!r} else (old, new)
    assert importlib.import_module(a) is importlib.import_module(b), (a, b)
from alarms.alarm_event_contract import AlarmEvent
assert pickle.loads(pickle.dumps(AlarmEvent)) is AlarmEvent
'''
    subprocess.run([sys.executable, '-c', code], cwd=ROOT, check=True, timeout=30)


def test_opening_text_legacy_cli_output_is_unchanged():
    old = subprocess.check_output([sys.executable, 'acilis_metinleri.py'], cwd=ROOT)
    new = subprocess.check_output([sys.executable, '-m', 'telegram_ui.acilis_metinleri'], cwd=ROOT)
    assert old == new


def test_canonical_modules_do_not_import_legacy_names():
    for entry in BASELINE.values():
        tree = ast.parse((ROOT / entry['target']).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not ({a.name for a in node.names} & BASELINE.keys()), entry['target']
            elif isinstance(node, ast.ImportFrom):
                assert node.module not in BASELINE, entry['target']


def test_menu_logger_category_is_preserved():
    from telegram_ui import telegram_komut_menusu
    assert telegram_komut_menusu.logger.name == 'telegram_komut_menusu'


@pytest.mark.parametrize('old', BASELINE)
def test_complete_module_including_constants_is_preserved(old):
    entry = BASELINE[old]
    tree = OriginalImports().visit(ast.parse((ROOT / entry['target']).read_text()))
    # Single reviewed logger adaptation retains the old category after relocation.
    if old == 'telegram_komut_menusu':
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == 'getLogger']
        assert len(calls) == 1 and calls[0].args[0].value == old
        calls[0].args[0] = ast.Name(id='__name__', ctx=ast.Load())
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == entry['module_ast_sha256']


def test_root_qualification_matches_current_files():
    import csv
    with (ROOT / 'docs/mimari/KOK_DOSYA_NITELENDIRME.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 41
    for row in rows:
        assert (ROOT / row['uygulama_yolu']).is_file()
        assert hashlib.sha256((ROOT / row['dosya']).read_bytes()).hexdigest() == row['sha256']
