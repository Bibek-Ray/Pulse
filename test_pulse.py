import subprocess,time,sys
import numpy as np
import pygame as pg
import pulse_engine
from pulse_engine import Translator,MusicPad,PRESETS

def test_dsp():
    dsp=Translator(48000)
    x=np.arange(480)/48000
    for j in range(60):
        pcm=np.zeros((480,2))
        if j<20: pcm[:,0]=.09*np.sin(2*np.pi*64*(x+j*.01))
        y,_=dsp.translate(pcm,PRESETS['Balanced'])
        assert not y[:,1].any() and np.isfinite(y).all() and abs(y).max()<=.931
        if j==10: assert np.std(y[:,0])>.15
    assert not y.any()

def live():
    p=MusicPad()
    p.poll()
    player=subprocess.Popen([sys.executable,__file__,"tone"])
    pulse_engine.spotify_pid=lambda:player.pid
    source=pulse_engine.Listener(p,"system" in sys.argv)
    try:
        time.sleep(.3)
        peaks=[]
        start=time.monotonic()
        samples=[]
        while time.monotonic()-start<2.8:
            time.sleep(.008)
            power=int(time.monotonic()-source.live<.05)
            peaks.append((power,*p.rms))
            for _ in range(12):
                r=p.dev.read(64)
                if not r: break
                samples.append(np.frombuffer(bytes(r[22:28]),dtype='<i2'))
        print(source.status,'Input and output peaks',np.max(peaks,axis=0),'silence',peaks[-1])
        print('Accelerometer deviation, music then silence',np.std(samples[265:510],axis=0),np.std(samples[-55:],axis=0))
        assert min(np.max(peaks,axis=0))>.003 and max(peaks[-1])<.001
    finally:
        source.close()
        p.close()
        player.wait()

if __name__=='__main__':
    if "tone" in sys.argv:
        pg.mixer.init(48000,-16,2,512)
        time.sleep(.55)
        t=np.arange(48000)/48000
        audio=np.zeros((len(t),2))
        for i in range(4):
            u=np.maximum(t-i*.24,0)
            audio[:,i%2]+=.045*np.sin(np.pi*2*(69+i*16)*u)*np.exp(-u*18)
        pg.sndarray.make_sound((audio*32767).astype('int16')).play()
        time.sleep(2.6)
    else:
        test_dsp()
        live()
