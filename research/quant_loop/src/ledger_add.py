"""Main-session helper: append one row to the main ledger table and one to the 可能性评估 table.
usage: ledger_add.py ID 'main row (without leading |)' 'prior row (without leading |)'"""
import sys
pid, main, prior = sys.argv[1:4]
L = open('LEDGER.md').read().split('\n')
assert not any(l.startswith(f'| {pid} |') for l in L), 'already there'
hdr = next(n for n, l in enumerate(L) if l.startswith('## 可能性评估记录'))
i = max(n for n, l in enumerate(L[:hdr]) if l.startswith('| P-'))
L.insert(i + 1, f'| {pid} | {main.strip().strip("|").strip()} |')
j = max(n for n, l in enumerate(L) if n > hdr and l.startswith('| P-'))
L.insert(j + 1, f'| {pid} | {prior.strip().strip("|").strip()} |')
open('LEDGER.md', 'w').write('\n'.join(L))
