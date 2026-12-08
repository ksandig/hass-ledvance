"""007e: separate RGB and linear CCT output; no device access."""
from dataclasses import dataclass
import math
from .music_rgb import Settings as RGBSettings, Engine as RGBEngine, HueFilter as RGBHueFilter, OutputPolicy as RGBOutputPolicy, smooth, clamp, BANDS, EFFECTS, PROFILES, OnsetDetector
from .music_codec import MusicFrame

@dataclass(frozen=True)
class Settings(RGBSettings):
    output: str = 'rgb'
    cct_mode: str = 'adaptive'
    cct_min: int = 0
    cct_max: int = 1000
    cct_fixed: int = 500
    cct_palette: tuple = (0, 200, 400, 600, 800, 1000)
    cct_tau: float = 2.0
    cct_speed: float = 100.0
    cct_deadband: int = 10
    def __post_init__(self):
        super().__post_init__()
        if self.output not in ('rgb','white') or self.cct_mode not in ('fixed','adaptive') or not 0<=self.cct_min<=self.cct_max<=1000 or not self.cct_min<=self.cct_fixed<=self.cct_max or not self.cct_palette or any(type(v)!=int or not self.cct_min<=v<=self.cct_max for v in self.cct_palette) or not math.isfinite(self.cct_tau) or not 0<=self.cct_tau<=10 or not math.isfinite(self.cct_speed) or not 0<=self.cct_speed<=1000 or not 0<=self.cct_deadband<=1000:
            raise ValueError('invalid CCT settings')

class WhiteEngine:
    """006 algorithm, with explicit controls for both hue filters and ambient level."""
    def __init__(self,c):
        self.c=c; self.refs={}; self.level_ref=-20.; self.hue=float(c.cct_fixed if c.cct_mode=="fixed" else c.cct_palette[0]); self.value=float(c.minimum); self.index=0; self.last_beat=-1e9; self.last=None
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
        if c.effect=='bass_pulse': target_h=c.cct_palette[0]; level=clamp(max(scores[:2]))*level
        elif c.effect=='beat_change':
            if not silent and f.get('onset') is True and t-self.last_beat>=c.beat_gap: self.index=(self.index+1)%len(c.cct_palette); self.last_beat=t
            target_h=c.cct_palette[self.index]
        elif not silent and sum(scores)>0:
            pos=sum(i*s for i,s in enumerate(scores))/sum(scores)/5*(len(c.cct_palette)-1); i=int(pos); j=min(i+1,len(c.cct_palette)-1); a=c.cct_palette[i]; b=c.cct_palette[j]; target_h=a+(b-a)*(pos-i)
        if c.effect=='ambient_flow': level=smooth((self.value-c.minimum)/max(1,c.maximum-c.minimum),level,dt,c.ambient_level_tau)
        target=c.minimum+(c.maximum-c.minimum)*level
        self.value=smooth(self.value,target,dt,c.attack if target>self.value else c.release)
        target_h=c.cct_fixed if c.cct_mode=="fixed" else target_h
        self.hue=smooth(self.hue,target_h,dt,c.cct_tau)
        return MusicFrame(c.mode,0,0,0,round(clamp(self.value,c.minimum,c.maximum)),round(self.hue))


def Engine(c):
    return RGBEngine(c) if c.output=='rgb' else WhiteEngine(c)

class WhiteFilter:
    def __init__(self,c): self.c=c
    def update(self,frame,t):
        return frame

def HueFilter(c):
    return RGBHueFilter(c) if c.output=='rgb' else WhiteFilter(c)

class WhitePolicy:
    def __init__(self,c): self.c=c; self.last=None; self.t=None; self.credit=0.
    def choose(self,frame,t):
        c=self.c; dt=0 if self.t is None else max(0,t-self.t); self.t=t
        target=frame.temperature
        if self.last is None: return MusicFrame(c.mode,0,0,0,frame.brightness,target)
        old=self.last.temperature; v=self.last.brightness; change=target-old
        if c.cct_speed:
            cap=max(1,math.floor(c.cct_speed*c.interval_ms/1000+1e-9))
            self.credit=min(cap,self.credit+c.cct_speed*dt); limit=math.floor(self.credit+1e-7)
        else: limit=1000
        if abs(change)>=c.cct_deadband and change:
            step=max(-limit,min(limit,change)); old+=step
            if c.cct_speed: self.credit=max(0,self.credit-abs(step))
        if abs(frame.brightness-v)>=c.value_deadband: v=frame.brightness
        return MusicFrame(c.mode,0,0,0,v,old)
    def commit(self,frame): self.last=frame

def OutputPolicy(c):
    return RGBOutputPolicy(c) if c.output=='rgb' else WhitePolicy(c)
