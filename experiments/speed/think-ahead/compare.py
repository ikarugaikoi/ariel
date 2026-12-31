"""compare.py [run]: right or wrong, and how long after the last word. run = "four at once" (default) or "alone"."""
import json,sys,statistics as st
from pathlib import Path
run=(sys.argv[1:] or ['four at once'])[0]
O,N=({(r['set'],r['id']):r for r in map(json.loads,open(Path(__file__).parent/f)) if r['run']==run} for f in ('now.jsonl','ahead.jsonl'))
K=[k for k in O if k in N]; print('tasks in both',len(K),'| right: now',sum(O[k]['ok'] for k in K),'think ahead',sum(N[k]['ok'] for k in K))
print('only now:',[k[1] for k in K if O[k]['ok'] and not N[k]['ok']]); print('only ahead:',[k[1] for k in K if N[k]['ok'] and not O[k]['ok']])
P=[(a,b) for k in K for a,b in zip(O[k]['R'],N[k]['R']) if a['sentence']==b['sentence']]
def line(name,get,keep=lambda a,b:True):
    X=[(get(a),get(b)) for a,b in P if keep(a,b) and get(a) is not None and get(b) is not None]
    if X: print(f"{name:34} n={len(X):3}  now {st.median(x for x,_ in X):.2f}  ahead {st.median(y for _,y in X):.2f}  | saved, middle {st.median(x-y for x,y in X):.2f} s, a quarter saves less than {sorted(x-y for x,y in X)[len(X)//4]:.2f}, slower by >0.3 s: {sum(y-x>.3 for x,y in X)}")
line('first action after the last word',lambda r:r['act']); line('  the draft was right',lambda r:r['act'],lambda a,b:a['draft_right']); line('  the draft was wrong',lambda r:r['act'],lambda a,b:not a['draft_right'])
line('all done, sentences',lambda r:r['s']); line('  only an answer',lambda r:r['s'],lambda a,b:a['act'] is None and b['act'] is None)
