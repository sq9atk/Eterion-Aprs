"""Direwolf na tym komputerze działa tylko wtedy, gdy radio jest włączone.

Praca przez sam APRS-IS go zatrzymuje (także uruchomionego przez aprs-start), włączenie radia
w Ustawieniach i start programu z włączonym radiem go uruchamiają. Po awarii program go nie wznawia.
"""
import fcntl
import os
import shutil
import signal
import socket
import subprocess
import threading
import time

from . import config as cfg

LOCAL = ('127.0.0.1', 'localhost', '::1')
LIMIT = 5000000  # bajtów; starszy log zostaje w direwolf.log.1
CHECK = 10  # co tyle sekund sprawdzamy, czy przy wyłączonym radiu nikt go nie uruchomił
PORT_WAIT = 75  # Direwolf 1.2 nie zajmie portu, który system trzyma jeszcze ok. minutę po zamknięciu


def wanted(config):
    """True: ma działać, False: ma nie działać, None: nie nasza sprawa."""
    radio = config['direwolf']
    if radio['enabled']:
        return True if radio['host'] in LOCAL else None
    return False if config['aprsis']['enabled'] else None


class Direwolf(object):
    def __init__(self, program='direwolf', home=cfg.HOME, data=cfg.DATA_DIR):
        self.program = program
        self.home = home
        self.conf = os.path.join(home, 'direwolf.conf')
        self.log = os.path.join(data, 'direwolf.log')
        self.lock = os.path.join(data, 'start.lock')  # ten sam bierze aprs-start
        self.state = (None, 8000)
        self.pending = False  # start do wykonania, tylko raz po włączeniu
        self.again = False  # restart na życzenie użytkownika
        self.child = None
        self._wake = threading.Event()
        self._closed = False
        self._thread = None

    def apply(self, config):
        self.state = (wanted(config), config['direwolf']['port'])
        self.pending = self.state[0] is True
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='direwolf')
            self._thread.daemon = True
            self._thread.start()
        self._wake.set()

    def obstacle(self):
        """Powód, dla którego nie da się go teraz uruchomić ponownie, albo None."""
        if self.state[0] is None:
            return 'Direwolf nie działa na tym komputerze'
        if self.state[0] is False:
            return 'Radio jest wyłączone w Ustawieniach'
        if not shutil.which(self.program):
            return 'Nie ma tu programu Direwolf'
        if not os.path.exists(self.conf):
            return 'Brakuje pliku ' + self.conf
        return None

    def restart(self):
        self.again = True
        self._wake.set()

    def close(self):
        """Kończy pilnowanie. Direwolf działa dalej."""
        self._closed = True
        self._wake.set()
        if self._thread:
            self._thread.join(3)

    def _run(self):
        while not self._closed:
            self._wake.clear()
            again, self.again = self.again, False
            try:
                if self.state[0] is False:
                    self.stop_running()
                elif again and self.obstacle() is None:
                    self.pending = False
                    self.stop_running('zatrzymany do ponownego uruchomienia')
                    self.start()
                elif self.pending:
                    self.pending = False
                    self.start()
                self._rotate()
            except OSError as e:
                print('Direwolf: {}'.format(e))
            self._wake.wait(CHECK)

    def running(self):
        """PID-y naszych (tego użytkownika) procesów Direwolfa."""
        found = []
        for name in os.listdir('/proc'):
            if not name.isdigit():
                continue
            try:
                if os.stat('/proc/' + name).st_uid != os.getuid():
                    continue
                with open('/proc/{}/stat'.format(name), 'rb') as f:
                    head, _, tail = f.read().rpartition(b')')
            except OSError:
                continue
            if head.partition(b'(')[2] == self.program[:15].encode() and not tail.strip().startswith(b'Z'):
                found.append(int(name))
        return found

    def stop_running(self, why='zatrzymany, bo radio jest wyłączone'):
        pids = self.running()
        if not pids:
            return
        # SIGINT pozwala Direwolfowi puścić PTT; kolejne sygnały, gdyby nie posłuchał
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except OSError:
                    pass
            end = time.time() + 3
            while pids and time.time() < end:
                time.sleep(0.1)
                pids = self.running()
            if not pids:
                break
        self._note(why if not pids else 'nie dał się zatrzymać')

    def _note(self, text):
        try:
            with open(self.log, 'a', encoding='utf-8') as f:
                f.write('Eterion APRS {}: Direwolf {}\n'.format(time.strftime('%F %T'), text))
        except OSError:
            pass

    def _abort(self):
        return self._closed or self.state[0] is not True

    def start(self):
        program = shutil.which(self.program)
        if not program or not os.path.exists(self.conf):
            return
        os.makedirs(os.path.dirname(self.lock), exist_ok=True)
        with open(self.lock, 'a') as lock:
            while True:  # aprs-start trzyma blokadę, dopóki sam uruchamia Direwolfa i panel
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if self._abort():
                        return
                    time.sleep(0.5)
            if self.running() or not self._port_free(self.state[1]) or self._abort():
                return
            if os.path.exists(self.log):
                os.replace(self.log, self.log + '.1')
            command = [program, '-t', '1', '-c', self.conf]  # -t 1: kolory dla zakładki Konsola
            if shutil.which('stdbuf'):
                command = ['stdbuf', '-oL'] + command
            with open(self.log, 'a') as out:
                out.write('start {}\n'.format(time.strftime('%F %T')))
                out.flush()
                self.child = subprocess.Popen(command, cwd=self.home, stdin=subprocess.DEVNULL, stdout=out,
                                              stderr=subprocess.STDOUT, start_new_session=True)
            waiter = threading.Thread(target=self.child.wait)  # bez tego zostałby proces zombie
            waiter.daemon = True
            waiter.start()

    def _port_free(self, port):
        """False, gdy ktoś na nim już słucha; inaczej czeka, aż system go zwolni."""
        end = time.time() + PORT_WAIT
        while not self._abort():
            try:
                socket.create_connection(('127.0.0.1', port), 1).close()
                return False
            except OSError:
                pass
            s = socket.socket()
            try:
                s.bind(('0.0.0.0', port))
                return True
            except OSError:
                if time.time() > end:
                    return True
                time.sleep(1)
            finally:
                s.close()
        return False

    def _rotate(self):
        """Log Direwolfa uruchomionego przez nas; skrypt aprs-start swojego pilnuje sam."""
        if self.child is None or self.child.poll() is not None:
            return
        if os.path.exists(self.log) and os.path.getsize(self.log) > LIMIT:
            shutil.copyfile(self.log, self.log + '.1')
            with open(self.log, 'r+') as f:
                f.truncate(0)
