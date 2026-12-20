"""Windows application loopback. Only the selected process tree is included."""
import ctypes as c
import threading
import uuid
import numpy as np

P,U,H=c.c_void_p,c.c_uint32,c.c_long
out=c.byref
ole=c.windll.ole32
kernel=c.windll.kernel32

class Process(c.Structure):
    _fields_=[('size',U),('use',U),('pid',U),('heap',P),('module',U),
              ('threads',U),('parent',U),('priority',H),('flags',U),('name',c.c_wchar*260)]

def spotify_pid():
    kernel.CreateToolhelp32Snapshot.restype=P
    snapshot=P(kernel.CreateToolhelp32Snapshot(2,0))
    procs={}
    try:
        p=Process(c.sizeof(Process))
        ok=kernel.Process32FirstW(snapshot,out(p))
        while ok:
            if p.name.lower()=='spotify.exe': procs[p.pid]=p.parent
            ok=kernel.Process32NextW(snapshot,out(p))
    finally:
        kernel.CloseHandle(snapshot)
    return next((pid for pid,parent in procs.items() if parent not in procs),None)

def guid(s):
    return uuid.UUID(s).bytes_le

def check(hr):
    if hr<0: raise OSError(f'WASAPI 0x{hr & 0xffffffff:08X}')

def method(obj,idx,*types):
    table=c.cast(obj,c.POINTER(c.POINTER(P)))[0]
    return c.WINFUNCTYPE(H,P,*types)(table[idx])

class Variant(c.Structure):
    _fields_=[('vt',c.c_ushort),('reserved',c.c_ushort*3),('size',U),('blob',P)]

class Format(c.Structure):
    _pack_=1
    _fields_=[('tag',c.c_ushort),('channels',c.c_ushort),('rate',U),('bytes',U),
              ('align',c.c_ushort),('bits',c.c_ushort),('extra',c.c_ushort)]

@c.WINFUNCTYPE(H,P,P,c.POINTER(P))
def query(this,iid,result):
    if c.string_at(iid,16) in (guid('00000000-0000-0000-c000-000000000046'),
                               guid('94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90'),
                               guid('41D949AB-9862-444A-80F6-C261334DA5EB')):
        result[0]=this
        return 0
    result[0]=None
    return -2147467262

# The completion handler is a singleton with process lifetime.
@c.WINFUNCTYPE(U,P)
def ref(this): return 2

ready=threading.Event()
@c.WINFUNCTYPE(H,P,P)
def complete(this,op):
    ready.set()
    return 0

table=(P*4)(*[c.cast(f,P) for f in (query,ref,ref,complete)])
handler=c.cast(table,P)
lock=threading.Lock()

def activate(pid):
    with lock:
        ready.clear()
        params=(U*3)(1,pid,0)
        blob=Variant(65,(c.c_ushort*3)(),c.sizeof(params),c.cast(params,P))
        op=P()
        iid=guid('1CB9AD4C-DBFA-4c32-B178-C2F568A703B2')
        check(c.windll.mmdevapi.ActivateAudioInterfaceAsync(
            r'VAD\Process_Loopback',iid,out(blob),out(handler),out(op)))
        try:
            if not ready.wait(6): raise OSError('Audio activation timed out')
            hr=H()
            client=P()
            check(method(op,3,P,P)(op,out(hr),out(client)))
            check(hr.value)
            return client
        finally:
            method(op,2)(op)

def packets(pid,stop):
    check(ole.CoInitializeEx(None,0))
    client=capture=None
    try:
        client=activate(pid)
        fmt=Format(3,2,48000,384000,8,32,0)
        check(method(client,3,U,U,c.c_int64,c.c_int64,P,P)(client,0,0x88020000,1000000,0,out(fmt),None))
        capture=P()
        check(method(client,14,P,P)(client,guid('C8ADBD64-E71E-48a0-A4DE-185C395CD317'),out(capture)))
        check(method(client,10)(client))
        size=method(capture,5,P)
        get=method(capture,3,P,P,P,P,P)
        release=method(capture,4,U)
        n,flags,ptr=U(),U(),P()
        idle=0
        while not stop.is_set():
            check(size(capture,out(n)))
            if not n.value:
                idle+=1
                if idle%200==0: yield None
                stop.wait(.002)
                continue
            check(get(capture,out(ptr),out(n),out(flags),None,None))
            try:
                block=np.zeros((n.value,2),'f') if flags.value&2 else np.frombuffer(c.string_at(ptr,n.value*8),'f').reshape(-1,2)
            finally:
                check(release(capture,n))
            yield block
    finally:
        if capture: method(capture,2)(capture)
        if client:
            method(client,11)(client)
            method(client,2)(client)
        ole.CoUninitialize()
