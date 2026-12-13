"""KAP-05/06: katman gövdeleri, alias ve enjekte istemci sözleşmesi."""
import ast
from ast_compat import stable_ast_dump
import asyncio
import hashlib
import importlib
import json
from pathlib import Path

import httpx
import pytest

from kap import baglam

BASELINE = json.loads((Path(__file__).parent / 'fixtures/kap_layers_ast_baseline.json').read_text())
BASELINE.update(json.loads((Path(__file__).parent / 'fixtures/kap_archive_collector_ast_baseline.json').read_text()))


@pytest.mark.parametrize('name', list(BASELINE))
def test_layer_ast_and_aliases(name):
    module = importlib.import_module('kap.' + name)
    tree = ast.parse(Path(module.__file__).read_text())
    # İsteğe bağlı httpx importu yeni istemci başlığına aittir.
    assert not any('baglam' in (n.module or '') for n in ast.walk(tree) if isinstance(n, ast.ImportFrom))
    if name == 'archive_context':
        assert not any('collector' in (n.module or '') for n in ast.walk(tree) if isinstance(n, ast.ImportFrom))
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.Try))]
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == BASELINE[name]['ast_sha256']
    for symbol in BASELINE[name]['names']:
        assert getattr(baglam, symbol) is getattr(module, symbol), symbol
    assert not any('baglam' in (n.module or '') for n in ast.walk(tree) if isinstance(n, ast.ImportFrom))


def test_mock_transport_retry_injection_and_external_client_ownership():
    from kap.client import KapClient

    async def scenario():
        requests, delays = [], []

        def respond(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429, headers={'Retry-After': '2'})
            return httpx.Response(200, json=[])

        async def sleep(delay):
            delays.append(delay)

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as external:
            instance = KapClient(client=external, sleep=sleep)
            assert len(await instance.light()) == 0
            await instance.aclose()
            assert not external.is_closed
        assert delays == [2.0]
        assert len(requests) == 2

    asyncio.run(scenario())


def test_company_fetch_uses_injected_client_and_primary_share_policy():
    from kap.companies import BIST_COMPANIES_PATH, CompanyEntry, build_company_resolver, fetch_companies

    record = {'mkkMemberOid': 'oid1', 'kapMemberTitle': 'İş Bankası',
              'relatedMemberTitle': '', 'stockCode': 'ISA,ISCTR'}
    payload = json.dumps(record, ensure_ascii=False, separators=(',', ':'))
    html = '<script>self.__next_f.push([1,' + json.dumps(payload) + '])</script>'

    class Client:
        async def get_text(self, path):
            assert path == BIST_COMPANIES_PATH
            return html

    entries = asyncio.run(fetch_companies(Client()))
    assert all(isinstance(e, CompanyEntry) for e in entries)
    assert build_company_resolver(entries).resolve('İş Bankası').ticker == 'ISCTR'
    assert build_company_resolver(entries, preferred=['ISA']).resolve('İş Bankası').ticker == 'ISA'
