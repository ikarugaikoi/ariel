"""One-pass decimal estimate. Reads a call's selected digits and 10 relative logits per digit.
No target, image, prompt or training-set material is required here.
"""
import math

def axis(digits):
    # Only keep support inside the precommitted local windows.
    value=int(''.join(str(d) for d,_ in digits))
    lo,hi=max(0,value-20),min(1000,value+20)
    weights={k:0.0 for k in range(lo,hi+1)}
    prob=1.
    for i,(d,logits) in enumerate(digits):
        stride=10**(len(digits)-1-i)
        start=value//stride*stride
        weights_raw=[math.exp(min(0.,x)) for x in logits]
        total=sum(weights_raw)
        for alt,q in enumerate(weights_raw):
            if d==alt:continue
            a=start+(alt-d)*stride
            for n in range(max(a,lo),min(a+stride,hi+1)):
                weights[n]+=prob*q/total/stride
        prob*=weights_raw[d]/total
    weights[value]+=prob
    mean=sum(k*q for k,q in weights.items())/sum(weights.values())
    local=sum(q for k,q in weights.items() if abs(k-value)<=10)
    return mean,local

def refine(point,lines):
    """Return normalized x,y and confidence or None for incompatible traces."""
    if not isinstance(point,str):return None
    point=point.strip()
    if (point[:1],point[-1:]) in [('(',')'),('[',']'),('（','）')]:
        point=point[1:-1]
    parts=[q.strip()for q in point.replace('，',',').split(',')]
    if len(parts)!=2 or any(not s.isascii() or not s.isdigit() or len(s)>4 or int(s)>1000 for s in parts):
        return None
    values=[]
    for line in lines:
        row=line.split()
        if len(row)!=11:return None
        try:
            d,logits=int(row[0]),list(map(float,row[1:]))
        except ValueError:
            return None
        if not 0<=d<10 or logits[d]!=0 or any(math.isnan(t) or t>0 for t in logits):return None
        values.append((d,logits))
    if ''.join(str(z[0]) for z in values)!=''.join(parts):return None
    n=len(parts[0])
    x,cx=axis(values[:n]); y,cy=axis(values[n:])
    return x,y,cx*cy
