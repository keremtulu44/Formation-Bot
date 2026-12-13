"""KAP-03: modeller ve routing taşınır; gövde, kimlik ve davranış korunur."""
import ast
from ast_compat import stable_ast_dump
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
from typing import get_type_hints

import pytest

import kap
from kap import baglam, models, routing
import kap_baglam

BASELINE = json.loads((Path(__file__).parent / 'fixtures/kap_core_ast_baseline.json').read_text())


@pytest.mark.parametrize('name', ['models', 'routing'])
def test_original_ast_aliases_and_import_direction(name):
    module = importlib.import_module('kap.' + name)
    tree = ast.parse(Path(module.__file__).read_text())
    imports = [n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not any(any(part in m for part in ['baglam', 'runtime', 'collector']) for m in imports)
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == BASELINE[name]['ast_sha256']
    for symbol in BASELINE[name]['names']:
        assert getattr(baglam, symbol) is getattr(module, symbol), symbol
    assert baglam.__all__ == BASELINE['baglam_all']


def test_model_public_exports_defaults_and_forward_annotations():
    for symbol in ['DisclosureStub', 'DisclosureDetail', 'FundamentalRow']:
        assert getattr(kap, symbol) is getattr(kap_baglam, symbol) is getattr(models, symbol)
    stamp = datetime(2026, 12, 12, 9, 30, 42, tzinfo=timezone.utc)
    stub = models.DisclosureStub(123456, stamp, 'Şirket', 'Açıklama', tickers=('THYAO',))
    detail = models.DisclosureDetail(stub, '<p>Açıklama</p>', 0)
    assert detail.matches(stub, 'THYAO')
    assert not detail.matches(stub, 'PGSUS')
    minute = replace(stub, published_at=stamp.replace(second=0), minute_precision=True)
    assert detail.matches_record(minute)
    assert not detail.matches_record(replace(stub, index=123457))
    first, second = models.ParseResult([]), models.ParseResult([])
    first.rejected.append((1, 'test'))
    assert len(first) == 0 and second.rejected == []
    assert models.FundamentalRow('THYAO', '2026-09-30').flags == ()
    assert get_type_hints(models.DisclosureDetail)['stub'] is models.DisclosureStub


def test_runtime_protocols_keep_structural_checks():
    class Feed:
        async def latest(self):
            return []

        async def history(self, member_oid):
            return []

        async def detail(self, index):
            return None

    assert isinstance(Feed(), models.DisclosureFeed)
    assert isinstance(Feed(), baglam.DisclosureFeed)
    assert not isinstance(object(), models.DisclosureFeed)


@pytest.mark.parametrize(('kind', 'subject', 'expected'), [
    ('ÖDA', 'Yeni iş ilişkisi', 'PIPELINE'),
    ('ÖDA', 'Genel kurul', 'ROUTINE'),
    ('FR', 'Finansal rapor', 'FUNDAMENTALS_REFRESH'),
    ('DKB', 'Devre kesici', 'MECHANICAL'),
    ('DKB', 'VBTS tedbir kararı', 'PIPELINE'),
    ('DG', 'Temettü', 'PIPELINE'),
    ('DG', 'Rutin form', 'ROUTINE'),
    (None, 'Finansal rapor (konsolide)', 'FUNDAMENTALS_REFRESH'),
    ('bilinmeyen', 'Yeni konu', 'PIPELINE'),
])
def test_route_enum_identity_and_existing_fallback(kind, subject, expected):
    actual = routing.route(kind, subject)
    assert actual is getattr(baglam.Route, expected)
    assert routing.should_push(actual) is (actual is routing.Route.PIPELINE)
    assert routing.looks_like_fund('Örnek Yatırım Fonu')
