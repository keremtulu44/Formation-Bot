"""Git izlenen + izlenmeyen (ama yok sayılmayan) dosyaların metadata envanteri; içerik veya canlı servis dışarı gönderilmez.

Etiketler ilk tarama önerisidir, kullanılmama/silme kararı değildir.
Çalıştır: python scripts/nitelendirme_envanteri.py [--check]

SIRA ÖNEMLİ: `docs/mimari/DOSYA_HARITASI.html` de envantere girer ve içeriği
`dosya_haritasi.py` üretiminden gelir. Bu yüzden önce `python
scripts/dosya_haritasi.py`, sonra bu betik koşmalıdır; ters sıra "envanter eski"
hatası verir (CI adımları da bu sıradadır).
"""
import argparse
import csv
from fnmatch import fnmatchcase
import hashlib
import os
import io
import json
from pathlib import Path
import re
import subprocess

from dosya_haritasi import index

ROOT = Path(__file__).resolve().parents[1]
OUT = Path('docs/mimari/envanter')
TEXT = {'.py', '.md', '.txt', '.sql', '.yaml', '.yml', '.toml', '.ini', '.sh', '.ps1'}


def role(path):
    """Yalnız konum/uzantı kuralı; çalışma zamanı etkinliğini iddia etmez."""
    p = Path(path)
    top = p.parts[0]
    if top == 'tests':
        return 'test', 'test_adayi'
    if top in {'backfill_data', 'capraz_piyasa_data'}:
        return 'tarihsel_veri', 'referans_adayi'
    if top == 'bot_data':
        return 'seed_veri', 'referans_adayi'
    if top == 'docs':
        if 'arsiv' in p.parts:
            return 'belge_arsivi', 'arsiv_adayi'
        if p.suffix in {'.gz', '.csv', '.json', '.png'}:
            return 'arastirma_kanit_veya_fixture', 'inceleme_gerekli'
        return 'belge', 'inceleme_gerekli'
    if top == 'research':
        return 'arastirma_kodu', 'inceleme_gerekli'
    if top == 'scripts':
        return 'arac_betigi', 'inceleme_gerekli'
    if p.suffix == '.py':
        return 'uygulama_kodu_adayi', 'inceleme_gerekli'
    return 'ayar_kaynak_veya_diger', 'inceleme_gerekli'


def load_rules(root):
    path = root / 'docs/mimari/NITELENDIRME_KURALLARI.json'
    if not path.exists():
        return []  # Küçük test depoları; bilinmeyeni açıkça işaretle.
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('surum') != 1 or not isinstance(data.get('kurallar'), list):
        raise ValueError('Geçersiz nitelendirme kural şeması')
    seen = set()
    for rule in data['kurallar']:
        required = {'id', 'patterns', 'rol', 'amac', 'kanit', 'koruma', 'inceleme'}
        if not required <= rule.keys() or rule['id'] in seen:
            raise ValueError('Eksik/tekrarlı nitelendirme kuralı')
        if not rule['patterns'] or not all(isinstance(p, str) for p in rule['patterns']):
            raise ValueError('Kural desenleri boş veya geçersiz')
        if not rule['kanit'] or any(not (root / p).is_file() for p in rule['kanit']):
            raise ValueError(f"Kural kanıtı eksik: {rule['id']}")
        seen.add(rule['id'])
    return data['kurallar']


def qualify(name, rules):
    for rule in rules:
        if any(fnmatchcase(name, pattern) for pattern in rule['patterns']):
            group = rule['id']
            parts = Path(name).parts
            if group == 'arastirma_kumeleri':
                # sonuclar/<koşu> ile doğrudan araştırma klasörleri ayrı tutulur.
                if len(parts) > 3 and parts[2] in {
                        'ortak', 'domain', 'stabil', 'formasyon', 'alarm',
                        'capraz_piyasa', 'hafta_sonu', 'ai', 'hareket_risk'}:
                    if len(parts) > 5 and parts[3] == 'sonuclar':
                        group += '/' + '/'.join(parts[2:5])
                    elif len(parts) > 4:
                        group += '/' + '/'.join(parts[2:4])
                    else:
                        group += '/' + parts[2] + '/referans_belgeler'
                elif len(parts) > 3 and parts[2] == 'sonuclar':
                    group += '/' + '/'.join(parts[2:4])
                elif len(parts) > 3:
                    group += '/' + parts[2]
                else:
                    group += '/referans_belgeler'
            return group, rule
    return 'eslesmeyen', {'rol': 'belirsiz', 'amac': 'inceleme bekliyor',
                          'kanit': [], 'koruma': 'karar_yok', 'inceleme': 'incelenmedi'}


