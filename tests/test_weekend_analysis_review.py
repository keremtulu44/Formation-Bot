import json
from datetime import date, datetime, timezone
from pathlib import Path
import pandas as pd
import pytest
from test_weekend_analysis_remote_store import Store
from weekend_analysis.remote_store import WeekendDecisionStore
from weekend_analysis.review import followup_report, record_reviewed


def test_reviewed_card_stored_and_followed_independently():
    packet=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    store=WeekendDecisionStore(Store())
    with pytest.raises(ValueError): record_reviewed(packet,'taslak',reviewed=False,store=store)
    record=record_reviewed(packet,'onaylı kart',reviewed=True,store=store)
    days=pd.to_datetime(['2026-11-09','2026-11-10','2026-11-11','2026-11-12','2026-11-13']).date
    frames={'THYAO':pd.DataFrame({'close':[310,313,314,319,320]},index=days),
            'PGSUS':pd.DataFrame({'close':[146.5,154,154.8,158,155]},index=days)}
    report=followup_report(record['card_id'],store=store,frames=frames,through=date(2026,11,13),
                           now=datetime(2026,11,13,19,tzinfo=timezone.utc))
    assert report['ok'] and not report['delivered'] and 'THYAO: 306.75' in report['text']
    assert 'önceden belirlenmiş koşulların' in report['text']
