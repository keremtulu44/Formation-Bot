"""İzlenen tüm dosyalarda içerik denetimi; uygulama çalıştırmaz, ağ kullanmaz.

Bağımlılıklar: requirements-audit.txt (yalnız denetim ortamına kurulur).
Çalıştır: python scripts/dosya_dogrulama.py
Çıktı: docs/mimari/envanter/DOGRULAMA.csv ve DOGRULAMA_OZET.json.
Geçti = belirtilen kontrol geçti; semantik doğruluk veya canlı kullanım onayı değil.
"""
import ast
from collections import Counter
import configparser
import csv
from datetime import datetime
import gzip
import hashlib
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import re
import subprocess
import tokenize
import tomllib
from urllib.parse import unquote, urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = Path('docs/mimari/envanter')


def local_links(root, name, text):
    """Markdown inline link dosya hedefleri; anchor/reference/HTML linkleri hariç."""
    text = re.sub(r'^\s*(```|~~~).*?^\s*\1\s*$', '', text, flags=re.M | re.S)
    missing = []
    checked = 0
    for match in re.finditer(r'!?\[[^\]\n]*\]\((<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)', text):
        target = match.group(1).strip('<>')
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc or not parsed.path or target.startswith('/'):
            continue
        checked += 1
        path = (root / name).parent / unquote(parsed.path)
        if not path.exists():
            missing.append(target)
    return checked, sorted(set(missing))


class Bars:
    """OHLC tutarlılığı; provider doğruluğu/seans/native uygunluğu iddia edilmez."""
    def __init__(self, temporal_series=True):
        self.temporal_series = temporal_series
        self.rows = 0
        self.issues = Counter()
        self.previous = None
        self.seen = set()
        self.first = None
        self.last = None

    def feed(self, row):
        row = {str(k).lower(): v for k, v in row.items()}
        if not {'open', 'high', 'low', 'close'} <= row.keys():
            return
        self.rows += 1
        try:
            o, h, low, c = [float(row[k]) for k in ('open', 'high', 'low', 'close')]
            if not all(math.isfinite(v) for v in (o, h, low, c)):
                self.issues['ohlc_sonlu_degil'] += 1
            elif low > min(o, c) + 1e-8 or h < max(o, c) - 1e-8 or low > h:
                self.issues['ohlc_geometri'] += 1
            if min(o, h, low, c) <= 0:
                self.issues['pozitif_olmayan_fiyat'] += 1
            if 'volume' in row:
                volume = float(row['volume'])
                if not math.isfinite(volume) or volume < 0:
                    self.issues['gecersiz_hacim'] += 1
                elif volume == 0:
                    self.issues['sifir_hacim'] += 1
        except (TypeError, ValueError):
            self.issues['sayisal_alan_okunamadi'] += 1
        stamp = next((row[k] for k in ('bar_time', 'timestamp', 'datetime', 'date', 'time', 'event_open_time') if k in row), None)
        if stamp is None:
            if self.temporal_series:
                self.issues['zaman_alani_yok'] += 1
            return
        try:
            dt = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
            if dt.tzinfo is None:
                self.issues['saat_dilimi_yok'] += 1
            if self.temporal_series and dt in self.seen:
                self.issues['tekrar_zaman'] += 1
            if self.temporal_series:
                self.seen.add(dt)
            if self.temporal_series and self.previous is not None:
                try:
                    if dt < self.previous:
                        self.issues['sirali_degil'] += 1
                except TypeError:
                    self.issues['karisik_saat_dilimi'] += 1
            self.previous = dt
            self.first = self.first or str(stamp)
            self.last = str(stamp)
        except (TypeError, ValueError):
            self.issues['zaman_okunamadi'] += 1


