"""P-0048 POST-HOC diagnostics (written AFTER the main run was seen; every line here is a declared extra variant, none is a criterion).
Reuses P-0048_analyze.py (train only; time wall inside it) and looks closer at the symmetric report cell LD (gap down + volume, long)."""
import os, io, contextlib, runpy
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path(os.path.join(HERE, 'P-0048_analyze.py'))
legs, basket, line, MEMBERS, MSEL = ns['legs'], ns['basket'], ns['line'], ns['MEMBERS'], ns['MSEL']
legs['LD0'] = legs['dn'] & (legs['A'] < MSEL)
for k in (0.0, 0.5, 1.0):
    c = basket(legs, 'LD', +1, k, 'X10')
    print(line(f'LD long 10:00 k{k}', c))
    print(f"    halves {c['h1']:.1f} (n {c['n_h1']}) / {c['h2']:.1f} (n {c['n_h2']})  years {c['y2023']:.1f} / {c['y2024']:.1f} / {c['y2025']:.1f}  drop best5 {c['drop5']:.1f}  win {c['win']:.1f}%  sd {c['sd']:.0f}  "
          f"by member {c['bysym'].reindex(MEMBERS).round(1).to_dict()} n {c['bysym_n'].reindex(MEMBERS).to_dict()}")
c = basket(legs, 'LD', +1, 0.5, 'X10', 'min1'); print(line('LD long 10:00 k0.5 $1 comm', c))
a = basket(legs, 'LD', +1, 0.0, 'X10'); b = basket(legs, 'LD0', +1, 0.0, 'X10')
print(line('LD0 (no volume) long k0', b))
v = a['_db'] - b['_db']
print(f"attention increment on the down side (k0): {a['delta'] - b['delta']:.1f} [{np.nanpercentile(v, 2.5)*1e4:.1f}, {np.nanpercentile(v, 97.5)*1e4:.1f}] p1 {np.nanmean(v <= 0):.3f}")
r = a['bas']['r'].sort_values(ascending=False)
print('LD best 8 days (k0, bp):', [(str(d.date()), round(x * 1e4)) for d, x in r.head(8).items()])
print('LD worst 5 days (k0, bp):', [(str(d.date()), round(x * 1e4)) for d, x in r.tail(5).items()])
