import time
import hid
import sounddevice as sd

class Pad:
    def __init__(self):
        self.dev = self.stream = None
        self.state = (0,0,0,0,False,None)
        self.vertical = 0
        self.options = False
        self.dpad = 8
        self.next_try = 0
        self.last = None

    def connect(self):
        self.next_try = time.monotonic()+2
        for info in hid.enumerate(0x54c):
            if info['bus_type'] != 1 or info['product_id'] not in (0xce6,0xdf2) or info['usage'] != 5:
                continue
            self.dev = hid.device()
            self.dev.open_path(info['path'])
            self.dev.set_nonblocking(True)
            try:
                for i,d in enumerate(sd.query_devices()):
                    if ('DualSense' in d['name'] or 'Wireless Controller' in d['name']) and d['max_output_channels']==4 and 'WASAPI' in sd.query_hostapis(d['hostapi'])['name']:
                        self.stream = sd.OutputStream(device=i,channels=4,samplerate=48000,latency='low',callback=self.render)
                        self.stream.start()
                        self.status = 'USB / WAVEFORM'
                        break
            except Exception as e:
                print(e)
                self.stream = None
            self.last = None
            break

    def read(self):
        try:
            if not self.dev and time.monotonic()>self.next_try:
                self.connect()
            if self.dev:
                for _ in range(64):
                    r = self.dev.read(78)
                    if not r: break
                    if r[0]==49: r=r[1:]
                    if len(r)<37: continue
                    self.vertical = (128-r[2])/128
                    self.options = bool(r[9]&32)
                    self.dpad = r[8]&15
                    touch = None if r[33]&128 else min(1,(r[34]+256*(r[35]&15))/1919)
                    self.state = ((r[1]-128)/128,r[5]/255,r[6]/255,r[8]>>4,bool(r[10]&2),touch)
        except (OSError,ValueError) as e:
            print(e)
            self.close()
        return self.state

    def set_light(self, color, indicators=0):
        packet=bytearray(47)
        packet[1] = 0x04 | 0x10  # RGB light bar and player indicators only
        packet[43] = 0x20 | (indicators & 0x1f)  # Immediate changes without firmware fade
        packet[44:]=bytes(color)
        self.write_report(packet)

    def write_report(self,p):
        if p==self.last: return
        self.last=p
        data=bytes([2])+p
        try:
            if self.dev.write(data)<0: raise OSError('Controller disconnected')
        except OSError:
            self.dev.close()
            self.dev=None
            self.close()

    def close(self):
        if self.dev:
            self.set_light((0,0,0))
            if self.dev: self.dev.close()
        if self.stream: self.stream.close()
        self.__init__()
