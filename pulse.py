"""Pulse — stereo music haptics for USB DualSense."""
import os
import json
from song_mixes import SongMixes
from lights import LightShow, MODES
import time
from functools import lru_cache
import numpy as np
import pygame as pg
from pulse_engine import MusicPad,Listener,PRESETS,MINT

WHITE='#f5f6fc'
GRAY='#a2acc1'
CARD='#171d29'
BASE='#0c1019'
PINK=(204,161,255)
W,H=768,756

@lru_cache(None)
def font(size,bold=False):
    file='segoeuib.ttf' if bold else 'segoeui.ttf'
    return pg.font.Font(os.path.join(os.environ['WINDIR'],'Fonts',file),size)

class Pulse:
    def __init__(self):
        pg.display.init()
        pg.font.init()
        pg.display.set_caption('Pulse   /   Music for DualSense')
        self.screen=pg.display.set_mode((W,H))
        self.pad=MusicPad()
        self.listener=Listener(self.pad)
        self.levels=[.75,*PRESETS['Balanced']]
        self.mixes=SongMixes(self.levels)
        self.solo=""
        self.light_mode = MODES[0]
        self.drag=None
        self.bars=np.zeros(64)
        self.meters=np.zeros(2)
        self.note=''
        self.buttons=[]

    def text(self,msg,x,y,size=16,col=WHITE,bold=False,at='midleft'):
        s=font(size,bold).render(msg,True,col)
        self.screen.blit(s,s.get_rect(**{at:(x,y)}))

    def box(self,rect,color,r=10):
        pg.draw.rect(self.screen,color,rect,border_radius=r)

    def button(self,rect,label,action,on=False):
        hover=pg.Rect(rect).collidepoint(pg.mouse.get_pos())
        self.box(rect,MINT if on else '#39455a' if hover else '#242d3f',9)
        x,y,w,h=rect
        self.text(label,x+w//2,y+h//2,15,BASE if on else WHITE,True,'center')
        self.buttons.append((pg.Rect(rect),action))

    def draw(self):
        self.buttons.clear()
        self.screen.fill(BASE)
        for j,h in enumerate((13,28,42,24,12)):
            self.box((34+j*7,42-h//2,4,h),MINT,2)
        self.text('Pulse',83,39,32,WHITE,True)
        self.text('MUSIC   /   HAPTICS',184,44,13,GRAY,True)
        p=self.pad
        ok=p.stream is not None and p.stream.active
        status='DualSense   /   USB' if ok else 'Connect DualSense by USB'
        self.text(status,731,40,16,MINT if ok else '#ffc28a',True,'midright')
        self.box((30,83,708,211),CARD,17)
        source=self.listener
        live=time.monotonic()-source.live<.19
        title=source.status
        if title.endswith('connected'):
            title=('Playing' if live else 'Waiting for music')+'   /   '+('System audio' if source.system else 'Spotify')
        if self.mixes.current:
            song,artist,_=json.loads(self.mixes.current)
            title=('II   ' if not live else '')+song+'  /  '+artist
        while font(17,True).size(title)[0]>475:
            title=title[:-2]+'?'
        self.text(title,53,113,17,WHITE,True)
        self.button((547,97,167,34),'Use Spotify only' if source.system else 'Use system audio', 'switch')
        spectrum=source.spectrum
        bins=np.interp(np.linspace(0,len(spectrum)-1,64),np.arange(len(spectrum)),spectrum)
        self.bars=np.maximum(self.bars*.87,bins if live else 0)
        for j,amp in enumerate(self.bars):
            h=4+int(90*amp)
            color=tuple(int(a+(b-a)*j/63) for a,b in zip(MINT,PINK))
            self.box((54+10.4*j,190-h/2,6,h),color if live else '#384459',3)
        self.meters=np.maximum(self.meters*.89,np.array(p.rms)*1.8)
        for i,level in enumerate(self.meters):
            x=54+343*i
            self.text(['L','R'][i],x,263,13,GRAY,True)
            self.box((x+23,260,294,6),'#30384c',3)
            self.box((x+23,260,294*min(1,level),6),[MINT,PINK][i],3)
        for j,(key,val) in enumerate(PRESETS.items()):
            self.button((30+j*240,312,228,44),key,key,tuple(self.levels[1:])==val)
        for i,name in enumerate(['Strength','Bassline','Kick','Snare','Hi-hats','Build / drop']):
            y=386+i*39
            self.text(name,34,y,17,WHITE,i==0)
            amount=self.levels[i]
            self.box((154,y-3,502,7),'#30384c',4)
            self.box((154,y-3,502*amount,7),MINT if i<2 else PINK,4)
            pg.draw.circle(self.screen,WHITE,(154+502*amount,y),8)
            self.text(f'{amount:.0%}',734,y,15,GRAY,True,'midright')
        hint = 'Controller mixer disabled in System Audio' if source.system else (
            self.solo or 'Touchpad   Bass to detail      /      L2   Rhythm      /      R2   Highs'
        )
        self.text(hint,34,628,16,MINT if self.solo and not source.system else GRAY)
        if self.mixes.current:
            saved=self.mixes.saved.get(self.mixes.current)==self.levels
            self.button((555,609,176,38),'Mix saved' if saved else 'Save song mix','save',saved)
        self.button((30,661,204,43),'Resume haptics' if p.paused else 'Pause haptics','pause',p.paused)
        self.button((246,661,169,43),'Open Spotify','open')
        self.text('Lights',34,730,15,GRAY,True)
        for i,mode in enumerate(MODES):
            self.button((95+106*i,715,100,30),mode,mode,self.light_mode==mode)
        rgb, mask = p.lighting
        for x in (546,706):
            self.box((x,725,28,10),rgb if any(rgb) else '#30384c',5)
        for i in range(5):
            dot = WHITE if mask & (1 << i) else '#384459'
            pg.draw.circle(self.screen,dot,(594+23*i,730),5)
        msg='All sound on default output' if source.system else 'Spotify desktop on this PC'
        self.text(self.note or msg,734,682,14,GRAY,False,'midright')
        pg.display.flip()

    def toggle(self,action):
        self.note=''
        if action in MODES:
            self.light_mode = action
        elif action=='save':
            try:
                self.mixes.save(self.levels)
            except OSError:
                self.note='Could not save mix'
        elif action=='switch':
            self.listener.close()
            self.listener=Listener(self.pad,not self.listener.system)
        elif action=='open':
            try: os.startfile('spotify:')
            except OSError: self.note='Open Spotify from Start'
        elif action=='pause': self.pad.paused=not self.pad.paused
        else: self.levels[1:]=PRESETS[action]

    def mix(self):
        self.mixes.select(self.levels,self.listener.system)
        if self.listener.system:
            self.solo = ''
            self.pad.level = self.levels[0]
            self.listener.levels = tuple(self.levels[1:])
            return
        _,left,right,_,_,touch=self.pad.state
        if touch is not None:
            deep=PRESETS['Deep bass']
            silk=PRESETS['Silk']
            self.levels[1:]=[round(a+(b-a)*touch,4) for a,b in zip(deep,silk)]
        bass,kick,snare,hats,build=self.levels[1:]
        self.solo=''
        if left>.15 and right<=.15:
            self.solo='L2 held   /   Bass and drums'
            hats=0
            build=0
        elif right>.15 and left<=.15:
            self.solo='R2 held   /   Snare and hi-hats'
            bass=kick=build=0
        self.pad.level=self.levels[0]
        self.listener.levels=(bass,kick,snare,hats,build)

    def run(self):
        clock=pg.time.Clock()
        try:
            while True:
                for e in pg.event.get():
                    if e.type==pg.QUIT or (e.type==pg.KEYDOWN and e.key==pg.K_ESCAPE):return
                    if e.type==pg.KEYDOWN and e.key==pg.K_SPACE:self.toggle('pause')
                    if e.type==pg.MOUSEBUTTONDOWN and e.button==1:
                        for rect,key in self.buttons:
                            if rect.collidepoint(e.pos): self.toggle(key)
                        for i in range(len(self.levels)):
                            if pg.Rect(140,368+39*i,530,36).collidepoint(e.pos):self.drag=i
                    if e.type==pg.MOUSEBUTTONUP: self.drag=None
                if self.drag is not None:
                    self.levels[self.drag]=max(0,min(1,(pg.mouse.get_pos()[0]-154)/502))
                live = time.monotonic() - self.listener.live < .19
                frame = self.listener.light if live else None
                self.pad.poll(LightShow.display(frame, self.light_mode))
                self.mix()
                self.draw()
                if os.getenv('PULSE_PREVIEW'):
                    pg.image.save(self.screen,'pulse.png')
                    return
                clock.tick(45)
        finally:
            self.pad.paused=True
            self.listener.close()
            self.pad.close()
            pg.quit()

if __name__=='__main__': Pulse().run()
