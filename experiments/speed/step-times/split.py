"""split.py <name…>: where the time of each request goes, from what record.py wrote."""
import json,sys,glob,os,statistics as st
os.chdir(os.path.dirname(os.path.abspath(__file__)))
R=[json.loads(l) for n in sys.argv[1:] for f in glob.glob(f"recorded/{n}/*.jsonl") for l in open(f)]
q=lambda v,p: sorted(v)[int(p*(len(v)-1))] if v else None
print("asked",len(R),{k:sum(r['kind']==k for r in R) for k in('step','read','short')})
S=[r for r in R if r['kind']=='step']
def row(name,V):
    if not V: return
    f=[r['first'] or r['end'] for r in V]; th=[(r['thought_till'] or r['first'] or r['end'])-(r['first'] or r['end']) for r in V]; w=[r['end']-(r['thought_till'] or r['first'] or r['end']) for r in V]; e=[r['end'] for r in V]
    out=[r['usage'].get('completion_tokens',0) for r in V]
    rt=[(r['usage'].get('completion_tokens_details') or {}).get('reasoning_tokens') or 0 for r in V]
    new=[r['usage'].get('prompt_tokens',0)-((r['usage'].get('prompt_tokens_details') or {}).get('cached_tokens') or 0) for r in V]
    print(f"{name:26s} n {len(V):3d} | whole med {st.median(e):.2f} mean {st.mean(e):.2f} p90 {q(e,.9):.2f} | to first word mean {st.mean(f):.2f} | thinking {st.mean(th):.2f} | writing {st.mean(w):.2f} | new tokens med {st.median(new):.0f} | out med {st.median(out):.0f} mean {st.mean(out):.0f} (think med {st.median(rt):.0f})")
row("all steps",S)
row("with a call",[r for r in S if r['message'].get('tool_calls')]); row("only words",[r for r in S if not r['message'].get('tool_calls')])
from collections import Counter
print(Counter(c['function']['name'] for r in S for c in r['message'].get('tool_calls') or []))
row("reads",[r for r in R if r['kind']=='read']); row("short",[r for r in R if r['kind']=='short'])
for lo,hi in((0,300),(300,1500),(1500,3000),(3000,6000),(6000,99999)):
    row(f"new tokens {lo}-{hi}",[r for r in S if lo<=r['usage'].get('prompt_tokens',0)-((r['usage'].get('prompt_tokens_details') or {}).get('cached_tokens') or 0)<hi])
