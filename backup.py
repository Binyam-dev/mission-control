from pathlib import Path
import sqlite3,datetime
root=Path(__file__).resolve().parent
source=root/'mission-control.db'
target=root/'backups'
target.mkdir(exist_ok=True)
name='mission-control-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'
with sqlite3.connect(source) as src, sqlite3.connect(target/name) as dst:
 src.backup(dst)
 print('backup:',name,'integrity:',dst.execute('PRAGMA integrity_check').fetchone()[0])

for stale in sorted(target.glob('mission-control-*.db'),reverse=True)[30:]:
 stale.unlink()
