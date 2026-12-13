"""Komut/grafik/tarama çıkarımı için gövde ve geç bağlama sözleşmeleri."""
import ast
import copy
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = {}
for filename, facade in [('command_handlers_baseline.json', 'bot.commands'),
                         ('graphics_layers_baseline.json', 'grafik.render'),
                         ('scan_helpers_baseline.json', 'bot.scan')]:
    for name, record in json.loads((ROOT / 'tests/fixtures' / filename).read_text()).items():
        CASES[name] = (facade, record)


class UndoContext(ast.NodeTransformer):
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == '_context':
            return ast.copy_location(ast.Name(id=node.attr, ctx=node.ctx), node)
        return self.generic_visit(node)

    def visit_Global(self, node):
        return None


@pytest.mark.parametrize('name', list(CASES))
def test_original_body_and_facade_signature(name):
    facade, record = CASES[name]
    original = ast.parse(record['source']).body[0]
    tree = ast.parse((ROOT / record['module']).read_text())
    if isinstance(original, ast.ClassDef):
        factory = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_make_' + name)
        moved = factory.body[0]
    else:
        moved = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        assert moved.args.args.pop(0).arg == '_context'
        # Giriş wrapper'ı bütün varsayılanları geçirir; implementation argümanları zorunludur.
        moved.args.defaults = copy.deepcopy(original.args.defaults)
        moved.args.kw_defaults = copy.deepcopy(original.args.kw_defaults)
        old_tree = ast.parse((ROOT / (facade.replace('.', '/') + '.py')).read_text())
        wrapper = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        assert ast.dump(wrapper.args, include_attributes=False) == ast.dump(original.args, include_attributes=False)
        assert ast.get_docstring(wrapper, clean=False) == ast.get_docstring(original, clean=False)
    assert ast.dump(UndoContext().visit(moved), include_attributes=False) == ast.dump(UndoContext().visit(original), include_attributes=False)


def test_notes_use_patched_config_clock_and_main_manager(monkeypatch):
    import bot.commands as commands
    import bot.notes_service as notes_service

    manager = object()
    monkeypatch.setattr(commands, '_pkg', SimpleNamespace(_deque_manager_ref=manager))
    monkeypatch.setattr(commands, 'config', SimpleNamespace(NOT_AKTIF=True))
    monkeypatch.setattr(commands, 'datetime', SimpleNamespace(now=lambda tz: 'PATCHED-TIME'))
    calls = []
    monkeypatch.setattr(notes_service, 'not_olustur', lambda arg, **kw: calls.append((arg, kw)) or 'OK')
    assert commands._komut_not('THYAO not') == 'OK'
    assert calls == [('THYAO not', {'now': 'PATCHED-TIME', 'deque_manager': manager})]
    commands.config.NOT_AKTIF = False
    assert 'kapalı' in commands._komut_not('THYAO not')
    assert len(calls) == 1


def test_registry_keeps_wrapper_and_single_sohbet_instance():
    import bot.commands as commands

    assert isinstance(commands._komut_sohbet, commands._SohbetKomutu)
    # Registry nesnelerinin handler tarafında ikinci kopyası olmamalı.
    for module in ['notes', 'ai', 'charts', 'manual_scan']:
        implementation = importlib.import_module('bot.command_handlers.' + module)
        assert not hasattr(implementation, 'TELEGRAM_KOMUTLARI')
        assert not hasattr(implementation, '_komut_sohbet')
    assert commands.TELEGRAM_KOMUTLARI['not'] is commands._komut_not
    assert commands.TELEGRAM_KOMUTLARI['sohbet'] is commands._komut_sohbet


def test_scan_pacer_global_assignment_stays_in_facade(monkeypatch):
    import bot.scan as scan

    sentinel = object()
    monkeypatch.setattr(scan, '_yahoo_pacer_ref', None)
    monkeypatch.setattr(scan, 'YahooRequestPacer', lambda **kw: sentinel)
    assert scan.create_yahoo_pacer() is sentinel
    assert scan._yahoo_pacer_ref is sentinel
    assert scan.create_yahoo_pacer() is sentinel
    assert not hasattr(importlib.import_module('bot.scan_data'), '_yahoo_pacer_ref')


def test_graphics_same_thread_local_and_patched_helpers(monkeypatch):
    import grafik.core as core
    import grafik.render as render

    assert render._MOD is core._MOD
    assert render.PALET is core.PALET
    monkeypatch.setattr(render, 'datetime', SimpleNamespace(fromisoformat=lambda value: SimpleNamespace(day=12, month=9)))
    monkeypatch.setattr(render, '_AY', {9: 'YAMALI-AY'})
    assert render._zone_kunye({'zaman': 'sahte-tarih'}) == '12 YAMALI-AY'
    # Gerçek wrapper korunur: yeni katman modülleri kendi palette/state kopyasını tutmaz.
    for module in ['grafik.stabil_layers', 'grafik.zone_layer']:
        layer = importlib.import_module(module)
        assert not hasattr(layer, '_MOD')
        assert not hasattr(layer, 'PALET')


def test_implementations_do_not_import_facades_or_main():
    for record in (r for _, r in CASES.values()):
        tree = ast.parse((ROOT / record['module']).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(a.name in {'main', 'bot.commands', 'bot.scan', 'grafik.render'} for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module not in {'main', 'bot.commands', 'bot.scan', 'grafik.render'}
