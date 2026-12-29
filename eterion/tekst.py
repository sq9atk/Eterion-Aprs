"""Kompresja długich wiadomości między programami Eterion APRS.

Sposób jest jawny: tekst w UTF-8 („Z”) albo cp1250 („W”, polskie litery w jednym bajcie), ściśnięty czystym strumieniem
deflate ze słownikiem startowym WORDS, a potem zapisany znakami z bitmap.ALPHABET, tak jak obrazki. Przesyłanie: images.py.

WORDS jest częścią protokołu: zmiana choćby jednej litery sprawi, że starszy program nie odczyta wiadomości.
Nowy słownik wymaga nowej litery zapisu. Najczęstsze słowa stoją na końcu, bo bliższe odwołania są krótsze.
"""
import binascii
import zlib

from . import bitmap

MAX_CHARS = 5000
CODECS = {'Z': 'utf-8', 'W': 'cp1250'}
WORDS = (
    'https://www. http:// .com .pl/ @gmail.com SP1 SP2 SP3 SP4 SP5 SP6 SP7 SP8 SP9 SQ9 SR9 SO9 HF9 -7 -9 -10 '
    'styczeń luty marzec kwiecień maj czerwiec lipiec sierpień wrzesień październik listopad grudzień '
    'poniedziałek wtorek środa czwartek piątek sobota niedziela dzisiaj jutro wczoraj wieczorem rano popołudniu '
    'Kraków Warszawa Katowice Wrocław Poznań Gdańsk Łódź Śląsk Polska ulica miasto droga '
    'częstotliwość przemiennik przemiennika modulacja transceiver radiostacja radio antena anteny antenę kabel zasilacz '
    'akumulator bateria moc watów MHz kHz 145.500 144.800 432.500 pasmo pasmie na 2m na 70cm FM SSB CW FT8 DMR D-STAR C4FM '
    'Eterion APRS Direwolf digi bramka beacon ramka ramki pakiet ścieżka WIDE1-1 WIDE2-1 zasięg sygnał szum odbiór '
    'nadawanie nadajnik odbiornik krótkofalowiec krótkofalarstwo łączność łączności zawody znak lokator raport 59 599 '
    'temperatura pogoda wiatr deszcz śnieg stopni godzina godzinie minut sekund kilometrów metrów '
    'spotkanie spotykamy się zadzwoń telefon numer napisz odpisz wyślij wysłałem dostałem odebrałem słyszę słychać słyszałem '
    'program programu programie komputer komputera internet internetu wersja wersji ustawienia działa działało nie działa '
    'pozdrawiam serdecznie pozdrowienia dziękuję dzięki bardzo proszę przepraszam gratulacje powodzenia do usłyszenia 73 '
    'możliwe możesz możemy mogę można trzeba powinien powinno będzie będę będziemy byłem było były była jestem jesteś jest są '
    'zrobić zrobię zrobiłem robić chciałbym chcę chcesz wiem wiesz myślę widzę widać mam masz mamy miał miałem mieć '
    'wszystko wszystkie wszyscy każdy każda któryś który która które których którym jakiś jaki jaka jakie taki taka takie '
    'pierwszy drugi trzeci ostatni nowy nowa nowe stary dobry dobra dobrze lepiej lepszy gorzej duży mały wysoki długi krótki '
    'the and you for that with this have from are not was but will your can '
    'jeszcze również także tylko teraz potem później wcześniej najpierw zawsze nigdy czasem często zaraz właśnie właściwie '
    'ponieważ dlatego dlaczego żeby jeżeli jeśli gdyby kiedy gdzie tutaj tam skąd dokąd jak bo ale albo lub oraz więc czyli '
    'przez przed przy podczas między według bez dla pod nad około koło ponad obok od do po za ze we na o u z w i a '
    'tego temu tym tych tej ten ta to te jego jej ich im mu mnie mi ciebie ci cię się nas nam was wam ja ty on ona ono my wy oni '
    'Cześć! Hej, Dzień dobry, Witam, co słychać? Tak, Nie, OK. '
    'że nie to jest na się, ale nie wiem czy to jest, a potem jak to będzie. ')
DICTIONARY = dict((letter, WORDS.encode(coding)) for letter, coding in CODECS.items())


def tidy(text):
    """Tekst do wysłania: bez znaków sterujących, z zachowanym podziałem na wiersze."""
    text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ')
    return ''.join(c for c in text if c == '\n' or c.isprintable()).strip()


def checksum(text):
    return '{:08x}'.format(binascii.crc32(text.encode('utf-8')) & 0xffffffff)


def pack(text):
    """(litera zapisu, treść do ramek): krótszy z dwóch zapisów."""
    found = []
    for letter, coding in sorted(CODECS.items()):
        try:
            data = text.encode(coding)
        except UnicodeEncodeError:  # znaki spoza cp1250, np. emoji
            continue
        for strategy in (zlib.Z_DEFAULT_STRATEGY, 4):  # 4 to Z_FIXED, bez nazwy w Pythonie do 3.5; stałe kody wygrywają przy krótkich tekstach
            deflate = zlib.compressobj(9, zlib.DEFLATED, -15, 9, strategy, DICTIONARY[letter])
            found.append((letter, deflate.compress(data) + deflate.flush()))
    letter, data = min(found, key=lambda f: len(f[1]))
    return letter, bitmap.to_text(data)


def unpack(letter, body):
    """Zgłasza ValueError, gdy treść jest uszkodzona albo za długa po rozpakowaniu."""
    inflate = zlib.decompressobj(-15, zdict=DICTIONARY[letter])
    try:
        data = inflate.decompress(bitmap.from_text(body), MAX_CHARS * 4 + 1)  # mała ramka nie może rozwinąć się bez końca
    except zlib.error as e:
        raise ValueError(str(e))
    if not inflate.eof:
        raise ValueError('niepełna treść')
    text = data.decode(CODECS[letter])
    if len(text) > MAX_CHARS or tidy(text) != text:
        raise ValueError('zła treść')
    return text
