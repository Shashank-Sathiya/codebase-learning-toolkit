#!/usr/bin/env python3
"""File x month commit heatmap for a path in a git repo.

Usage: python churn_chart.py <repo> [subpath] [--since YYYY-MM-DD] [--top N] [--out churn.html]
Stdlib only.
"""
import argparse
import json
import subprocess
from collections import Counter, defaultdict

HTML = r'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Churn Heatmap</title>
<style>:root{--bg:#fbfbfa;--fg:#1d1d1b;--mut:#6b6b66;--c:47,111,223}@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe7;--mut:#9a9993;--c:122,167,255}}
body{background:var(--bg);color:var(--fg);font:13px system-ui,sans-serif;margin:16px}table{border-collapse:collapse}td,th{padding:0;font-weight:normal}
td.c{width:16px;height:16px;border:1px solid var(--bg)}th.f{text-align:right;padding-right:8px;color:var(--mut);white-space:nowrap;font-family:ui-monospace,monospace}
th.m{writing-mode:vertical-rl;transform:rotate(180deg);color:var(--mut);font-size:11px;padding-bottom:4px}.w{overflow-x:auto}</style></head><body>
<h1 style="font-size:18px">Commit churn: __TITLE__</h1><p style="color:var(--mut)">Rows: most-changed files. Columns: months. Darker = more commits touching that file. Hover for counts.</p><div class=w id=t></div>
<script>const D=__DATA__;let h='<table><tr><th></th>'+D.months.map(m=>`<th class=m>${m}</th>`).join('')+'<th></th></tr>';
for(const f of D.files){h+=`<tr><th class=f>${f}</th>`+D.months.map(m=>{const v=(D.cells[f]||{})[m]||0;const a=v?Math.min(1,.15+v/D.max):0;return `<td class=c title="${f} ${m}: ${v}" style="background:rgba(var(--c),${a})"></td>`}).join('')+`<td style="padding-left:6px;color:var(--mut)">${D.totals[f]}</td></tr>`}
document.getElementById('t').innerHTML=h+'</table>';</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('repo')
    ap.add_argument('path', nargs='?', default='.')
    ap.add_argument('--since', default='2024-01-01')
    ap.add_argument('--top', type=int, default=30)
    ap.add_argument('--out', default='churn.html')
    a = ap.parse_args()
    log = subprocess.run(['git', '-C', a.repo, 'log', f'--since={a.since}', '--format=@%ad',
                          '--date=format:%Y-%m', '--name-only', '--', a.path],
                         capture_output=True, text=True, check=True).stdout
    cells = defaultdict(Counter)
    totals = Counter()
    month = None
    months = set()
    for line in log.splitlines():
        if line.startswith('@'):
            month = line[1:]
            months.add(month)
        elif line.strip():
            cells[line][month] += 1
            totals[line] += 1
    files = [f for f, _ in totals.most_common(a.top)]
    months = sorted(months)
    mx = max((cells[f][m] for f in files for m in months), default=1)
    data = {'files': files, 'months': months, 'max': mx, 'totals': {f: totals[f] for f in files},
            'cells': {f: dict(cells[f]) for f in files}}
    title = f"{a.path} since {a.since}"
    with open(a.out, 'w', encoding='utf-8') as fh:
        fh.write(HTML.replace('__DATA__', json.dumps(data)).replace('__TITLE__', title))
    print(f'{len(files)} files x {len(months)} months -> {a.out}')
    for f in files[:10]:
        print(f'{totals[f]:5d}  {f}')


if __name__ == '__main__':
    main()
