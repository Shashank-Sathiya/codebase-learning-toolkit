#!/usr/bin/env python3
"""Build an internal package dependency graph for a repo (Go, Python, JS/TS).

Usage: python dep_graph.py <repo> [--out DIR] [--include-tests] [--depth N]

Writes DIR/deps.json, DIR/deps.html (interactive), DIR/deps.mmd (Mermaid,
collapsed to --depth path segments, default 1).
Stdlib only. Run with `python -I` when pointing at untrusted repos.
"""
import argparse
import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

GO_IMPORT_BLOCK = re.compile(r'^import\s*\((.*?)^\)', re.S | re.M)
GO_IMPORT_LINE = re.compile(r'^import\s+(?:\w+\s+)?"([^"]+)"', re.M)
GO_QUOTED = re.compile(r'"([^"]+)"')
PY_IMPORT = re.compile(r'^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))', re.M)
JS_IMPORT = re.compile(r'''(?:import[^'"]*from\s*|require\(\s*|import\(\s*)['"]([^'"]+)['"]''')

SKIP_DIRS = {'.git', 'node_modules', 'vendor', 'dist', 'build', '__pycache__', '.venv', 'venv'}


def tracked_files(repo: Path):
    try:
        out = subprocess.run(['git', '-C', str(repo), 'ls-files'], capture_output=True,
                             text=True, check=True).stdout
        return [repo / p for p in out.splitlines()]
    except Exception:
        return [p for p in repo.rglob('*') if p.is_file() and not (set(p.parts) & SKIP_DIRS)]


def go_module(repo: Path):
    gm = repo / 'go.mod'
    if gm.exists():
        m = re.search(r'^module\s+(\S+)', gm.read_text(encoding='utf-8', errors='replace'), re.M)
        if m:
            return m.group(1)
    return None


def build(repo: Path, include_tests: bool):
    mod = go_module(repo)
    nodes = defaultdict(lambda: {'files': [], 'lang': None})
    edges = defaultdict(int)
    for f in tracked_files(repo):
        rel = f.relative_to(repo).as_posix()
        if set(Path(rel).parts) & SKIP_DIRS:
            continue
        ext = f.suffix
        if ext not in ('.go', '.py', '.js', '.ts', '.tsx', '.jsx', '.mjs'):
            continue
        is_test = (rel.endswith('_test.go') or '/test' in rel or rel.startswith('test')
                   or re.search(r'\.(test|spec)\.[jt]sx?$', rel) or Path(rel).name.startswith('test_'))
        if is_test and not include_tests:
            continue
        pkg = Path(rel).parent.as_posix() or '.'
        try:
            src = f.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        nodes[pkg]['files'].append(rel)
        targets = set()
        if ext == '.go':
            nodes[pkg]['lang'] = 'go'
            imps = []
            for blk in GO_IMPORT_BLOCK.findall(src):
                imps += GO_QUOTED.findall(blk)
            imps += GO_IMPORT_LINE.findall(src)
            for imp in imps:
                if mod and (imp == mod or imp.startswith(mod + '/')):
                    targets.add(imp[len(mod) + 1:] or '.')
        elif ext == '.py':
            nodes[pkg]['lang'] = 'python'
            for a, b in PY_IMPORT.findall(src):
                name = (a or b).replace('.', '/')
                for cand in (name, str(Path(name).parent)):
                    if (repo / cand).is_dir() or (repo / (cand + '.py')).exists():
                        targets.add(cand if (repo / cand).is_dir() else str(Path(cand).parent.as_posix()) or '.')
                        break
        else:
            nodes[pkg]['lang'] = 'js'
            for imp in JS_IMPORT.findall(src):
                if imp.startswith('.'):
                    t = os.path.normpath(os.path.join(pkg, imp)).replace('\\', '/')
                    targets.add(t if (repo / t).is_dir() else str(Path(t).parent.as_posix()))
        for t in targets:
            if t != pkg:
                edges[(pkg, t)] += 1
    for (_, t) in list(edges):
        nodes.setdefault(t, {'files': [], 'lang': None})
    fan_in = defaultdict(int)
    fan_out = defaultdict(int)
    for (s, t) in edges:
        fan_out[s] += 1
        fan_in[t] += 1
    return {
        'repo': repo.name,
        'module': mod,
        'nodes': [{'id': k, 'files': sorted(v['files']), 'lang': v['lang'],
                   'fan_in': fan_in[k], 'fan_out': fan_out[k]} for k, v in sorted(nodes.items())],
        'edges': [{'source': s, 'target': t, 'weight': w} for (s, t), w in sorted(edges.items())],
    }


