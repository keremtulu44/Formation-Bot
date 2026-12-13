import json
from pathlib import Path
import pytest
from weekend_analysis.plan import reviewed_decision, watch_plan


def packet():
    return json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())


def test_plan_uses_prior_ob_and_freezes_exact_values():
    p=packet(); plan=watch_plan(p)
    assert [(r['symbol'],r['operator'],r['level']) for r in plan] == [
        ('THYAO','above',306.75),('THYAO','below',299.25),
        ('PGSUS','above',143.7),('PGSUS','below',141.6)]
    assert [r['basis']['type'] for r in plan] == ['observed_prior_ob','decision_close_reference',
                                                  'observed_prior_ob','decision_close_reference']


def test_review_is_explicit_and_repeatable():
    with pytest.raises(ValueError): reviewed_decision(packet(),'Örnek',reviewed=False)
    d=reviewed_decision(packet(),'Örnek',reviewed=True)
    assert d==reviewed_decision(packet(),'Örnek',reviewed=True)
    assert d['conditions'][0]['anchor_close']==299.25
