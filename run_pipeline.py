"""Run: python run_pipeline.py  (downloads the dataset if data/raw is empty)."""
import io, re, urllib.request, zipfile
from pathlib import Path
import duckdb, pandas as pd

ROOT = Path(__file__).parent
RAW, CLEAN, OUT = ROOT/'data/raw', ROOT/'data/clean', ROOT/'outputs'
URL = 'https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip'

def fetch():
    if (RAW/'orders.csv').exists(): return
    RAW.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(URL).read()))
    for n in z.namelist():
        if not n.endswith('/'): (RAW/Path(n).name).write_bytes(z.read(n))

def connect():
    fetch()
    con = duckdb.connect()
    for name, f, opt in [('raw_orders','orders.csv',', all_varchar=true'), ('stores','stores.csv',''),
                         ('experiment','experiment_assignment.csv',''), ('rider_cost','cost_rider_by_hour.csv',''),
                         ('customers','customers.csv','')]:
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_csv_auto('{RAW/f}', header=true{opt})")
    for f in ['01_clean.sql','02_model.sql']:
        con.execute((ROOT/'sql'/f).read_text())
    return con

def questions(con):
    text = (ROOT/'sql/03_questions.sql').read_text()
    for m in re.finditer(r'-- Q(\d+): (.*?)\n(.*?);\n', text, re.S):
        yield int(m[1]), m[2], m[3], con.execute(m[3]).df()

if __name__ == '__main__':
    CLEAN.mkdir(parents=True, exist_ok=True); OUT.mkdir(exist_ok=True)
    con = connect()
    md = ['# Answer table\n']
    for n, title, sql, df in questions(con):
        print(f'\nQ{n} {title}\n{df.to_string(index=False)}')
        md.append(f'## Q{n}. {title}\n\n```\n{df.to_string(index=False)}\n```\n\n```sql\n{sql}\n```\n')
    (OUT/'answer_table.md').write_text('\n'.join(md))
    econ = con.execute((ROOT/'sql/04_unit_economics.sql').read_text()).df()
    econ.to_csv(OUT/'unit_economics.csv', index=False)
    print(econ[econ.city=='All cities'].to_string(index=False))
    print(econ[econ.hour_band=='00-04 Night'].to_string(index=False))
    for t in ['orders','store_nights']:
        con.execute(f"COPY {t} TO '{CLEAN/(t+'.parquet')}' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"COPY experiment TO '{CLEAN/'experiment.parquet'}' (FORMAT parquet)")
    print(con.execute("""SELECT (SELECT count(*) FROM stg) raw,(SELECT count(*) FROM dedup) dedup,
      (SELECT count(*) FROM dedup WHERE is_test) test,(SELECT count(*) FROM clean) clean,
      (SELECT count(*) FROM refunds) refunds,(SELECT count(*) FROM clean WHERE status='CANCELLED') cancelled,
      (SELECT count(*) FROM orders) delivered,(SELECT count(*) FROM stg WHERE city_raw<>city) city_fixed,
      (SELECT count(*) FROM stg WHERE city IS NULL) city_null,
      (SELECT count(*) FROM store_nights WHERE n_orders=0) empty_nights, (SELECT count(*) FROM store_nights) store_nights""").df().T)