def mermaid(graph, depth):
    def collapse(p):
        return '/'.join(p.split('/')[:depth])
    agg = defaultdict(int)
    for e in graph['edges']:
        s, t = collapse(e['source']), collapse(e['target'])
        if s != t:
            agg[(s, t)] += 1
    ids = {}
    def nid(p):
        return ids.setdefault(p, 'n%d' % len(ids))
    lines = ['flowchart LR']
    for (s, t), w in sorted(agg.items()):
        lines.append(f'  {nid(s)}["{s}"] -->|{w}| {nid(t)}["{t}"]')
    return '\n'.join(lines) + '\n'


HTML = r'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dependency Graph</title>
<style>
:root{--bg:#fbfbfa;--fg:#1d1d1b;--mut:#6b6b66;--line:#d9d8d3;--acc:#2f6fdf;--hot:#d0542c;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe7;--mut:#9a9993;--line:#34332f;--acc:#7aa7ff;--hot:#ff8a5c;--card:#1f1f1d}}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif;display:grid;grid-template-columns:1fr 340px;height:100vh}
#c{width:100%;height:100%;display:block;cursor:grab}
aside{border-left:1px solid var(--line);padding:16px;overflow:auto;background:var(--card)}
input{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
h2{font-size:15px;margin:14px 0 6px} ul{padding-left:18px;margin:4px 0} li{margin:2px 0} .m{color:var(--mut)}
a{color:var(--acc);cursor:pointer;text-decoration:none}
@media (max-width:760px){body{grid-template-columns:1fr;grid-template-rows:60vh auto;height:auto}aside{border-left:0;border-top:1px solid var(--line)}}
</style></head><body><canvas id="c"></canvas><aside>
<input id="q" placeholder="Filter packages (e.g. server)"><p class="m" id="stats"></p><div id="info"><p class="m">Click a package. Node size = fan-in (how many packages import it). Drag to pan, wheel to zoom.</p></div></aside>
<script>
const G0=__DATA__;const cv=document.getElementById('c'),cx=cv.getContext('2d');
const ISO=G0.nodes.filter(n=>n.fan_in+n.fan_out===0).map(n=>n.id);const G={...G0,nodes:G0.nodes.filter(n=>n.fan_in+n.fan_out>0)};
const N=G.nodes.map((n,i)=>({...n,x:Math.cos(i)*300+Math.random()*50,y:Math.sin(i)*300+Math.random()*50,vx:0,vy:0}));
const idx=Object.fromEntries(N.map((n,i)=>[n.id,i]));const E=G.edges.map(e=>({s:idx[e.source],t:idx[e.target],w:e.weight}));
document.getElementById('stats').textContent=`${N.length} connected packages · ${E.length} import edges`+(G.module?` · module ${G.module}`:'')+(ISO.length?` · ${ISO.length} packages with no internal imports (not drawn): ${ISO.join(', ')}`:'');
let sel=null,filt='',view={x:0,y:0,k:1};
function col(n){const s=getComputedStyle(document.documentElement);return s.getPropertyValue(n)}
function step(alpha){
 for(let i=0;i<N.length;i++)for(let j=i+1;j<N.length;j++){const a=N[i],b=N[j];let dx=a.x-b.x,dy=a.y-b.y,d2=Math.max(dx*dx+dy*dy,25);if(d2>160000)continue;const f=900*alpha/d2;a.vx+=dx*f;a.vy+=dy*f;b.vx-=dx*f;b.vy-=dy*f}
 for(const e of E){const a=N[e.s],b=N[e.t];const dx=b.x-a.x,dy=b.y-a.y,d=Math.sqrt(dx*dx+dy*dy)+.01,f=(d-70)/d*.05*alpha;a.vx+=dx*f;a.vy+=dy*f;b.vx-=dx*f;b.vy-=dy*f}
 for(const a of N){a.vx-=a.x*.03*alpha;a.vy-=a.y*.03*alpha;const v=Math.hypot(a.vx,a.vy);if(v>20){a.vx*=20/v;a.vy*=20/v}a.x+=a.vx;a.y+=a.vy;a.vx*=.5;a.vy*=.5}}
function fit(){const xs=N.map(n=>n.x).sort((a,b)=>a-b),ys=N.map(n=>n.y).sort((a,b)=>a-b),q=p=>Math.floor((N.length-1)*p);
 const x0=xs[q(.03)],x1=xs[q(.97)],y0=ys[q(.03)],y1=ys[q(.97)];
 const w=cv.clientWidth,h=cv.clientHeight;view.k=Math.min(w/(x1-x0+120),h/(y1-y0+120));view.x=-(x0+x1)/2*view.k;view.y=-(y0+y1)/2*view.k}
function r(n){return 4+Math.sqrt(n.fan_in)*3}
function draw(){const w=cv.width=cv.clientWidth*devicePixelRatio,h=cv.height=cv.clientHeight*devicePixelRatio;cx.setTransform(devicePixelRatio*view.k,0,0,devicePixelRatio*view.k,w/2+view.x*devicePixelRatio,h/2+view.y*devicePixelRatio);
 const line=col('--line'),acc=col('--acc'),hot=col('--hot'),fg=col('--fg'),mut=col('--mut');
 const vis=n=>!filt||n.id.includes(filt);
 for(const e of E){const a=N[e.s],b=N[e.t];if(!vis(a)&&!vis(b))continue;const on=sel!=null&&(e.s===sel||e.t===sel);cx.strokeStyle=on?(e.s===sel?acc:hot):line;cx.globalAlpha=sel!=null&&!on?.25:1;cx.lineWidth=on?1.6:.7;cx.beginPath();cx.moveTo(a.x,a.y);cx.lineTo(b.x,b.y);cx.stroke()}
 cx.globalAlpha=1;N.forEach((n,i)=>{if(!vis(n))return;cx.fillStyle=i===sel?acc:(n.fan_out===0?hot:fg);cx.globalAlpha=sel!=null&&i!==sel&&!E.some(e=>(e.s===sel&&e.t===i)||(e.t===sel&&e.s===i))?.3:1;cx.beginPath();cx.arc(n.x,n.y,r(n),0,7);cx.fill();
  if(n.fan_in>3||i===sel||filt){cx.fillStyle=mut;cx.font='11px system-ui';cx.fillText(n.id,n.x+r(n)+2,n.y+3)}});cx.globalAlpha=1}
for(let t=0;t<300;t++)step(1-t/300*.9);fit();(function loop(){draw();requestAnimationFrame(loop)})();
function info(i){sel=i;const n=N[i];const out=E.filter(e=>e.s===i).map(e=>N[e.t].id),inn=E.filter(e=>e.t===i).map(e=>N[e.s].id);
 const li=a=>a.sort().map(x=>`<li><a data-id="${x}">${x}</a></li>`).join('')||'<li class=m>none</li>';
 document.getElementById('info').innerHTML=`<h2>${n.id}</h2><p class=m>${n.lang||''} · ${n.files.length} files · imported by ${n.fan_in} · imports ${n.fan_out}</p><h2>Imports (blue)</h2><ul>${li(out)}</ul><h2>Imported by (orange)</h2><ul>${li(inn)}</ul><h2>Files</h2><ul>${n.files.map(f=>`<li>${f}</li>`).join('')}</ul>`;
 document.querySelectorAll('#info a').forEach(a=>a.onclick=()=>info(idx[a.dataset.id]))}
function pick(ev){const b=cv.getBoundingClientRect();const x=(ev.clientX-b.left-b.width/2-view.x)/view.k,y=(ev.clientY-b.top-b.height/2-view.y)/view.k;let best=-1,bd=1e9;N.forEach((n,i)=>{const d=(n.x-x)**2+(n.y-y)**2;if(d<bd&&d<(r(n)+6)**2){bd=d;best=i}});return best}
let drag=null;cv.onmousedown=e=>{drag={x:e.clientX,y:e.clientY,vx:view.x,vy:view.y,moved:false}};
window.onmousemove=e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;view.x=drag.vx+dx;view.y=drag.vy+dy};
window.onmouseup=e=>{if(drag&&!drag.moved){const i=pick(e);if(i>=0)info(i)}drag=null};
cv.onwheel=e=>{e.preventDefault();view.k*=e.deltaY<0?1.1:.9};
document.getElementById('q').oninput=e=>{filt=e.target.value.trim()};
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('repo')
    ap.add_argument('--out', default='viz')
    ap.add_argument('--include-tests', action='store_true')
    ap.add_argument('--depth', type=int, default=1, help='path segments kept in deps.mmd')
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    g = build(repo, a.include_tests)
    (out / 'deps.json').write_text(json.dumps(g, indent=1), encoding='utf-8')
    (out / 'deps.mmd').write_text(mermaid(g, a.depth), encoding='utf-8')
    (out / 'deps.html').write_text(HTML.replace('__DATA__', json.dumps(g)), encoding='utf-8')
    top = sorted(g['nodes'], key=lambda n: -n['fan_in'])[:10]
    print(f"{len(g['nodes'])} packages, {len(g['edges'])} edges -> {out}/deps.{{json,html,mmd}}")
    print('Most imported:', ', '.join(f"{n['id']}({n['fan_in']})" for n in top))


if __name__ == '__main__':
    main()
