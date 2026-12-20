import math
import queue
import threading
import time

import numpy as np
from scipy.signal import butter,sosfilt
from app_audio import packets,spotify_pid
from pad import Pad

PRESETS={'Balanced':(.86,.76,.53,.49,.55),'Deep bass':(1,.93,.26,.11,.74),'Silk':(.44,.41,.73,.98,.36)}
MINT=(102,246,192)

class Translator:
    def __init__(self,rate):
        self.filters=[butter(2,band,fs=rate,btype='bandpass',output='sos')
                      for band in ((34,115),(120,390),(700,3200),(4500,11500))]
        self.states=[np.zeros((len(f),2,2)) for f in self.filters]
        self.rate=rate
        self.avg=np.zeros((4,2))
        self.peak=.035
        self.env=np.zeros((5,2))
        self.tick=0
        self.accents=np.zeros((3,2))
        self.slow=0.
        self.fast=0.
        self.build=0.
        self.drop=0.
        self.phase=np.zeros(2)
        self.spectrum=np.zeros(42)
        self.light = (0., 0., 0.)
        self.edges=np.unique(np.geomspace(1,239,43).astype(int))
        self.frames=0

    def translate(self,pcm,levels):
        # Track the low waveform directly. Map mid/high spectral flux to tactile attacks.
        bass_gain,kick_gain,snare_gain,hat_gain,dynamics=levels
        n=len(pcm)
        bands=[]
        for i,f in enumerate(self.filters):
            y,self.states[i]=sosfilt(f,pcm,axis=0,zi=self.states[i])
            bands.append(y)
        rms=np.sqrt(np.mean(np.square(bands),axis=1))
        power=np.sqrt(np.mean(pcm**2))
        self.peak=max(.009,power,self.peak*.994)
        gate=min(1,power/.001)
        energy=rms/self.peak*gate
        flux=np.maximum(energy-self.avg*1.13,0)
        self.avg+=.106*(energy-self.avg)
        seconds=n/self.rate
        # Track contrast over a phrase, then accent a low-end return after a build.
        self.fast+=(power-self.fast)*(1-math.exp(-seconds/.11))
        self.slow+=(power-self.slow)*(1-math.exp(-seconds/2.2))
        rise=np.clip((self.fast-self.slow)/max(.015,self.slow),0,1)
        if self.frames*seconds>1 and self.slow>.008:
            self.build=max(self.build*math.exp(-seconds/.9),float(rise))
        kick=np.minimum(1,flux[0]*1.65+.28*flux[1])
        snare=np.minimum(1,flux[2]*2.6+np.minimum(flux[1],flux[2])*2)
        hats=np.minimum(1,flux[3]*4.5)
        if self.build>.32 and kick.max()>.56 and self.fast<self.slow*.92:
            self.drop=self.build
            self.build=0.
        self.drop*=math.exp(-seconds/.16)
        decay=np.exp(-seconds/np.array([.040,.024,.013]))[:,None]
        self.accents=np.maximum(self.accents*decay,[kick,snare,hats])
        hit,snap,tick=self.accents
        self.light = (
            min(1., float(energy[0].mean() * .60 + hit.max() * .72)),
            min(1., float(energy[2].mean() + snap.max() * .58)),
            min(1., float(energy[3].mean() + tick.max() * .63)),
        )
        swell=1+dynamics*(.27*self.build+.7*self.drop)
        amp=np.array([np.full(2,.53*gate/self.peak)*bass_gain*(1-.53*hit*kick_gain),
                      hit*.61*kick_gain,snap*.49*snare_gain,
                      (tick*.62+.12*energy[3])*hat_gain,
                      np.full(2,self.drop*.36*dynamics)])*swell
        if power<1e-6: amp.fill(0)
        m=round(n*48000/self.rate)
        x=np.arange(1,m+1)[:,None]
        bass=bands[0]
        if m!=n:
            bass=np.column_stack([np.interp(x[:,0]*n/m,np.arange(1,n+1),ch) for ch in bass.T])
        gains=self.env[:,None,:]+(amp-self.env)[:,None,:]*(x/m)
        self.env=amp
        t=(x+self.tick)*(math.tau/48000)
        self.tick=(self.tick+m)%48000
        # Let each kick fall in pitch while the underlying bass keeps its own pitch.
        cycles=self.phase+(x/48000)*(55+38*hit)
        self.phase=cycles[-1]%1
        y=bass*gains[0]+gains[1]*np.sin(math.tau*cycles)
        y+=gains[2]*(np.sin(109*t)+.46*np.sin(139*t))
        y+=gains[3]*(np.sin(171*t)+.35*np.sin(197*t))
        y+=gains[4]*np.sin(58*t)
        # Accent the louder side of panned sounds without leaking into a silent channel.
        stereo=rms.sum(axis=0)
        y*=1+.27*(stereo-stereo[::-1])/(stereo.sum()+1e-6)
        output=.93*np.tanh(y*1.46)
        self.frames+=1
        if self.frames%3==0 and n>=480:
            mag=np.abs(np.fft.rfft(pcm[-480:]*np.hanning(480)[:,None],axis=0)).mean(axis=1)
            self.spectrum=np.clip(np.log1p(np.maximum.reduceat(mag,self.edges)*1.8)/4,0,1)
        return output.astype('f'),power

