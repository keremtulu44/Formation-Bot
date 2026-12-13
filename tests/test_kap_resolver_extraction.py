"""KAP-04: unvan/kod resolver yerleşimi ve eşleşme korumaları."""
import ast
from ast_compat import stable_ast_dump
import hashlib
import json
from pathlib import Path
from typing import get_type_hints

import pytest

import kap
from kap import baglam, resolver
import kap_baglam


def test_original_ast_aliases_and_import_direction():
    baseline = json.loads((Path(__file__).parent / 'fixtures/kap_resolver_ast_baseline.json').read_text())
    tree = ast.parse(Path(resolver.__file__).read_text())
    imports = [n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not any(any(s in m for s in ['baglam', 'runtime', 'collector']) for m in imports)
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == baseline['ast_sha256']
    for symbol in baseline['names']:
        assert getattr(baglam, symbol) is getattr(resolver, symbol), symbol
    assert kap.TickerResolver is kap_baglam.TickerResolver is resolver.TickerResolver
    assert get_type_hints(resolver.TickerResolver.resolve)['return'] is resolver.Resolution


def test_exact_normalization_membership_and_empty_title():
    instance = resolver.TickerResolver.from_pairs([('MTRKS', 'MATRİKS FİNANSAL TEKNOLOJİLER A.Ş.')])
    assert len(instance) == 1
    assert instance.has_ticker(' mtrks ')
    assert not instance.has_ticker('')
    result = instance.resolve('Matriks Finansal Teknolojiler')
    assert isinstance(result, baglam.Resolution)
    assert (result.ticker, result.method, result.score) == ('MTRKS', 'exact', 1.0)
    assert instance.resolve('').method == 'none'
    assert resolver.TickerResolver.from_pairs([]).resolve('Şirket').method == 'none'


def test_ascii_collision_is_ambiguous_not_arbitrary_ticker():
    instance = resolver.TickerResolver.from_pairs([('AAA', 'Örnek Teknoloji'), ('BBB', 'Ornek Teknoloji')])
    result = instance.resolve('Örnek Teknoloji')
    assert len(instance) == 0
    assert instance.has_ticker('AAA') and instance.has_ticker('BBB')
    assert result.ticker is None and result.method == 'ambiguous'


def test_inflection_match_and_cutoff_preserved():
    pairs = [('MTRKS', 'Matriks Finansal Teknolojiler')]
    result = resolver.TickerResolver.from_pairs(pairs).resolve('Matriks Finansal Teknoloji')
    assert (result.ticker, result.method) == ('MTRKS', 'fuzzy')
    assert resolver.TickerResolver.from_pairs(pairs, cutoff=1.01).resolve('Matriks Finansal Teknoloji').method == 'none'


@pytest.mark.parametrize(('registered', 'incoming'), [
    ('AK Yatırım Menkul Değerler', 'İŞ Yatırım Menkul Değerler'),
    ('Alarko Tarım', 'Alarko Gıda'),
    ('Enerjisa Enerji', 'Enerjisa Üretim Santralleri'),
])
def test_brand_and_subsidiary_must_not_resolve_to_parent(registered, incoming):
    result = resolver.TickerResolver.from_pairs([('AAA', registered)]).resolve(incoming)
    assert result.ticker is None and result.method == 'none'
