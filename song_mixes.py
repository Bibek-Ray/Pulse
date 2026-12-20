import json
import threading
import time
from pathlib import Path

class SongMixes:
    def __init__(self,defaults):
        self.path=Path(__file__).with_name('pulse_mixes.json')
        self.default=defaults.copy()
        self.current=''
        self.detected=''
        self.saved={}
        try:
            data=json.loads(self.path.read_text(encoding='utf8'))
            self.saved={k:v for k,v in data.items() if isinstance(v,list) and len(v)==6
                        and all(isinstance(x,(int,float)) and 0<=x<=1 for x in v)}
        except (OSError,ValueError,AttributeError):
            pass
        threading.Thread(target=self.watch,daemon=True).start()

    def watch(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager
        while True:
            try:
                manager=GlobalSystemMediaTransportControlsSessionManager.request_async().get()
                session=next((s for s in manager.get_sessions() if 'spotify' in s.source_app_user_model_id.lower()),None)
                key=''
                if session:
                    info=session.try_get_media_properties_async().get()
                    if info and info.title:
                        key=json.dumps([info.title,info.artist,info.album_title],ensure_ascii=False)
                self.detected=key
            except (OSError,RuntimeError):
                self.detected=''
            time.sleep(.75)

    def select(self,levels,system):
        key='' if system else self.detected
        if key!=self.current:
            if self.current not in self.saved:
                self.default=levels.copy()
            self.current=key
            levels[:]=self.saved.get(key,self.default)

    def save(self,levels):
        if not self.current: return
        updated={**self.saved,self.current:levels.copy()}
        temp=self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(updated,ensure_ascii=False,indent=2),encoding='utf8')
        temp.replace(self.path)
        self.saved=updated
