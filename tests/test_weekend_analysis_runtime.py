from datetime import datetime, timezone
import pandas as pd
import weekend_analysis.runtime as runtime


def test_runtime_only_reads_equity_and_survives_missing(monkeypatch):
    monkeypatch.setattr(runtime.config,'ACTIVE_STOCKS',['KCHOL','SAHOL','XU100'])
    seen=[]
    class Manager:
        def to_gunluk_dataframe(self,symbol):
            seen.append(symbol)
            if symbol=='SAHOL': raise ValueError('broken')
            return pd.DataFrame({'close':[1.]})
    def shadow(frames,**kwargs):
        assert list(frames)==['KCHOL']
        return {'ok':False,'reason':'no_eligible_candidate'}
    monkeypatch.setattr(runtime,'run_shadow',shadow)
    result=runtime.run_from_manager(Manager(),as_of=datetime.now(timezone.utc))
    assert seen==['KCHOL','SAHOL'] and result['missing_symbols']==['SAHOL']
