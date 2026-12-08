"""007c configurable smoothing and output policy, no device access."""
import math
from dataclasses import dataclass
from .music_codec import MusicFrame

BANDS=('subbass','bass','low_mid','mid','high_mid','treble')
EFFECTS=('bass_pulse','spectrum_color','beat_change','ambient_flow')
def clamp(x,a=0.,b=1.): return min(b,max(a,x))


def delta(a,b): return (b-a+180)%360-180

def smooth(old,new,dt,tau): return new if tau==0 else new+(old-new)*math.exp(-dt/tau)

@dataclass(frozen=True)
class Settings:
    effect: str='ambient_flow'
    minimum: int=200
    maximum: int=300
    sensitivity: float=.65
    attack: float=1.5
    release: float=3.
    palette: tuple=(0,35,120,190,240,290)
    saturation: int=1000
    interval_ms: int=300
    hue_tau: float=2.
    hue_speed: float=15.  # 0 = unlimited
    hue_deadband: int=2
    value_deadband: int=5
    suppress: bool=True
    mode: int=1
    base_hue_tau: float=.8
    ambient_level_tau: float=3.
    beat_gap: float=.2
    onset_sensitivity: float=.5
    onset_gap: float=.2
    weights: tuple=(1.,)*6
    def __post_init__(self):
        def bounded(x,lo,hi): return math.isfinite(x) and lo<=x<=hi
        if self.effect not in EFFECTS or not 0<=self.minimum<=self.maximum<=1000 or not bounded(self.sensitivity,0,1) or not all(bounded(x,0,10) for x in (self.attack,self.release,self.hue_tau,self.base_hue_tau,self.ambient_level_tau)) or not self.palette or any(type(h)!=int or not 0<=h<360 for h in self.palette) or not 0<=self.saturation<=1000 or self.interval_ms not in range(50,1001,50) or not bounded(self.hue_speed,0,360) or not 0<=self.hue_deadband<=30 or not 0<=self.value_deadband<=100 or self.mode not in (0,1) or not bounded(self.beat_gap,.05,5) or not bounded(self.onset_sensitivity,0,1) or not bounded(self.onset_gap,.05,5) or len(self.weights)!=6 or not any(self.weights) or not all(bounded(w,0,5) for w in self.weights): raise ValueError('invalid effect/output configuration')

PROFILES={
 'ambient_flow':{},
 'bass_pulse':dict(minimum=100,maximum=600,sensitivity=.75,attack=.05,release=.3,interval_ms=100,hue_tau=0,hue_speed=0,hue_deadband=0,value_deadband=10,base_hue_tau=.18,ambient_level_tau=0),
 'spectrum_color':dict(minimum=100,maximum=400,attack=.1,release=.45,interval_ms=300,hue_tau=.5,hue_speed=90,base_hue_tau=.18,ambient_level_tau=0),
 'beat_change':dict(minimum=100,maximum=500,attack=.05,release=.3,interval_ms=100,hue_tau=0,hue_speed=0,hue_deadband=0,mode=0,base_hue_tau=0,ambient_level_tau=0),
}