def build(root):
    # `dosya_haritasi.index` ile AYNI liste: izlenen + izlenmeyen ama .gitignore'a
    # takılmayan dosyalar. Yalnız `git ls-files` kullanmak, yeni dosya commit'ten
    # ÖNCE envanter üretildiğinde bayat kayıt üretir (CI "--check" kırılır);
    # temiz çalışma ağacı ile kirli ağaç aynı envanteri vermelidir.
    paths = sorted(filter(None, subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
        cwd=root).decode().split('\0')))
    # Kendi çıktıları envantere girer, kendi kendine referans/hash döngüsü yaratmaz.
    source_paths = [p for p in paths if not p.startswith(OUT.as_posix() + '/')]
    known = set(source_paths)
    rules = load_rules(root)
    graph = index(root)
    incoming = {p: [] for p in paths}
    for caller, targets in graph.items():
        for target, lines in targets.items():
            if target in incoming:
                incoming[target].append(f'{caller}:' + ','.join(map(str, lines)))
    refs = {p: set() for p in paths}
    for name in source_paths:
        f = root / name
        if f.suffix not in TEXT or not f.is_file() or f.stat().st_size > 2_000_000:
            continue
        text = f.read_text(encoding='utf-8', errors='replace')
        for token in re.findall(r'[\w./-]+', text):
            candidates = {token}
            # Markdown ve betiklerde belgeye göreli yolları da dene.
            candidates.add(os.path.normpath(str(Path(name).parent / token)))
            for target in candidates & known:
                if target != name:
                    refs[target].add(name)
    rows = []
    for name in paths:
        f = root / name
        category, status = role(name)
        group, rule = qualify(name, rules)
        generated = name.startswith(OUT.as_posix() + '/')
        exists = f.is_file()
        digest = hashlib.sha256(f.read_bytes()).hexdigest() if exists and not generated else ''
        rows.append({
            'yol': name, 'rol_onerisi': category, 'durum_onerisi': status,
            'kume': group, 'kume_rolu': rule['rol'], 'amac': rule['amac'],
            'kume_kaniti': ';'.join(rule['kanit']),
            'inceleme_duzeyi': rule['inceleme'],
            'koruma_politikasi': rule['koruma'],
            'dosya_bazinda_semantik_onay': 'bekliyor',
            'siniflandirma_kaniti': 'konum_uzanti_kurali; insan_denetimi_bekliyor',
            'bayt': f.stat().st_size if exists and not generated else '',
            'sha256': digest,
            'statik_import_edenler': ';'.join(sorted(incoming[name])),
            'metinsel_yol_atiflari': ';'.join(sorted(refs[name])),
            'git_korumasi': 'izlenen; uzak_yedek_dogrulanmadi',
            'runtime_kullanim': 'dogrulanmadi',
            'yeniden_uretim': 'dosya_bazinda_dogrulanmadi',
            'karar': 'silme_tasima_yok; incele',
        })
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    hashes = {}
    for row in rows:
        if row['sha256']:
            hashes.setdefault(row['sha256'], []).append(row['yol'])
    groups = []
    for group in sorted({r['kume'] for r in rows}):
        members = [r for r in rows if r['kume'] == group]
        names = {r['yol'] for r in members}
        consumers = {c.split(':')[0] for r in members
                     for c in r['statik_import_edenler'].split(';') if c}
        mentions = {c for r in members for c in r['metinsel_yol_atiflari'].split(';') if c}
        groups.append({'kume': group, 'dosya_sayisi': len(members),
                       'bayt': sum(int(r['bayt'] or 0) for r in members),
                       'amac': members[0]['amac'], 'kanit': members[0]['kume_kaniti'],
                       'dis_import_tuketicileri': ';'.join(sorted(consumers - names)),
                       'dis_metinsel_atiflar': ';'.join(sorted(mentions - names)),
                       'karar': 'dosya_bazinda_onay_bekliyor; silme_yok'})
    group_stream = io.StringIO(newline='')
    group_writer = csv.DictWriter(group_stream, fieldnames=list(groups[0]), lineterminator='\n')
    group_writer.writeheader()
    group_writer.writerows(groups)
    summary = {
        'kume_sayisi': len(groups),
        'eslesmeyen_dosyalar': [r['yol'] for r in rows if r['kume'] == 'eslesmeyen'],
        'kok_inceleme_kuyrugu': [r['yol'] for r in rows if r['kume'] == 'kok'],
        'semantik_onay_bekleyen': len(rows),
        'kapsam': 'git ls-files; runtime ve uzak depo kapsam disi',
        'dosya_sayisi': len(rows),
        'roller': {r: sum(x['rol_onerisi'] == r for x in rows)
                   for r in sorted({x['rol_onerisi'] for x in rows})},
        'ayni_icerik_gruplari': [v for v in hashes.values() if len(v) > 1],
        'uyari': 'Ayni hash gereksizlik; atif/import yoklugu kullanilmama kaniti degildir.',
    }
    return {'DOSYALAR.csv': stream.getvalue(),
            'KUMELER.csv': group_stream.getvalue(),
            'OZET.json': json.dumps(summary, ensure_ascii=False, indent=2) + '\n'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for name, content in build(ROOT).items():
        path = ROOT / OUT / name
        if args.check:
            if not path.exists() or path.read_text(encoding='utf-8') != content:
                raise SystemExit(f'Envanter eski: {path.relative_to(ROOT)}')
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
    print('Envanter doğrulandı.' if args.check else 'Envanter üretildi; etiketler ön sınıflandırmadır.')


if __name__ == '__main__':
    main()
