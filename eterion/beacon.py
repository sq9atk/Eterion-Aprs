"""Ramka z pozycją własnej stacji."""

POLISH = str.maketrans('ąćęłńóśźżĄĆĘŁŃÓŚŹŻ', 'acelnoszzACELNOSZZ')


def clean(text):
    """Usuwa znaki sterujące i te, które mają w APRS znaczenie."""
    text = text.replace('{', '(').replace('|', '/').replace('~', '-')
    text = text.translate(POLISH).encode('ascii', 'replace').decode('ascii')
    return ''.join(c for c in text if c.isprintable()).strip()


def _angle(value, width, signs):
    minutes = int(round(abs(value) * 6000))
    return '{:0{w}d}{:02d}.{:02d}{}'.format(
        minutes // 6000, minutes % 6000 // 100, minutes % 100, signs[value < 0], w=width)


def position(lat, lon, symbol, comment):
    return '=' + _angle(lat, 2, 'NS') + symbol[0] + _angle(lon, 3, 'EW') + symbol[1] + comment
