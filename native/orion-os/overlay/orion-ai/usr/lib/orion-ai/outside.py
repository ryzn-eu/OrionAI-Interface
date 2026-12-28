"""Non-grabbing X11 click notifications for the temporary Orion panel."""
import ctypes as ct
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

Int, Ulong, Ptr = ct.c_int, ct.c_ulong, ct.c_void_p
class Mask(ct.Structure):
    _fields_ = [('device',Int),('length',Int),('bits',ct.POINTER(ct.c_ubyte))]
class Cookie(ct.Structure):
    _fields_ = [('type',Int),('serial',Ulong),('synthetic',Int),('display',Ptr),
                ('extension',Int),('evtype',Int),('cookie',ct.c_uint),('data',Ptr)]
class Raw(ct.Structure):
    _fields_ = Cookie._fields_[:6] + [('time',Ulong),('device',Int),('source',Int),('button',Int)]

class Outside(C.QObject):
    # XI2 raw pointer events don't take focus, intercept, or replay clicks.
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.display = self.socket = None
        self.stop_later = C.QTimer(self)
        self.stop_later.setSingleShot(True)
        self.stop_later.timeout.connect(self.stop)
        self.fallback = C.QTimer(self)
        self.fallback.timeout.connect(self.check)
        self.held = False

    def start(self):
        self.stop_later.stop()
        if self.display or self.fallback.isActive():
            return
        if G.QGuiApplication.platformName() == 'xcb':
            try:
                self.open_x11()
                return
            except (OSError,AttributeError,RuntimeError):
                self.stop()
        self.held = False
        self.fallback.start(24)

    def open_x11(self):
        x = self.x = ct.CDLL('libX11.so.6')
        xi = self.xi = ct.CDLL('libXi.so.6')
        x.XOpenDisplay.argtypes = [ct.c_char_p]
        x.XOpenDisplay.restype = Ptr
        x.XCloseDisplay.argtypes = [Ptr]
        x.XDefaultRootWindow.argtypes = [Ptr]
        x.XDefaultRootWindow.restype = Ulong
        x.XPending.argtypes = x.XConnectionNumber.argtypes = x.XFlush.argtypes = [Ptr]
        x.XNextEvent.argtypes = x.XGetEventData.argtypes = x.XFreeEventData.argtypes = [Ptr,Ptr]
        x.XQueryExtension.argtypes = [Ptr,ct.c_char_p,Ptr,Ptr,Ptr]
        xi.XIQueryVersion.argtypes = [Ptr,Ptr,Ptr]
        xi.XISelectEvents.argtypes = [Ptr,Ulong,Ptr,Int]
        d = self.display = x.XOpenDisplay(None)
        if not d:
            raise RuntimeError()
        major,minor,opcode,base,err = Int(2),Int(2),Int(),Int(),Int()
        if not x.XQueryExtension(d,b'XInputExtension',ct.byref(opcode),ct.byref(base),ct.byref(err)):
            raise RuntimeError()
        self.opcode = opcode.value
        if xi.XIQueryVersion(d,ct.byref(major),ct.byref(minor)):
            raise RuntimeError()
        # RawButtonPress, RawButtonRelease. Touch on X11 also generates
        # emulated button events, so each tap has a single activation.
        bits=(ct.c_ubyte*3)(0,128,1)
        mask=Mask(1,len(bits),bits)
        if xi.XISelectEvents(d,x.XDefaultRootWindow(d),ct.byref(mask),1):
            raise RuntimeError()
        x.XFlush(d)
        self.socket=C.QSocketNotifier(x.XConnectionNumber(d),C.QSocketNotifier.Type.Read,self)
        self.socket.activated.connect(self.drain)

    def drain(self,*_):
        if not self.display:return
        x,d=self.x,self.display
        while self.display and x.XPending(d):
            buf=(ct.c_long*24)()
            x.XNextEvent(d,ct.byref(buf))
            e=Cookie.from_buffer(buf)
            if e.type!=35 or e.extension!=self.opcode or e.evtype not in (15,16):continue
            if not x.XGetEventData(d,ct.byref(e)):continue
            try:button=ct.cast(e.data,ct.POINTER(Raw)).contents.button
            finally:x.XFreeEventData(d,ct.byref(e))
            if button in (1,2,3):self.transition(e.evtype==15)

    def check(self):
        down=bool(W.QApplication.mouseButtons().value & 7)
        if down!=self.held:self.transition(down)

    def transition(self,down):
        self.held=down
        if down:
            self.owner.outside_press()
        elif not self.owner.isVisible():
            self.owner.outside_release()
            self.stop_later.start(550)

    def stop(self):
        self.fallback.stop()
        self.stop_later.stop()
        if self.socket:
            self.socket.setEnabled(False)
            self.socket.deleteLater()
            self.socket=None
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display=None
        self.held=False
