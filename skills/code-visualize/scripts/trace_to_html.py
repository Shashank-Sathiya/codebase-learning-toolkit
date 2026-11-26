#!/usr/bin/env python3
"""Render a path-trace trace.json as an interactive swimlane page.

Usage: python trace_to_html.py traces/<slug>/trace.json [--repo PATH] [--out trace.html]
With --repo, each hop embeds the cited source lines so you can read them inline.
"""
import argparse
import json
import re
from pathlib import Path

HTML = r'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Path Trace</title>
<style>:root{--bg:#fbfbfa;--fg:#1d1d1b;--mut:#6b6b66;--line:#d9d8d3;--acc:#2f6fdf;--b:#d0542c;--card:#fff;--code:#f3f2ee}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe7;--mut:#9a9993;--line:#34332f;--acc:#7aa7ff;--b:#ff8a5c;--card:#1f1f1d;--code:#262624}}
body{background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,sans-serif;margin:0 auto;max-width:980px;padding:16px}
h1{font-size:20px}.q{color:var(--mut)}.lanes{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}.lane{font-size:12px;padding:2px 8px;border-radius:99px;border:1px solid var(--line)}
.hop{display:grid;grid-template-columns:40px 1fr;gap:10px;border-left:2px solid var(--line);margin-left:18px;padding:0 0 14px 0;position:relative}
.n{position:absolute;left:-15px;top:0;width:28px;height:28px;border-radius:50%;background:var(--card);border:2px solid var(--acc);display:grid;place-items:center;font-size:12px;font-weight:600}
.hop.bd .n{border-color:var(--b)}.body{grid-column:2;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;cursor:pointer}
.loc{font-family:ui-monospace,monospace;font-size:12px;color:var(--acc)}.actor{font-size:12px;color:var(--mut)}.bdl{color:var(--b);font-size:12px;font-weight:600}
pre{background:var(--code);padding:8px;border-radius:6px;overflow:auto;font-size:12px;display:none;margin:8px 0 0}.open pre{display:block}
.notes li{margin:4px 0}</style></head><body><h1>Path trace</h1><p class=q id=q></p><div class=lanes id=lanes></div><div id=hops></div>
<h2 style="font-size:16px">Notes & unresolved</h2><ul class=notes id=notes></ul>
<script>const T=__DATA__;document.getElementById('q').textContent=T.question+(T.commit?` (at ${T.commit})`:'');
const actors=[...new Set(T.hops.map(h=>h.actor))];document.getElementById('lanes').innerHTML=actors.map(a=>`<span class=lane>${a}</span>`).join('');
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
document.getElementById('hops').innerHTML=T.hops.map(h=>`<div class="hop ${h.process_boundary?'bd':''}"><div class=n>${h.id}</div><div class=body onclick="this.classList.toggle('open')">
<div class=actor>${esc(h.actor)}${h.process_boundary?' <span class=bdl>· process boundary</span>':''}</div><b>${esc(h.function)}</b> — ${esc(h.action)}
<div class=loc>${esc(h.location)}${h.data?' · data: '+esc(h.data):''}${h.branch?' · if '+esc(h.branch):''}</div>${h.source?`<pre>${esc(h.source)}</pre>`:''}</div></div>`).join('');
document.getElementById('notes').innerHTML=[...(T.notes||[]),...(T.unresolved||[]).map(u=>'Unresolved: '+u)].map(n=>`<li>${esc(n)}</li>`).join('');</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('trace')
    ap.add_argument('--repo')
    ap.add_argument('--out')
    a = ap.parse_args()
    t = json.loads(Path(a.trace).read_text(encoding='utf-8'))
    if a.repo:
        for h in t['hops']:
            m = re.match(r'(.+?):(\d+)(?:-(\d+))?$', h.get('location', ''))
            if not m:
                continue
            f = Path(a.repo) / m.group(1)
            if f.exists():
                lines = f.read_text(encoding='utf-8', errors='replace').splitlines()
                s, e = int(m.group(2)), int(m.group(3) or m.group(2))
                e = min(e, s + 40)
                h['source'] = '\n'.join(f'{i:5d}  {lines[i-1]}' for i in range(s, min(e, len(lines)) + 1))
    out = a.out or str(Path(a.trace).with_suffix('.html'))
    Path(out).write_text(HTML.replace('__DATA__', json.dumps(t)), encoding='utf-8')
    print('wrote', out)


if __name__ == '__main__':
    main()
