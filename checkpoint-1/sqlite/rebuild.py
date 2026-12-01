#!/usr/bin/env python3
"""Сборка новой демонстрационной БД с проверкой; исходные файлы кейса не читает."""
import argparse
import os
import sqlite3
import tempfile
from pathlib import Path
from verify import verify

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path, default=ROOT/'platilegko-v1.sqlite')
args = parser.parse_args()
target = args.output.resolve()
if target.exists():
    parser.error(f'Файл уже существует: {target}; выберите новый --output (существующие БД не перезаписываем)')
fd, temporary = tempfile.mkstemp(prefix='platilegko-', suffix='.sqlite', dir=target.parent)
os.close(fd)
try:
    with sqlite3.connect(temporary) as db:
        db.execute('PRAGMA foreign_keys=ON')
        for name in ('schema.sql', 'demo-data.sql'):
            db.executescript((ROOT/name).read_text(encoding='utf-8'))
        verify(db)
    os.chmod(temporary, 0o644)
    os.link(temporary,target)  # Атомарно отказывает, если другой процесс уже занял имя.
    print(f'Собрано: {target}')
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
