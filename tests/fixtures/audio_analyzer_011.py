"""Deterministic overlapping FFT analysis; no device dependencies."""
import numpy as np

RATE=22050
NFFT=2048
HOP_MS=50
BANDS=(('subbass',20,60),('bass',60,250),('low_mid',250,500),('mid',500,2000),('high_mid',2000,6000),('treble',6000,11025.0001))

class Analyzer:
    def __init__(self, rate=RATE, nfft=NFFT):
        self.rate=rate
        self.nfft=nfft
        self.window=np.hanning(nfft)
        self.freq=np.fft.rfftfreq(nfft,1/rate)
        self.masks=[(self.freq>=lo)&(self.freq<hi) for _,lo,hi in BANDS]
        self.previous=None
    def analyze(self, samples):
        x=np.asarray(samples,dtype=np.float64)
        if x.shape != (self.nfft,) or not np.isfinite(x).all():
            raise ValueError('Expected finite mono FFT window')
        rms=float(np.sqrt(np.mean(x*x)))
        peak=float(np.max(np.abs(x)))
        mag=np.abs(np.fft.rfft((x-np.mean(x))*self.window))
        power=mag**2
        power[1:-1]*=2
        power/=self.nfft*np.sum(self.window**2)
        band={name:float(power[mask].sum()) for (name,_,_),mask in zip(BANDS,self.masks)}
        idx=int(np.argmax(mag[1:])+1)
        freq=float(self.freq[idx]) if rms>1e-8 and mag[idx]>1e-10 else None
        flux=0.0 if self.previous is None else float(np.maximum(mag-self.previous,0).sum()/self.window.sum())
        self.previous=mag
        return dict(rms=rms,peak=peak,rms_dbfs=20*np.log10(max(rms,1e-12)),peak_hz=freq,band_power=band,dominant_band=max(band,key=band.get) if max(band.values())>1e-16 else None,flux=flux)

def windows(samples, rate=RATE, nfft=NFFT, hop_ms=HOP_MS):
    """Window timestamps are END times, not start times. No zero padding."""
    k=0
    while True:
        start=round(k*rate*hop_ms/1000)
        end=start+nfft
        if end>len(samples): break
        yield end/rate, samples[start:end]
        k+=1

def pulse_onsets(frames, threshold=0.035, refractory_s=0.20):
    """Fixed-threshold onset detector for synthetic reference pulses only."""
    hits=[]
    for t, f in frames:
        if f['flux']>=threshold and (not hits or t-hits[-1]>=refractory_s):
            hits.append(t)
    return hits
