"""P-0030 supplement: same analysis as P-0030_analyze.py on the 11-name basket (source reused verbatim; only member
list, fixed-L map and file names differ; gate lines untouched). Time wall: legs['entry_ts'] < WALL in the reused source."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'P-0030_analyze.py')).read()
rep = [("MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']",
        "MEMBERS = ['TQQQ', 'SOXL', 'TMF', 'QLD', 'TSLL', 'NVDL', 'BULZ', 'FNGU', 'BITX', 'CONL', 'BITU']"),
       ("{'TQQQ': 3.0, 'SOXL': 3.0, 'BITX': 2.0}", "{'TQQQ': 3.0, 'SOXL': 3.0, 'BITX': 2.0, 'QLD': 2.0, 'BITU': 2.0}"),
       ("'legs.parquet'", "'legs11.parquet'"), ("'selfcheck.csv'", "'selfcheck11.csv'"),
       ("'main_excl.csv' if EXCLUDE_FLAGGED else 'main.csv'", "'main11_excl.csv' if EXCLUDE_FLAGGED else 'main11.csv'")]
for a, b in rep:
    assert a in src, a
    src = src.replace(a, b)
exec(compile(src, os.path.join(HERE, 'P-0030_analyze.py'), 'exec'))
