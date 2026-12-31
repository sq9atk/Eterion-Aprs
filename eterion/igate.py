"""iGate tylko w jedną stronę: co z usłyszanego w eterze oddać do APRS-IS. Z internetu w eter nic nie idzie."""
from .ax25 import FrameError, parse_tnc2

REPEAT = 30  # sekund: ta sama ramka od kilku digi idzie raz
STOP = ('TCPIP', 'TCPXX', 'NOGATE', 'RFONLY')


def _inner(frame):
    """Ramka do przekazania albo None, gdy nie wolno jej wysłać do internetu."""
    if any(hop.rstrip('*') in STOP or hop.startswith('qA') for hop in frame.path):
        return None
    info = frame.info.replace(b'\r', b'\n').partition(b'\n')[0]
    if not info or info.startswith(b'?'):  # zapytania są dla stacji w zasięgu radia
        return None
    if info.startswith(b'}'):  # cudza ramka w opakowaniu: oceniamy i przekazujemy to, co w środku
        try:
            return _inner(parse_tnc2(info[1:]))
        except FrameError:
            return None
    return frame.src, frame.dst, frame.path, info


class Gate(object):
    def __init__(self):
        self.seen = {}  # (nadawca, adresat, treść) -> czas przekazania

    def line(self, frame, call, own, now):
        """Wiersz dla APRS-IS albo None. `call` to znak bramki, `own` to znaki programu (mają własną drogę)."""
        inner = _inner(frame)
        if not inner or inner[0] in own or frame.src in own:
            return None
        src, dst, path, info = inner
        key = (src, dst, info.rstrip())
        if now - self.seen.get(key, -REPEAT) < REPEAT:
            return None
        head = '{}>{}:'.format(src, ','.join([dst] + path + ['qAR', call]))
        try:
            line = head.encode('ascii') + info + b'\r\n'
        except UnicodeEncodeError:
            return None
        self.seen = dict((k, t) for k, t in self.seen.items() if now - t < REPEAT)
        self.seen[key] = now
        return line
