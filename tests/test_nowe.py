import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.request

from eterion import config
from eterion.ax25 import Frame
from eterion.core import Engine
from eterion.decode import decode
from eterion.journal import Journal
from eterion.store import Store
from eterion.web import Server

POS = '5224.50N/01655.40E>'


def frame(info, src='SP3ABC', dst='APRS'):
    return Frame(src, dst, [], info.encode())


class Messaging(unittest.TestCase):
    def test_z_ramki(self):
        for info, want in (('=' + POS, True), ('@092345z' + POS, True), ('!' + POS, False), ('/092345z' + POS, False),
                           (':SP3XYZ   :czesc{1', True), ('>status', None)):
            self.assertEqual(decode(frame(info)).get('msg'), want, info)

    def test_mic_e(self):
        body = '`(_fn"Oj/'
        for mark, want in (('>', True), (']', True), ('`', True), ("'", False), ('', None)):
            got = decode(frame(body + mark + 'opis', dst='S32U6T'))
            self.assertEqual((got['kind'], got.get('msg')), ('pozycja', want), mark)

    def test_kto_pisal_ten_przyjmuje(self):
        engine = Engine(Store(':memory:'), config.validate({}))
        engine.on_frame('radio', frame('!' + POS))
        self.assertFalse(engine.stations['SP3ABC']['msg'])
        engine.on_frame('radio', frame(':SP3XYZ   :czesc{1'))
        engine.on_frame('radio', frame('!' + POS + ' dalej'))
        self.assertTrue(engine.stations['SP3ABC']['msg'])


class Wyglad(unittest.TestCase):
    def test_styl_aprsdroid(self):
        self.assertEqual(config.validate({'theme': 'aprsdroid'})['theme'], 'aprsdroid')
        self.assertEqual(config.validate({'theme': 'wojskowy'})['theme'], 'wojskowy')
        self.assertRaises(config.ConfigError, config.validate, {'theme': 'inny'})
        self.assertRaises(config.ConfigError, config.validate, {'theme': ['gg']})

    def test_usuniete_wyglady_maja_zamiennik(self):
        for old, new in (('sredni', 'ciemny'), ('gg', 'jasny'), ('moro', 'wojskowy'), ('las', 'wojskowy'), ('lcd', 'jasny'), ('karyna', 'kremowy')):
            self.assertEqual(config.validate({'theme': old, 'call': 'SP3ABC'})['theme'], new)
        for old, new in (('srednia', 'ciemna'), ('gg', 'jasna'), ('lcd', 'jasna'), ('abc', 'jasna'), ('karyna', 'kremowa')):
            self.assertEqual(config.validate({'map_tone': old})['map_tone'], new)

    def test_kolory_jak_wyglad_zostaja_takie_jak_byly(self):
        for theme, tone in (('jasny', 'jasna'), ('ciemny', 'ciemna'), ('wojskowy', 'wojskowa'), ('morski', 'jasna')):
            self.assertEqual(config.validate({'theme': theme, 'map_tone': ''})['map_tone'], tone)
        self.assertEqual(config.validate({'theme': 'ciemny', 'map_tone': 'jasna'})['map_tone'], 'jasna')
        old = config.validate({'theme': 'lab', 'map_tone': 'oscyloskop'})  # usunięty motyw i jego mapa
        self.assertEqual((old['theme'], old['map_tone']), ('ciemny', 'ciemna'))

    def test_domyslny_wyglad_tylko_dla_nowych(self):
        fresh = config.validate({})
        self.assertEqual((fresh['theme'], fresh['map'], fresh['map_tone']), ('morski', 'wektor', 'ciemna'))
        self.assertEqual(config.validate({'map': 'prosta'})['map'], 'prosta')  # wybrana wcześniej zostaje
        saved = config.validate({'theme': 'jasny', 'map': 'online', 'map_tone': 'jasna'})
        self.assertEqual((saved['theme'], saved['map'], saved['map_tone']), ('jasny', 'online', 'jasna'))

    def test_kazdy_motyw_pamieta_swoja_mape(self):
        engine = Engine(Store(':memory:'), config.validate({}))
        self.addCleanup(engine.store.close)
        engine.set_config({'theme': 'ciemny', 'map': 'wektor', 'map_tone': 'wojskowa'})
        out = engine.set_config({'theme': 'jasny', 'map': 'online', 'map_tone': 'jasna'})
        self.assertEqual(out['theme_maps'], {'morski': {'map': 'wektor', 'map_tone': 'ciemna'}, 'ciemny': {'map': 'wektor', 'map_tone': 'wojskowa'},
                                             'jasny': {'map': 'online', 'map_tone': 'jasna'}})
        self.assertEqual(config.validate({'theme': 'jasny', 'theme_maps': {'inny': 1, 'lcd': {'map': 'online', 'map_tone': 'jasna'}, 'lab': {'map': 'x'},
                                                                  'morski': {'map': 'online', 'map_tone': 'lcd'}}})['theme_maps'],
                         {'jasny': {'map': 'wektor', 'map_tone': 'jasna'}, 'morski': {'map': 'online', 'map_tone': 'jasna'}})

    def test_kazda_kolorystyka_ma_palety_i_klase(self):
        static = os.path.join(os.path.dirname(config.__file__), 'static')
        for name, entry in (('prosta.js', '{}: '), ('wektor.js', '{}: {{'), ('gestosc.js', '{}: ['), ('tereny.js', '{}: ['), ('wyglad.js', "'kolor-{}'"),
                            ('index.html', '<option value="{}"')):
            with open(os.path.join(static, name), encoding='utf-8') as f:
                text = re.sub(r"'(\w+-\w+)': ", r'\1: ', f.read())  # klucz z myślnikiem stoi w cudzysłowie
            for tone in config.TONES:
                self.assertIn(entry.format(tone), text, name)

    def test_kolory_kafelkow_bez_filtra_css(self):
        static = os.path.join(os.path.dirname(config.__file__), 'static')
        with open(os.path.join(static, 'kolory.js'), encoding='utf-8') as f:
            text = re.sub(r"'(\w+-\w+)': ", r'\1: ', f.read())
        for tone in config.TONES:
            if tone not in ('jasna', 'eterion-jasna'):
                self.assertIn(tone + ': [[', text)
        with open(os.path.join(static, 'style.css'), encoding='utf-8') as f:
            self.assertNotRegex(f.read(), r'leaflet-tile-pane[^}]*filter')  # bez akceleracji pół sekundy na odświeżenie


