"""Causal 20 ms voice gate. Times are sample positions at 16 kHz."""
from dataclasses import dataclass
from collections import deque
import numpy as np
SR=16000
STEP=SR//50
@dataclass
class Segment:
 start:int
 end:int
 heard:int
 voices:int
 confirmed:int

def segments(x, gap=.36, pitch=.52, quantile=.1):
    floor=deque(maxlen=80)
    active=False; nvoiced=0; begin=last=0
    frame=np.zeros(2*STEP,'f')
    win=np.hanning(2*STEP)
    for i in range(STEP,len(x)+1,STEP):
        chunk=x[i-STEP:i]
        frame[:STEP]=frame[STEP:]
        frame[STEP:]=chunk
        energy=float(np.mean(chunk**2))
        floor.append(energy)
        bg=sorted(floor)[int(len(floor)*quantile)] if len(floor)>10 else 0
        loud=energy>max(3.125e-7,(2.2 if bg>1e-4 else 1.8)*bg)
        if loud:
            if not active:
                begin=max(0,i-STEP*8)
                active=True; nvoiced=0; confirmed=None
            last=i
            # Reject isolated clicks and flat noise bursts. Check that several
            # 40 ms frames have both voicing and multiple frequency components.
            freq=np.abs(np.fft.rfft(frame*win))**2
            freq[:4]=0
            total=freq.sum()
            top=freq.argmax()
            corr=np.fft.irfft(freq)
            pitched=np.max(corr[36:201])>pitch*corr[0]
            # A nearly pure tone + frequency sweep does not count as speech.
            around=freq[top-2:top+3].sum()
            # The FFT has 25 Hz bins. A steady hum may have a strong
            # fundamental and harmonics but little energy above 300 Hz.
            if pitched and around<.945*total and freq[12:120].sum()>.05*total:
                nvoiced+=1
                if nvoiced==4: confirmed=i
        # At a high noise floor weak syllables can fall below the gate.
        wait=max(gap,.50) if bg>1e-4 else gap
        if active and i-last>=round(wait*SR):
            if nvoiced>=4: yield Segment(begin,last,i,nvoiced,confirmed)
            active=False



def truncated(audio, segment):
    """On very clean audio flag a hard discontinuity from speech to silence."""
    x = audio[segment.start:segment.heard].reshape(-1, 16)
    power = np.sqrt(np.mean(x*x, axis=1))
    floor = max(np.median(power[-150:]), 1e-5)
    speech = np.percentile(power, 90)
    if speech <= 100*floor:
        return False
    active = np.flatnonzero(power > max(5*floor, .035*speech))
    if not len(active) or active[-1] < 60:
        return False
    p = active[-1]+1
    return bool(power[p-1] > .2*speech or np.sqrt(np.mean(power[p-4:p]**2)) > .35*speech)
