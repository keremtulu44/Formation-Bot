"""Cross-version AST normalization must not hide meaningful changes."""
import ast
import sys

import pytest

from ast_compat import stable_ast_dump


@pytest.mark.parametrize('source', ['def f(x): return x', 'async def f(x): return x', 'class A: pass'])
def test_empty_type_parameters_match_legacy_schema_without_mutation(source):
    tree = ast.parse(source)
    for item in ast.walk(tree):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if 'type_params' in item._fields:
                item._fields = tuple(f for f in item._fields if f != 'type_params')
    expected = ast.dump(tree, include_attributes=False)
    for item in ast.walk(tree):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            item._fields = (*item._fields, 'type_params')
            item.type_params = []
    before = ast.dump(tree, include_attributes=False)
    assert stable_ast_dump(tree, include_attributes=False) == expected
    assert ast.dump(tree, include_attributes=False) == before
    tree.body[0].type_params = [ast.Name(id='T', ctx=ast.Load())]
    assert stable_ast_dump(tree, include_attributes=False) != expected


def test_body_and_signature_changes_remain_visible():
    original = ast.parse('def f(x): return x')
    for source in ('def f(y): return y', 'def f(x): return 42'):
        assert stable_ast_dump(ast.parse(source)) != stable_ast_dump(original)


@pytest.mark.skipif(sys.version_info < (3, 12), reason='Native PEP 695 syntax needs target Python 3.12')
def test_native_generic_parameters_are_not_erased():
    assert stable_ast_dump(ast.parse('def f[T](x: T): return x')) != stable_ast_dump(ast.parse('def f(x): return x'))
