#!/usr/bin/env python3
"""Build a self-contained interactive tour page from tour.json.

Usage: python build_tour.py tour.json --repo <repo> [--out tour.html]
"""
import argparse
import json
import sys
from pathlib import Path

HTML = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>
:root{--bg:#fbfbfa;--fg:#1d1d1b;--mut:#6b6b66;--line:#d9d8d3;--acc:#2f6fdf;--card:#fff;--code:#f3f2ee;--ok:#2e8b57}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe7;--mut:#9a9993;--line:#34332f;--acc:#7aa7ff;--card:#1f1f1d;--code:#232321;--ok:#6fcf97}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,sans-serif;display:grid;grid-template-columns:280px 1fr;min-height:100vh}
nav{border-right:1px solid var(--line);padding:16px;overflow:auto;max-height:100vh;position:sticky;top:0}nav h1{font-size:16px;margin:0 0 4px}nav .m{color:var(--mut);font-size:12px}
nav h3{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);margin:16px 0 4px}nav a{display:block;padding:3px 6px;border-radius:5px;color:var(--fg);text-decoration:none;font-size:13px;cursor:pointer}
nav a.on{background:var(--acc);color:#fff}nav a.done::before{content:"✓ ";color:var(--ok)}nav a.on.done::before{color:#fff}
main{padding:24px clamp(16px,4vw,48px);max-width:960px}.loc{font-family:ui-monospace,monospace;font-size:13px;color:var(--acc)}
pre{background:var(--code);border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font:12.5px/1.5 ui-monospace,monospace}
.ln{color:var(--mut);user-select:none;display:inline-block;width:4.5em}.look{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px}
.check{border-left:3px solid var(--acc);padding:6px 12px;margin:16px 0}button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
.ans{display:none;margin-top:8px}.ans.show{display:block}.bar{display:flex;gap:8px;justify-content:space-between;margin-top:24px;align-items:center}.hint{color:var(--mut);font-style:italic}
.prog{height:4px;background:var(--line);border-radius:2px;margin:8px 0 16px}.prog i{display:block;height:100%;background:var(--acc);border-radius:2px}
@media (max-width:760px){body{grid-template-columns:1fr}nav{position:static;max-height:none;border-right:0;border-bottom:1px solid var(--line)}}
</style></head><body><nav id=nav></nav><main id=main></main>
<script>
const T=__DATA__;const S=[];T.chapters.forEach((c,ci)=>c.stops.forEach(s=>S.push({...s,ci,chapter:c.title})));
const KEY='tour:'+T.title;let done=new Set();try{done=new Set(JSON.parse(localStorage.getItem(KEY)||'[]'))}catch(e){}
let cur=0;try{cur=Math.min(S.length-1,+(location.hash.slice(1))||0)}catch(e){}
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const md=s=>esc(s).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>').replace(/\n\n/g,'</p><p>');
function nav(){let h=`<h1>${esc(T.title)}</h1><div class=m>${esc(T.repo)} @ ${esc(T.commit)}<br>${esc(T.audience||'')}</div>`;let ci=-1;
 S.forEach((s,i)=>{if(s.ci!==ci){ci=s.ci;h+=`<h3>${esc(s.chapter)}</h3>`}h+=`<a class="${i===cur?'on':''} ${done.has(s.id)?'done':''}" data-i=${i}>${esc(s.title)}</a>`});
 const n=document.getElementById('nav');n.innerHTML=h;n.querySelectorAll('a').forEach(a=>a.onclick=()=>go(+a.dataset.i))}
function go(i){cur=Math.max(0,Math.min(S.length-1,i));location.hash=cur;render();nav();window.scrollTo(0,0)}
function render(){const s=S[cur];const code=(s.code||[]).map(([n,l])=>`<span class=ln>${n}</span>${esc(l)}`).join('\n');
 document.getElementById('main').innerHTML=`<div class=m>${esc(s.chapter)} · stop ${cur+1} of ${S.length}</div><div class=prog><i style="width:${(cur+1)/S.length*100}%"></i></div>
 <h2>${esc(s.title)}</h2><div class=loc>${esc(s.file)}:${s.lines[0]}-${s.lines[1]}</div><pre>${code||'(excerpt missing)'}</pre><p>${md(s.narration)}</p>
 ${s.look_for?`<div class=look><b>Look for:</b><ul>${s.look_for.map(x=>`<li>${md(x)}</li>`).join('')}</ul></div>`:''}
 ${s.check?`<div class=check><b>Check yourself:</b> ${md(s.check.q)}<br><button id=rv>Reveal answer</button><div class=ans id=ans><b>${md(s.check.a)}</b><br>${md(s.check.explain||'')}</div></div>`:''}
 <div class=bar><button id=pv ${cur===0?'disabled':''}>← Previous</button><span class=hint>${md(s.next_hint||'')}</span><button id=nx>${cur===S.length-1?'Finish ✓':'Next →'}</button></div>`;
 const rv=document.getElementById('rv');if(rv)rv.onclick=()=>document.getElementById('ans').classList.toggle('show');
 document.getElementById('pv').onclick=()=>go(cur-1);document.getElementById('nx').onclick=()=>{done.add(s.id);try{localStorage.setItem(KEY,JSON.stringify([...done]))}catch(e){}go(cur+1)}}
document.onkeydown=e=>{if(e.key==='ArrowRight')go(cur+1);if(e.key==='ArrowLeft')go(cur-1)};nav();render();
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tour')
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    t = json.loads(Path(a.tour).read_text(encoding='utf-8'))
    warn = 0
    for ch in t['chapters']:
        for s in ch['stops']:
            f = Path(a.repo) / s['file']
            if not f.exists():
                print(f"WARN {s['id']}: missing file {s['file']}", file=sys.stderr)
                warn += 1
                continue
            lines = f.read_text(encoding='utf-8', errors='replace').splitlines()
            lo, hi = s['lines']
            s['code'] = [[i, lines[i - 1]] for i in range(lo, min(hi, len(lines)) + 1)]
            if not s['code'] or not any(l.strip() for _, l in s['code']):
                print(f"WARN {s['id']}: empty excerpt {s['file']}:{lo}-{hi}", file=sys.stderr)
                warn += 1
    out = a.out or str(Path(a.tour).with_suffix('.html'))
    Path(out).write_text(HTML.replace('__DATA__', json.dumps(t)).replace('__TITLE__', t['title']),
                         encoding='utf-8')
    n = sum(len(c['stops']) for c in t['chapters'])
    print(f'wrote {out}: {n} stops, {warn} warnings')


if __name__ == '__main__':
    main()
