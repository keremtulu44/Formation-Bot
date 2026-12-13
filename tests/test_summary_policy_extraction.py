"""Summary policy extraction keeps bodies, signatures and late-bound dependencies."""
import ast
import copy
import inspect
import json
from pathlib import Path
from datetime import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from bot import summary, summary_policy

BASELINE = json.loads((Path(__file__).parent / 'fixtures/summary_policy_baseline.json').read_text())


class UndoContext(ast.NodeTransformer):
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == '_context':
            return ast.copy_location(ast.Name(id=node.attr, ctx=node.ctx), node)
        return self.generic_visit(node)


@pytest.mark.parametrize('name', BASELINE)
def test_extracted_body_signature_and_docstring(name):
    original = ast.parse(BASELINE[name]).body[0]
    moved = ast.parse(inspect.getsource(getattr(summary_policy, name))).body[0]
    moved = UndoContext().visit(moved)
    moved.args = copy.deepcopy(original.args)
    moved.returns = copy.deepcopy(original.returns)
    assert ast.dump(moved, include_attributes=False) == ast.dump(original, include_attributes=False)
    wrapper = ast.parse(inspect.getsource(getattr(summary, name))).body[0]
    assert ast.dump(wrapper.args, include_attributes=False) == ast.dump(original.args, include_attributes=False)
    assert ast.get_docstring(wrapper) == ast.get_docstring(original)


@pytest.mark.parametrize('value', ['09:55,18:45', '', None, '25:99', ' 12:30 ', '12:30,broken'])
@pytest.mark.parametrize('name,setting', [
    ('_parse_summary_hours', 'SUMMARY_HOURS'),
    ('_parse_deferred_alert_digest_time', 'DEFERRED_ALERT_DIGEST_TIME'),
    ('_parse_post_close_analysis_time', 'POST_CLOSE_ANALYSIS_TIME'),
])
def test_original_and_extracted_parsers_match(name, setting, value, monkeypatch):
    pkg = SimpleNamespace(logger=Mock(), **{setting: value})
    env = {'_pkg': pkg, 'dt_time': time, 'List': list}
    exec(BASELINE[name], env)
    monkeypatch.setattr(summary, '_pkg', pkg)
    assert getattr(summary, name)() == env[name]()
    # Replacing the context dependency after import must remain observable.
    monkeypatch.setattr(summary, 'dt_time', lambda *args: time(*args))
    assert getattr(summary, name)() == env[name]()


def test_diff_output_matches_original_and_reads_current_labels(monkeypatch):
    pkg = SimpleNamespace(_POST_CLOSE_DIFF_LABELS={'confirmed': 'teyit'})
    monkeypatch.setattr(summary, '_pkg', pkg)
    env = {'_pkg': pkg}
    name = '_format_post_close_diff_report'
    exec(BASELINE[name], env)
    keys = ['AKBNK|1h|id|confirmed', 'broken', 'AKBNK|1h|id|confirmed']
    formations = [{'stock': 'AKBNK', 'timeframe': '1h', 'pattern_name': 'Kama'}]
    assert getattr(summary, name)(keys, formations) == env[name](keys, formations)
    pkg._POST_CLOSE_DIFF_LABELS = {'confirmed': 'yeni etiket'}
    assert 'yeni etiket' in getattr(summary, name)(keys, formations)


def test_policy_module_has_no_reverse_import_or_state_owner():
    tree = ast.parse(Path(summary_policy.__file__).read_text())
    assert all(isinstance(n, (ast.Expr, ast.ImportFrom, ast.FunctionDef)) for n in tree.body)
    assert not any(isinstance(n, ast.Import) for n in ast.walk(tree))
    assert [n.module for n in tree.body if isinstance(n, ast.ImportFrom)] == ['__future__']