class Restart(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def test_listy_czyste_dziennik_zostaje(self):
        db = os.path.join(self.dir, 'h.db')
        log = os.path.join(self.dir, 'aprs-panel')
        engine = Engine(Store(db), config.validate({}), journal=Journal(log))
        engine.on_frame('radio', frame('!' + POS + 'a\nb'))
        engine.on_frame('radio', frame('!' + POS + 'drugi'))
        engine.store.add_message('SP3XYZ', 'in', 1, 'czesc', '1', 'odebrano', 'radio')
        engine.stop()
        store = Store(db)
        store.clear_heard()
        engine = Engine(store, config.validate({}))
        self.assertEqual((engine.snapshot()['frames'], engine.stations, len(store.messages('SP3XYZ'))), ([], {}, 1))
        names = sorted(os.listdir(log))
        self.assertEqual([n.split('-')[0] for n in names], ['ramki', 'stacje'])
        with open(os.path.join(log, names[0]), encoding='utf-8') as f:
            self.assertEqual(len(f.read().splitlines()), 2)
        with open(os.path.join(log, names[1]), encoding='utf-8') as f:
            self.assertEqual(len(f.read().splitlines()), 1)

    def test_zamkniecie(self):
        server = Server(('127.0.0.1', 0), Engine(Store(':memory:'), config.validate({})), 'brak')
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        url = 'http://127.0.0.1:{}/api/quit'.format(server.server_address[1])
        request = urllib.request.Request(url, b'{}', {'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=5) as r:
            self.assertEqual(json.loads(r.read().decode()), {})
        thread.join(5)
        self.assertFalse(thread.is_alive())


class Zamulacze(unittest.TestCase):
    def test_prog_powtorki_i_blokada(self):
        engine = Engine(Store(':memory:'), config.validate({'call': 'SP9ME', 'spam_count': 3}))
        for n in range(3):
            direct = frame('>status {}'.format(n))
            engine.on_frame('radio', direct)
            digi = frame('>status {}'.format(n))
            digi.path = ['SR9X*']
            engine.on_frame('radio', digi)  # powtórka przez przekaźnik
            engine.on_frame('radio', frame('>to samo', src='SP3RET'))  # sam powtarza: liczy się
            engine.on_frame('radio', frame('>ja {}'.format(n), src='SP9ME'))
            engine.on_frame('aprsis', frame('>net {}'.format(n), src='SP3NET'))
        got = engine.spammers()
        self.assertEqual([(s['name'], s['count']) for s in got['list']], [('SP3ABC', 3), ('SP3RET', 3)])
        engine.block('SP3ABC')
        self.assertEqual([s['name'] for s in engine.spammers()['list']], ['SP3RET'])
        self.assertEqual(engine.spammers(now=10 ** 10)['list'], [])


class Przekaznik(unittest.TestCase):
    def test_liczy_i_blokuje_nadawce_a_nie_przekaznik(self):
        engine = Engine(Store(':memory:'), config.validate({'spam_count': 3}))
        for n in range(3):
            via = frame('>status {}'.format(n))
            via.path = ['SR9X*']  # słyszane tylko przez przekaźnik
            engine.on_frame('radio', via)
        self.assertEqual([s['name'] for s in engine.spammers()['list']], ['SP3ABC'])
        engine.block('SR9X')
        self.assertEqual([s['name'] for s in engine.spammers()['list']], ['SP3ABC'])
        self.assertEqual([s['name'] for s in engine.snapshot()['stations']], ['SP3ABC'])
        self.assertEqual(len(engine.snapshot()['frames']), 3)
