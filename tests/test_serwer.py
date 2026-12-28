"""Podsłuch radia i ponowne uruchamianie z interfejsu. Dźwięk i logind są udawane."""
import http.client
import json
import os
import tempfile
import time
from unittest import mock

from eterion import komputer, podsluch
from eterion.direwolf import Direwolf
from tests.test_direwolf import settings
from tests.test_tryby import FakeTunnel, Tryby as Baza


def wait(test):
    end = time.time() + 8
    while not test():
        if time.time() > end:
            raise AssertionError('za długo')
        time.sleep(.02)


class SerwerTest(Baza):
    # testy trybów są w test_tryby, stąd bierzemy tylko server() i ask()
    def setUp(self):
        super(SerwerTest, self).setUp()
        self.far, self.near = self.server(), self.server(engine=False)
        self.near.tunnel = FakeTunnel(self.far.server_address[1])
        self.near.panel.mode = 'interfejs'
        self.far.panel.mode = 'serwer'  # tylko on przyjmuje interfejsy
        self.played = os.path.join(self.dir, 'zagrane')

    def programs(self, **bodies):
        """Udawane programy; poza nimi w PATH zostają zwykłe."""
        folder = tempfile.mkdtemp(dir=self.dir)
        for name, body in bodies.items():
            path = os.path.join(folder, name)
            with open(path, 'w') as f:
                f.write('#!/bin/sh\n' + body + '\n')
            os.chmod(path, 0o755)
        p = mock.patch.dict(os.environ, PATH=folder + os.pathsep + os.environ['PATH'])
        p.start()
        self.addCleanup(p.stop)

    def listen(self):
        c = http.client.HTTPConnection('127.0.0.1', self.near.server_address[1], timeout=8)
        c.request('GET', '/tryb/podsluch', None, {'Accept': 'text/event-stream'})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        return c, r

    def event(self, r):
        lines = []
        while True:
            line = r.readline().decode('utf-8').strip()
            if not line:
                return lines[0].split(': ')[1], json.loads(lines[1].split(': ', 1)[1])
            lines.append(line)

    def words(self):
        return [l['text'] for l in self.far.remote.snapshot()['log']]

    def test_podsluch(self):
        self.programs(parec="while head -c 1600 /dev/zero | tr '\\0' '\\100'; do sleep .05; done",
                      pacat='exec cat > ' + self.played)
        c, r = self.listen()
        self.assertEqual(self.event(r), ('poziom', 50))  # 0x4040
        self.assertEqual(self.event(r)[0], 'poziom')
        self.assertGreater(os.path.getsize(self.played), 1600)
        self.assertEqual(self.words()[0], 'Słucha radia')
        self.assertEqual(len(podsluch._active), 2)
        r.close()
        c.close()
        wait(lambda: not podsluch._active)  # po zamknięciu strony nikt nie nagrywa i nie gra
        wait(lambda: self.words()[0] == 'Przestał słuchać radia')

    def test_podsluch_urwany(self):
        self.programs(parec='head -c 8000 /dev/zero', pacat='exec cat > ' + self.played)
        r = self.listen()[1]
        events = [self.event(r)]
        while events[-1][0] == 'poziom':
            events.append(self.event(r))
        self.assertEqual(events[-1], ('koniec', 'Przerwało się połączenie z serwerem'))
        wait(lambda: not podsluch._active)

    def test_podsluch_bez_dzwieku(self):
        self.programs(parec='exit 1', pacat='exec cat > /dev/null')
        for _ in range(podsluch.LISTENERS + 1):  # nieudane próby nie zajmują miejsc
            self.assertEqual(self.event(self.listen()[1]), ('koniec', 'Karta dźwiękowa na serwerze nie daje dźwięku'))
        self.near.tunnel.state = 'blad'
        self.assertEqual(self.event(self.listen()[1]), ('koniec', 'Brak połączenia z serwerem'))
        self.near.tunnel = None
        self.assertIn('radiostacji', self.event(self.listen()[1])[1])

    def test_podsluch_nie_dla_obcych_stron(self):
        self.assertEqual(self.ask(self.near, 'GET', '/tryb/podsluch')[0], 400)
        self.assertEqual(self.ask(self.near, 'GET', '/tryb/podsluch', Accept='text/event-stream',
                                  Origin='http://zla.example')[0], 403)

    def test_restart_programu(self):
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'program'})[0], 400)  # nie ma jak
        asked = []
        self.far.panel.restart = lambda: asked.append(None)
        with mock.patch.object(self.far, 'shutdown') as shutdown:
            status, body, _ = self.ask(self.near, 'POST', '/api/serwer', {'what': 'program'})
            wait(lambda: shutdown.called)
        self.assertEqual((status, asked), (200, [None]))
        state = json.loads(self.ask(self.near, 'GET', '/api/state')[1].decode())
        self.assertEqual(json.loads(body.decode())['boot'], state['boot'])
        wait(lambda: self.words()[0] == 'Uruchamia ponownie program')
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'inne'})[0], 400)
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', [])[0], 400)

    def test_restart_komputera(self):
        log = os.path.join(self.dir, 'logind')
        self.programs(**{'dbus-send': 'echo "$*" >> {}; echo "   string \\"$(cat {}.odp)\\""'.format(log, log)})
        for answer, status, calls in (('challenge', 400, 0), ('yes', 200, 1)):
            with open(log + '.odp', 'w') as f:
                f.write(answer)
            self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'komputer'})[0], status)
            with open(log) as f:
                self.assertEqual(f.read().count('Manager.Reboot boolean:false'), calls)
        with mock.patch.object(komputer.shutil, 'which', return_value=None):
            self.assertFalse(komputer.can_reboot())

    def test_restart_direwolfa(self):
        name = 'fakerw{}'.format(os.getpid() % 100000)
        self.programs(**{name: 'while :; do sleep 1; done'})
        wolf = self.far.engine.direwolf = Direwolf(name, self.dir, self.dir)
        self.addCleanup(wolf.stop_running)
        self.addCleanup(wolf.close)
        wolf.apply(settings(True))
        self.assertIn('direwolf.conf', json.loads(self.ask(self.near, 'GET', '/api/serwer')[1].decode())['direwolf'])
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'direwolf'})[0], 400)
        with open(wolf.conf, 'w'):
            pass
        wolf.apply(settings(True))
        wait(wolf.running)
        old = wolf.running()
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'direwolf'})[0], 200)

        def replaced():  # jeden odczyt: między dwoma stary proces może zniknąć, zanim ruszy nowy
            now = wolf.running()
            return len(now) == 1 and now[0] not in old
        wait(replaced)
        wolf.apply(settings(False))
        self.assertEqual(self.ask(self.near, 'POST', '/api/serwer', {'what': 'direwolf'})[0], 400)


for _name in dir(Baza):  # odziedziczonych testów nie puszczamy drugi raz
    if _name.startswith('test_') and _name not in SerwerTest.__dict__:
        setattr(SerwerTest, _name, None)
del Baza