class MusicPad(Pad):
    def __init__(self):
        super().__init__()
        self.audio=queue.Queue(6)
        self.rest=np.empty((0,2),'f')
        self.level=1.
        self.paused=False
        self.rms=(0.,0.)
        self.next_light = 0.
        self.rgb = np.zeros(3)

    def push(self,y):
        if self.stream and not self.paused:
            if self.audio.full():
                try: self.audio.get_nowait()
                except queue.Empty: pass
            try: self.audio.put_nowait(y)
            except queue.Full: pass

    def render(self,out,n,t,status):
        out.fill(0)
        start=0
        while start<n:
            if not len(self.rest):
                try: self.rest=self.audio.get_nowait()
                except queue.Empty: break
            span=min(len(self.rest),n-start)
            out[start:start+span,2:]=self.rest[:span]*self.level
            self.rest=self.rest[span:]
            start+=span
        if self.paused: out.fill(0)
        self.rms=np.sqrt(np.mean(out[:,2:]**2,axis=0))

    def poll(self, light=None):
        self.read()
        now = time.monotonic()
        if not self.dev or now < self.next_light:
            return
        self.next_light = now + 1 / 30
        if light is None:
            self.rgb.fill(0)
            self.set_light((0, 0, 0))
            return
        bass, mids, highs = light
        target = np.clip(
            bass * np.array([218, 37, 18]) +
            mids * np.array([25, 139, 192]) +
            highs * np.array([134, 26, 180]),
            0, 225,
        )
        self.rgb += np.where(target > self.rgb, .70, .30) * (target - self.rgb)
        self.set_light(tuple(int(channel) for channel in self.rgb))

class Listener:
    def __init__(self,pad,system=False):
        self.pad=pad
        self.system=system
        self.quit=threading.Event()
        self.status='Connecting'
        self.live=0.
        self.spectrum=np.zeros(36)
        self.light = (0., 0., 0.)
        self.levels=PRESETS['Balanced']
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def process(self,translator,pcm):
        y,power=translator.translate(pcm,self.levels)
        if power>.0001: self.live=time.monotonic()
        self.spectrum=translator.spectrum
        self.light=translator.light
        self.pad.push(y)

    def desktop(self):
        import pyaudiowpatch as audio
        with audio.PyAudio() as api:
            dev=api.get_default_wasapi_loopback()
            if 'Wireless Controller' in dev['name'] or 'DualSense' in dev['name']:
                raise OSError('Select headphones or speakers in Windows')
            rate=int(dev['defaultSampleRate'])
            count=dev['maxInputChannels']
            dsp=Translator(rate)
            self.status='System audio connected'
            stream=api.open(format=audio.paFloat32,channels=count,rate=rate,input=True,
                            input_device_index=dev['index'],frames_per_buffer=rate//100)
            try:
                while not self.quit.is_set():
                    if stream.get_read_available()<rate//100:
                        self.quit.wait(.003)
                        continue
                    data=stream.read(rate//100,exception_on_overflow=False)
                    pcm=np.frombuffer(data,'f').reshape(-1,count)
                    self.process(dsp,pcm[:,:2] if count>=2 else np.repeat(pcm,2,axis=1))
            finally:
                stream.close()

    def run(self):
        while not self.quit.is_set():
            try:
                if self.system:
                    self.desktop()
                    continue
                pid=spotify_pid()
                if not pid:
                    self.status='Open Spotify on this PC'
                    self.quit.wait(1)
                    continue
                dsp=Translator(48000)
                check=time.monotonic()
                self.status='Spotify connected'
                for pcm in packets(pid,self.quit):
                    if pcm is not None: self.process(dsp,pcm)
                    if time.monotonic()-check>1:
                        if spotify_pid()!=pid: break
                        check=time.monotonic()
            except Exception as exc:
                self.status=str(exc)[:58]
                self.quit.wait(2)

    def close(self):
        self.quit.set()
        self.thread.join(.4)