def audit(root, name):
    path = root / name
    checks, warnings = [], []
    metrics = {}
    derived = name.startswith(OUT.as_posix() + '/')
    result = {'yol': name, 'sonuc': '', 'kontroller': '', 'uyarilar': '',
              'olcumler': '', 'sha256': '', 'semantik_onay': 'verilmedi'}
    try:
        if not path.is_file():
            raise ValueError('İzlenen dosya çalışma ağacında bulunamadı')
        if derived:
            result.update(sonuc='uretilmis_envanter', kontroller='kendi_cikti_dongusu_disinda')
            return result
        data = path.read_bytes()
        result['sha256'] = hashlib.sha256(data).hexdigest()
        metrics['bayt'] = len(data)
        if not data:
            warnings.append('bos_dosya; placeholder_olabilir')
        suffix = path.suffix.lower()
        # Araştırma tablolarında aynı mum birden çok olay/model için geçebilir.
        bars = Bars(temporal_series=name.startswith(('backfill_data/', 'capraz_piyasa_data/', 'bot_data/')))
        if suffix == '.py':
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=name)
            checks.append('python_ast')
            metrics['fonksiyon'] = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree))
            metrics['sinif'] = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
        elif suffix in {'.csv', '.gz'}:
            opener = gzip.open if suffix == '.gz' else open
            with opener(path, 'rt', encoding='utf-8-sig', newline='') as stream:
                reader = csv.reader(stream, strict=True)
                header = next(reader, [])
                if not header:
                    warnings.append('csv_baslik_yok')
                if len(set(header)) != len(header):
                    warnings.append('csv_tekrar_baslik')
                count = malformed = 0
                for row in reader:
                    count += 1
                    if len(row) != len(header):
                        malformed += 1
                    else:
                        bars.feed(dict(zip(header, row)))
                metrics.update(satir=count, kolon=len(header), kolon_sayisi_uyusmayan=malformed)
                if malformed:
                    warnings.append('csv_kolon_sayisi_uyusmazligi')
            checks.append('gzip_crc_csv' if suffix == '.gz' else 'csv_yapi')
        elif suffix == '.json':
            duplicates, nonstandard = [], []

            def pairs(items):
                obj = {}
                for k, v in items:
                    if k in obj:
                        duplicates.append(k)
                    obj[k] = v
                return obj

            obj = json.loads(data.decode('utf-8-sig'), object_pairs_hook=pairs,
                             parse_constant=lambda value: nonstandard.append(value))
            checks.append('json_parse')
            metrics.update(json_tekrar_anahtar=len(duplicates), json_standart_disi_sayi=len(nonstandard))
            if duplicates:
                warnings.append('json_tekrar_anahtar')
            if nonstandard:
                warnings.append('json_NaN_Infinity')
            if isinstance(obj, list):
                metrics['liste_uzunlugu'] = len(obj)
                for row in obj:
                    if isinstance(row, dict):
                        bars.feed(row)
        elif suffix == '.png':
            from PIL import Image
            with Image.open(path) as image:
                metrics.update(genislik=image.width, yukseklik=image.height)
                image.verify()
            checks.append('pillow_verify')
        elif suffix == '.zip':
            with zipfile.ZipFile(path) as archive:
                damaged = archive.testzip()
                if damaged:
                    raise ValueError('ZIP CRC hatası')
                metrics['uye'] = len(archive.infolist())
            checks.append('zip_crc; cikartma_yok')
        elif suffix == '.pdf':
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data), strict=True)
            metrics['sayfa'] = len(reader.pages)
            checks.append('pdf_yapi_sayfa; gorsel_semantik_yok')
        else:
            text = data.decode('utf-8-sig')
            checks.append('utf8_okunabilirlik')
            metrics['satir'] = len(text.splitlines())
            if suffix in {'.yaml', '.yml'}:
                import yaml
                yaml.safe_load(text)
                checks.append('yaml_safe_parse; github_semantigi_yok')
            elif suffix == '.toml':
                tomllib.loads(text)
                checks.append('toml_parse')
            elif suffix in {'.ini', '.service'}:
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                parser.read_string(text)
                checks.append('ini_parse')
            elif suffix == '.html':
                HTMLParser().feed(text)
                checks.append('html_tokenize; browser_testi_yok')
            elif suffix == '.sh':
                completed = subprocess.run(['bash', '-n', str(path)], capture_output=True, text=True)
                if completed.returncode:
                    raise ValueError('bash -n: ' + completed.stderr[:300])
                checks.append('bash_syntax; calistirma_yok')
            elif suffix == '.md':
                count, missing = local_links(root, name, text)
                metrics['yerel_inline_link'] = count
                metrics['bulunamayan_hedefler'] = missing
                if missing:
                    warnings.append('yerel_belge_hedefi_yok')
                checks.append('markdown_inline_dosya_hedefleri; anchor_haric')
            elif suffix == '.sql':
                from pglast import parse_sql
                metrics['sql_ifade'] = len(parse_sql(text))
                checks.append('postgresql_gramer; db_uygulama_yetki_testi_yok')
            elif suffix == '.ps1':
                warnings.append('powershell_gramer_ve_yurutme_kontrolu_yok')
        if bars.rows:
            metrics.update(ohlc_satir=bars.rows, tek_seri_zaman_kontrolu=bars.temporal_series,
                           ohlc_uyari=dict(sorted(bars.issues.items())),
                           ilk_zaman=bars.first, son_zaman=bars.last)
            checks.append('ohlc_sayisal_geometri_zaman')
            warnings.extend('bar_' + k for k in sorted(bars.issues))
        result['sonuc'] = 'uyari' if warnings else 'gecti'
    except Exception as exc:  # noqa: BLE001 - bir dosya hatası diğerlerinin denetimini kesmesin
        result['sonuc'] = 'hata'
        warnings.append(type(exc).__name__ + ': ' + str(exc)[:400])
    result.update(kontroller=';'.join(checks), uyarilar=';'.join(warnings),
                  olcumler=json.dumps(metrics, ensure_ascii=False, sort_keys=True))
    return result


def main():
    paths = sorted(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
    rows = [audit(ROOT, name) for name in paths]
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    measurements = [json.loads(r['olcumler']) for r in rows if r['olcumler']]
    summary = {'dosya_sayisi': len(rows), 'sonuclar': dict(Counter(r['sonuc'] for r in rows)),
               'python_surum': __import__('sys').version.split()[0],
               'ohlc_satir_toplam': sum(m.get('ohlc_satir', 0) for m in measurements),
               'csv_satir_toplam': sum(m.get('satir', 0) for m in measurements if 'kolon' in m),
               'yerel_inline_link_toplam': sum(m.get('yerel_inline_link', 0) for m in measurements),
               'kontrol_uyarilari': dict(Counter(w for r in rows if r['sonuc'] == 'uyari'
                                               for w in r['uyarilar'].split(';') if w)),
               'hatalar': [{'yol': r['yol'], 'hata': r['uyarilar']} for r in rows if r['sonuc'] == 'hata'],
               'sinir': 'Format/statik bütünlük; semantik onay, provider doğruluğu, canlı kullanım veya restore kanıtı değildir.'}
    target = ROOT / OUT
    target.mkdir(parents=True, exist_ok=True)
    (target / 'DOGRULAMA.csv').write_text(stream.getvalue(), encoding='utf-8')
    (target / 'DOGRULAMA_OZET.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary['hatalar']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