class Engine:
    """006 algorithm, with explicit controls for both hue filters and ambient level."""
    def __init__(self,c):
        self.c=c; self.refs={}; self.level_ref=-20.; self.hue=float(c.palette[0]); self.value=float(c.minimum); self.index=0; self.last_beat=-1e9; self.last=None
    def step(self,f,t):
        c=self.c; dt=.05 if self.last is None else t-self.last
        if not math.isfinite(dt) or dt<=0: raise ValueError('non-increasing time')
        self.last=t; db=float(f['rms_dbfs']); p=[float(f['band_power'][k]) for k in BANDS]
        if not math.isfinite(db) or any(not math.isfinite(v) or v<0 for v in p): raise ValueError('invalid audio features')
        silent=db<-65; scores=[]
        if not silent:
            self.level_ref=max(-48.,db,self.level_ref-dt*1.5)
            for k,v,w in zip(BANDS,p,c.weights):
                bdb=10*math.log10(max(v,1e-12)); ref=max(-65.,bdb,self.refs.get(k,-45.)-dt*2); self.refs[k]=ref
                scores.append(clamp(1+(bdb-ref)/(12+18*(1-c.sensitivity)))*w)
        else: scores=[0.]*6
        level=0. if silent else clamp(1+(db-self.level_ref)/(10+20*(1-c.sensitivity)))
        target_h=self.hue
        if c.effect=='bass_pulse': target_h=c.palette[0]; level=clamp(max(scores[:2]))*level
        elif c.effect=='beat_change':
            if not silent and f.get('onset') is True and t-self.last_beat>=c.beat_gap: self.index=(self.index+1)%len(c.palette); self.last_beat=t
            target_h=c.palette[self.index]
        elif not silent and sum(scores)>0:
            pos=sum(i*s for i,s in enumerate(scores))/sum(scores)/5*(len(c.palette)-1); i=int(pos); j=min(i+1,len(c.palette)-1); a=c.palette[i]; b=c.palette[j]; target_h=(a+delta(a,b)*(pos-i))%360
        if c.effect=='ambient_flow': level=smooth((self.value-c.minimum)/max(1,c.maximum-c.minimum),level,dt,c.ambient_level_tau)
        target=c.minimum+(c.maximum-c.minimum)*level
        self.value=smooth(self.value,target,dt,c.attack if target>self.value else c.release)
        self.hue=(self.hue+delta(self.hue,target_h)*(1 if c.base_hue_tau==0 else -math.expm1(-dt/c.base_hue_tau)))%360
        return MusicFrame(c.mode,round(self.hue)%360,c.saturation,round(clamp(self.value,c.minimum,c.maximum)))

class HueFilter:
    def __init__(self,c): self.c=c; self.h=None; self.last=None
    def update(self,frame,t):
        dt=.05 if self.last is None else t-self.last
        if not math.isfinite(dt) or dt<=0: raise ValueError('non-increasing hue time')
        self.last=t
        self.h=frame.hue if self.h is None else (self.h+delta(self.h,frame.hue)*(1 if self.c.hue_tau==0 else -math.expm1(-dt/self.c.hue_tau)))%360
        return MusicFrame(self.c.mode,round(self.h)%360,self.c.saturation,frame.value)

class OutputPolicy:
    def __init__(self,c): self.c=c; self.last=None; self.credit=0.; self.t=None
    def choose(self,frame,t):
        c=self.c; dt=0 if self.t is None else max(0,t-self.t); self.t=t
        if self.last is None: return MusicFrame(c.mode,frame.hue%360,c.saturation,frame.value)
        h=self.last.hue; v=self.last.value; change=delta(h,frame.hue)
        if c.hue_speed:
            # Bound bursts; accumulate fractional degrees for slow speeds.
            cap=max(1,math.floor(c.hue_speed*c.interval_ms/1000+1e-9))
            self.credit=min(cap,self.credit+c.hue_speed*dt)
            limit=math.floor(self.credit+1e-7)
        else: limit=180
        if abs(change)>=c.hue_deadband and change:
            step=max(-limit,min(limit,change)); h=(h+step)%360
            if c.hue_speed: self.credit=max(0,self.credit-abs(step))
        if abs(frame.value-v)>=c.value_deadband: v=frame.value
        return MusicFrame(c.mode,int(h),c.saturation,v)
    def commit(self,frame): self.last=frame

class OnsetDetector:
    """Configurable 005-style spectral-flux detector; not a BPM estimator."""
    def __init__(self,c): self.c=c; self.ref=.05; self.last=-1e9
    def update(self,f,t):
        flux=float(f['flux']); db=float(f['rms_dbfs'])
        if not math.isfinite(flux) or flux<0 or not math.isfinite(db): raise ValueError('invalid audio features')
        factor=2**(2*(.5-self.c.onset_sensitivity))
        onset=bool(db>=-65 and flux>max(.035,2.5*self.ref)*factor and t-self.last>=self.c.onset_gap)
        if onset: self.last=t
        self.ref=.95*self.ref+.05*flux
        return onset
