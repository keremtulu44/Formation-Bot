"""Stable structural baselines across Python 3.11 and deployment Python 3.12."""
import ast
import copy


def stable_ast_dump(node, **kwargs):
    """Ignore only empty PEP 695 fields absent from pre-3.12 AST schemas.

    Non-empty type parameters remain in the dump, so generic declarations are
    still changes. Work on a copy to avoid changing trees used by other checks.
    """
    tree = copy.deepcopy(node)
    for item in ast.walk(tree):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if 'type_params' in item._fields and getattr(item, 'type_params', None) == []:
                item._fields = tuple(field for field in item._fields if field != 'type_params')
    return ast.dump(tree, **kwargs)
