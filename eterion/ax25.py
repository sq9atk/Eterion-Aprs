"""Ramki AX.25 UI i ich zapis tekstowy (TNC2)."""


class FrameError(ValueError):
    pass


class Frame(object):
    """Ramka APRS. `path` to lista tekstów; gwiazdka oznacza ostatni przekaźnik, który ją powtórzył."""

    __slots__ = ('src', 'dst', 'path', 'info')

    def __init__(self, src, dst, path, info):
        self.src = src
        self.dst = dst
        self.path = path
        self.info = info

    def text_info(self):
        try:
            return self.info.decode('utf-8')
        except UnicodeDecodeError:
            return self.info.decode('latin-1')

    def tnc2(self):
        head = ','.join([self.dst] + self.path)
        return '{}>{}:{}'.format(self.src, head, self.text_info())


def _address(raw):
    call = ''.join(chr(b >> 1) for b in raw[:6]).rstrip()
    if not call or not all(c.isalnum() and ord(c) < 128 for c in call):
        raise FrameError('zly znak w adresie')
    ssid = (raw[6] >> 1) & 15
    return '{}-{}'.format(call, ssid) if ssid else call


def _pack(address, flags):
    call, _, ssid = address.partition('-')
    ssid = int(ssid or 0)
    if not 1 <= len(call) <= 6 or not 0 <= ssid <= 15:
        raise FrameError('zły adres ' + address)
    return bytes(ord(c) << 1 for c in call.ljust(6)) + bytes([flags | 0x60 | ssid << 1])


def encode_ax25(frame):
    out = bytearray(_pack(frame.dst, 0x80) + _pack(frame.src, 0))
    for p in frame.path:
        out += _pack(p, 0)
    out[-1] |= 1
    return bytes(out) + b'\x03\xf0' + frame.info


def decode_ax25(data):
    """Bajty ramki bez flag i sumy kontrolnej. Zgłasza FrameError, gdy to nie ramka UI."""
    addresses = []
    pos = 0
    while True:
        if len(data) < pos + 7 or len(addresses) == 10:
            raise FrameError('ucięte adresy')
        addresses.append(data[pos:pos + 7])
        pos += 7
        if addresses[-1][6] & 1:
            break
    if len(addresses) < 2:
        raise FrameError('za mało adresów')
    if len(data) < pos + 2 or data[pos] & 0xEF != 0x03 or data[pos + 1] != 0xF0:
        raise FrameError('to nie jest ramka APRS')
    path = [_address(a) for a in addresses[2:]]
    used = [i for i, a in enumerate(addresses[2:]) if a[6] & 0x80]
    if used:
        path[used[-1]] += '*'
    return Frame(_address(addresses[1]), _address(addresses[0]), path, bytes(data[pos + 2:]))


def _bare(address):
    """„-0” to ten sam znak bez końcówki; niektóre bramki mimo to je dopisują."""
    digi = address.rstrip('*')
    return digi[:-2] + address[len(digi):] if digi.endswith('-0') else address


def parse_tnc2(line):
    """Wiersz z APRS-IS (bajty)."""
    head, sep, info = line.partition(b':')
    src, arrow, rest = head.partition(b'>')
    if not sep or not arrow or not info or not src:
        raise FrameError('zły wiersz')
    try:
        fields = rest.decode('ascii').split(',')
        return Frame(_bare(src.decode('ascii')), _bare(fields[0]), [_bare(f) for f in fields[1:]], info)
    except UnicodeDecodeError:
        raise FrameError('zły nagłówek')
