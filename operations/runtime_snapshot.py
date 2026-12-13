"""Açık seçilmiş JSON/SQLite kayıtları için yerel, manifest doğrulamalı snapshot.

Bulut backup değildir. Restore yalnız YENİ dizine yapılır; çalışan botun data
klasörü üzerine yazmaz. SQLite online backup tutarlı WAL snapshot'ı üretir.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tempfile


def _relative(name):
    p = PurePosixPath(name)
    if (not name or p.is_absolute() or '..' in p.parts or '\\' in name
            or str(p) != name or p.suffix not in {'.json', '.sqlite'}
            or any(part.startswith('.') for part in p.parts)):
        raise ValueError('Geçersiz snapshot yolu')
    return p


def _source(root, name):
    p = root.joinpath(*_relative(name).parts)
    if any(parent.is_symlink() for parent in [p, *p.parents] if parent != root.parent):
        raise ValueError('Symlink snapshot kaynağı reddedildi')
    if not p.is_file():
        raise FileNotFoundError(name)
    return p


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _publish(target, build):
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError('Hedef yeni bir dizin olmalı')
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='.runtime-snapshot-', dir=target.parent))
    try:
        result = build(temp)
        if target.exists():
            raise FileExistsError('Hedef artık boş değil')
        os.rename(temp, target)
        return result
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def create_snapshot(source, target, names):
    source = Path(source).absolute()
    names = list(names)
    if not names or len(names) != len(set(names)) or 'manifest.json' in names:
        raise ValueError('Boş/tekrarlı dosya listesi')

    def build(temp):
        entries = []
        for name in names:
            src = _source(source, name)
            dst = temp.joinpath(*_relative(name).parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix == '.sqlite':
                # Salt okunur kaynak bağlantısı: yeni dosya yaratılmaz.
                with closing(sqlite3.connect(src.as_uri() + '?mode=ro', uri=True)) as db:
                    with closing(sqlite3.connect(dst)) as backup:
                        db.backup(backup)
            else:
                payload = src.read_bytes()
                json.loads(payload)  # Bozuk kaydı sağlam backup diye sunma.
                dst.write_bytes(payload)
            entries.append({'path': name, 'sha256': _digest(dst), 'size': dst.stat().st_size})
        manifest = {'version': 1, 'files': entries}
        (temp / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        return manifest
    return _publish(target, build)


def restore_snapshot(snapshot, target):
    snapshot = Path(snapshot).absolute()
    if (snapshot / 'manifest.json').is_symlink():
        raise ValueError('Symlink manifest reddedildi')
    manifest = json.loads((snapshot / 'manifest.json').read_text())
    files = manifest.get('files')
    if manifest.get('version') != 1 or not isinstance(files, list) or not files:
        raise ValueError('Desteklenmeyen manifest')
    names = [r['path'] for r in files]
    if len(names) != len(set(names)) or 'manifest.json' in names:
        raise ValueError('Tekrarlı/rezerve manifest yolu')

    def build(temp):
        for row in files:
            src = _source(snapshot, row['path'])
            dst = temp.joinpath(*_relative(row['path']).parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            if dst.stat().st_size != row['size'] or _digest(dst) != row['sha256']:
                raise ValueError('Snapshot bütünlüğü doğrulanamadı')
            if dst.suffix == '.json':
                json.loads(dst.read_bytes())
            else:
                with closing(sqlite3.connect(dst)) as db:
                    if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                        raise ValueError('SQLite bütünlüğü doğrulanamadı')
        return {'files_verified': len(files), 'restore_verified': True}
    return _publish(target, build)
