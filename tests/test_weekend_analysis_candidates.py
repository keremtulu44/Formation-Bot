from datetime import datetime, timezone
import weekend_analysis.candidates as module


def test_no_forced_pair_and_bad_data_visible(monkeypatch):
    def row(symbol,frame,as_of):
        if symbol=='KCHOL': raise ValueError('bad')
        return ({'return_5_pct':5.,'volume_ratio':1.}, {}, {})
    monkeypatch.setattr(module,'_symbol_row',row)
    result=module.select_pairs({'KCHOL':None,'SAHOL':None},as_of=datetime.now(timezone.utc))
    assert result['packets']==[] and result['excluded']=={'KCHOL':'invalid_or_incomplete_data'}


def test_same_sector_contrast_selection(monkeypatch):
    def row(symbol,frame,as_of):
        return ({'return_5_pct':5.,'volume_ratio':frame}, {}, {})
    monkeypatch.setattr(module,'_symbol_row',row)
    monkeypatch.setattr(module,'_assemble_pair',lambda rows,symbols:{'symbols':symbols})
    result=module.select_pairs({'KCHOL':2.,'SAHOL':1.,'THYAO':.5},as_of=datetime.now(timezone.utc))
    assert result['candidate_count']==1 and result['packets'][0]['symbols']==['KCHOL','SAHOL']
    assert result['packets'][0]['selection_reasons']==['benzer getiri, farklı ortalama hacim']
