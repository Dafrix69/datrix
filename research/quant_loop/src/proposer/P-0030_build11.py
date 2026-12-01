"""P-0030 supplement: same build as P-0030_build.py on the 11-name protocol basket (source reused verbatim, only the
member list, the underlying map and output file names differ). Time wall: inside levetf_common.load_bars + train()."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'P-0030_build.py')).read()
rep = [("MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']",
        "MEMBERS = ['TQQQ', 'SOXL', 'TMF', 'QLD', 'TSLL', 'NVDL', 'BULZ', 'FNGU', 'BITX', 'CONL', 'BITU']"),
       ("'BITX': 'IBIT'}", "'BITX': 'IBIT', 'QLD': 'QQQ', 'BITU': 'IBIT'}"),
       ("'legs.parquet'", "'legs11.parquet'"), ("'selfcheck.csv'", "'selfcheck11.csv'"), ("'lev.csv'", "'lev11.csv'")]
for a, b in rep:
    assert a in src, a
    src = src.replace(a, b)
exec(compile(src, os.path.join(HERE, 'P-0030_build.py'), 'exec'))
