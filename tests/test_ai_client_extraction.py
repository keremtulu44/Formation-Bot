"""AI çıkarımı: özgün gövdeler, alias kimlikleri ve çevrimsiz sahiplik."""
import ast
from ast_compat import stable_ast_dump
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path

import pytest

from ai_prompt import client

BASELINE = json.loads((Path(__file__).parent / 'fixtures/ai_client_ast_baseline.json').read_text())


class OriginalRelativeImports(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        # Sağlayıcılar bir alt pakete taşındığı için gövde içi göreli importlar
        # aynı ai_prompt.chat_state hedefine ulaşmak üzere bir seviye uzatıldı.
        if node.level:
            node.level -= 1
        return node


@pytest.mark.parametrize('name', list(BASELINE))
def test_original_bodies_and_every_alias(name):
    module = importlib.import_module('ai_prompt.' + name)
    tree = ast.parse(Path(module.__file__).read_text())
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    if name.startswith('providers.'):
        tree = OriginalRelativeImports().visit(tree)
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == BASELINE[name]['ast_sha256']
    for symbol in BASELINE[name]['names']:
        assert getattr(client, symbol) is getattr(module, symbol), symbol


def test_result_aliases_and_logger_category():
    from ai_prompt.providers.types import AIAskResult, AIClientResult
    from ai_prompt.providers.support import logger

    assert AIClientResult is AIAskResult is client.AIClientResult
    assert logger is client.logger
    assert logger.name == 'ai_prompt.client'


def test_generated_layers_are_acyclic_and_do_not_import_facade():
    edges = {name: set() for name in BASELINE}
    for name in edges:
        module = importlib.import_module('ai_prompt.' + name)
        for node in ast.walk(ast.parse(Path(module.__file__).read_text())):
            if not isinstance(node, ast.ImportFrom):
                continue
            target = importlib.util.resolve_name('.' * node.level + (node.module or ''), module.__package__) if node.level else node.module
            assert target != 'ai_prompt.client'
            key = target.removeprefix('ai_prompt.')
            if key in edges:
                edges[name].add(key)
    done = set()

    def visit(name, stack):
        assert name not in stack, (name, stack)
        if name in done:
            return
        for dep in edges[name]:
            visit(dep, stack | {name})
        done.add(name)

    for name in edges:
        visit(name, set())
    assert not any(k.startswith('providers.') for k in edges['providers.support'])
    for name in ['providers.wrapper', 'providers.chat', 'providers.gemini']:
        assert 'router' not in edges[name]
        assert not (edges[name] & {'providers.wrapper', 'providers.chat', 'providers.gemini'})
