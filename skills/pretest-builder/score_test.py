#!/usr/bin/env python3
"""Score an answers file against an answer key produced by pretest-builder.

Usage: python score_test.py answer-key.md answers.md [--short Q=points ...] [--points spec]

Multiple-choice answers are scored automatically (first A-D letter on the line).
Short/ordering answers need a manual score via --short 7=1 21=1 ... (from the rubric).
--points "1-19:1,20-22:2,23-24:2.5,25-32:1" sets per-question maxima.
"""
import argparse, re

def parse_points(spec):
    pts = {}
    for part in spec.split(','):
        rng, p = part.split(':'); a, _, b = rng.partition('-')
        for q in range(int(a), int(b or a) + 1): pts[q] = float(p)
    return pts

ap = argparse.ArgumentParser()
ap.add_argument('key'); ap.add_argument('answers')
ap.add_argument('--short', nargs='*', default=[])
ap.add_argument('--points', default='1-19:1,20-22:2,23-24:2.5,25-32:1')
a = ap.parse_args()
pts = parse_points(a.points)
key = {int(q): l for q, l in re.findall(r'^\| (\d+) \| \*\*([A-D])\*\*', open(a.key, encoding='utf-8').read(), re.M)}
ans = {int(q): t.strip() for q, t in re.findall(r'^(\d+)\.\s*(.*)$', open(a.answers, encoding='utf-8').read(), re.M)}
manual = {int(k): float(v) for k, v in (s.split('=') for s in a.short)}
total = got = 0; rows = []
for q in sorted(pts):
    mx = pts[q]; total += mx
    if q in key:
        m = re.match(r'([A-D])\b', ans.get(q, ''))
        s = mx if m and m.group(1) == key[q] else 0
        mark = f"{m.group(1) if m else '-'} vs {key[q]}"
    else:
        s = manual.get(q); mark = 'manual'
        if s is None: s = 0; mark = 'manual (NOT SCORED)'
    got += s; rows.append(f'| {q} | {mark} | {s:g}/{mx:g} |')
print('| Q | answer vs key | points |\n|---|---|---|'); print('\n'.join(rows))
print(f'\n**Total: {got:g} / {total:g} ({100*got/total:.0f}%)**')
