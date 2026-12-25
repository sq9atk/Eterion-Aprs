"""Serce programu. Nie zna przeglądarki: interfejs dostaje migawkę i strumień zdarzeń."""
import math
import queue
import threading
import time

from . import config as cfg
from .decode import decode
from .links import AgwLink, AprsIsLink, KissLink

DUPLICATE_SECONDS = 30
JUMP_KMH = 1500  # szybszy ruch to błąd dekodowania albo GPS
FIELDS = ('lat', 'lon', 'symbol', 'course', 'speed', 'altitude', 'comment', 'weather')


def distance(lat1, lon1, lat2, lon2):
    """Kilometry i azymut w stopniach."""
    a, b, d = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(d / 2) ** 2
    km = 12742 * math.asin(min(1, math.sqrt(h)))
    y = math.sin(d) * math.cos(b)
    x = math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(d)
    return km, math.degrees(math.atan2(y, x)) % 360


class Engine(object):
    def __init__(self, store, config, config_path=None):
        self.store = store
        self.config = config
        self.config_path = config_path
        self.lock = threading.RLock()
        self.config_lock = threading.Lock()
        self.links = {}
        self.states = {}
        self.recent = {}
        self.listeners = []
        self._stop = threading.Event()
        self.stations = dict((s['name'], s) for s in store.stations(self._since()))

    def _since(self):
        return time.time() - self.config['station_hours'] * 3600

    # --- uruchamianie ---

    def start(self):
        for source in ('radio', 'aprsis'):
            self._start_link(source)
        thread = threading.Thread(target=self._maintain, name='porzadki')
        thread.daemon = True
        thread.start()

    def stop(self):
        self._stop.set()
        for link in list(self.links.values()):
            link.stop()
        self.store.close()

    def _start_link(self, source):
        old = self.links.pop(source, None)
        if old:
            old.stop()
        c = self.config
        if source == 'radio':
            part = c['direwolf']
            kind = AgwLink if part['type'] == 'agwpe' else KissLink
            args = ()
        else:
            part = c['aprsis']
            kind = AprsIsLink
            args = (c['call'], c['lat'], c['lon'], part['radius'])
        if not part['enabled']:
            self.on_state(source, 'wylaczono', 'Wyłączone')
            return
        self.links[source] = kind(part['host'], part['port'], self.on_frame, self.on_state, *args)
        self.links[source].start()

    def set_config(self, raw):
        """Zgłasza ConfigError, gdy ustawienia są złe."""
        new = cfg.validate(raw)
        with self.config_lock:
            old, self.config = self.config, new
            if self.config_path:
                cfg.save(self.config_path, new)
            if old['direwolf'] != new['direwolf']:
                self._start_link('radio')
            place = ('call', 'lat', 'lon', 'aprsis')
            if [old[k] for k in place] != [new[k] for k in place]:
                self._start_link('aprsis')
        self._publish('config', new)
        return new

    def _maintain(self):
        next_purge = 0
        while not self._stop.wait(2):
            self.store.commit()
            now = time.time()
            if now < next_purge:
                continue
            next_purge = now + 300
            since = self._since()
            with self.lock:
                gone = [n for n, s in self.stations.items() if s['ts'] < since]
                for name in gone:
                    del self.stations[name]
            for name in gone:
                self._publish('gone', name)
            self.store.purge(now, since)

    # --- zdarzenia dla interfejsu ---

    def subscribe(self):
        q = queue.Queue(2000)
        with self.lock:
            self.listeners.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.listeners:
                self.listeners.remove(q)

    def _publish(self, kind, data):
        with self.lock:
            for q in list(self.listeners):
                try:
                    q.put_nowait((kind, data))
                except queue.Full:  # interfejs przestał czytać; połączy się ponownie po migawkę
                    self.listeners.remove(q)
                    q.closed = True

    def snapshot(self):
        with self.lock:
            return {
                'config': self.config,
                'links': dict(self.states),
                'stations': [dict(s) for s in self.stations.values()],
                'frames': self.store.frames(200),
                'now': time.time(),
            }

    def station(self, name):
        with self.lock:
            station = self.stations.get(name)
        if station is None:
            return None
        return {'station': station, 'track': self.store.track(name, self._since()),
                'frames': self.store.frames(30, name)}

    # --- odbiór ---

    def on_state(self, source, state, text):
        self.states[source] = {'state': state, 'text': text}
        self._publish('link', dict(self.states[source], source=source))

    def on_frame(self, source, frame):
        now = time.time()
        report = decode(frame)
        row = dict(report, ts=now, source=source, raw=frame.tnc2())
        with self.lock:
            key = (report['sender'], frame.info if 'gate' not in report else frame.info.partition(b':')[2])
            if len(self.recent) > 5000:
                self.recent = dict((k, t) for k, t in self.recent.items() if now - t < DUPLICATE_SECONDS)
            repeated = now - self.recent.get(key, 0) < DUPLICATE_SECONDS
            if not repeated:
                self.recent[key] = now
            row['repeated'] = repeated
            row['id'] = self.store.add_frame(row)
            self._publish('frame', row)
            station = self._update_station(source, frame, report, now, repeated)
            if station:
                self.store.save_station(station)
                self._publish('station', station)

    def _update_station(self, source, frame, report, now, repeated):
        name = report['name']
        old = self.stations.get(name)
        if report.get('alive') is False:
            if old:
                del self.stations[name]
                self._publish('gone', name)
            return None
        station = dict(old or {'name': name, 'first': now, 'count': 0, 'heard': {}})
        station['ts'] = now
        station['heard'] = dict(station['heard'], **{source: now})
        if repeated and old:
            self.stations[name] = station
            return station
        station['count'] += 1
        station['kind'] = 'obiekt' if report['kind'] == 'obiekt' else 'stacja'
        station['sender'] = report['sender']
        station['path'] = ','.join(frame.path)
        station['gate'] = report.get('gate')
        if source == 'radio':
            station['direct'] = 'gate' not in report and not any(p.endswith('*') for p in frame.path)
        if 'lat' in report and self._position_ok(station, report, now):
            moved = not old or (old.get('lat'), old.get('lon')) != (report['lat'], report['lon'])
            for key in FIELDS:
                station.pop(key, None)
            station['pos_ts'] = now
            if moved:
                self.store.add_track(name, now, report['lat'], report['lon'])
            station.update((k, report[k]) for k in FIELDS if k in report)
        else:
            if report['kind'] == 'status':
                station['status'] = report['comment']
            if 'weather' in report:
                station['weather'] = report['weather']
        self.stations[name] = station
        return station

    @staticmethod
    def _position_ok(station, report, now):
        """Odrzuca pojedynczy niemożliwy skok. Drugi raport z tego samego miejsca potwierdza zmianę."""
        if 'lat' not in station:
            return True
        here = report['lat'], report['lon']
        suspect = station.pop('suspect', None)
        if suspect and distance(suspect[0], suspect[1], *here)[0] < 50:
            return True
        km = distance(station['lat'], station['lon'], *here)[0]
        hours = max(now - station['pos_ts'], 1) / 3600
        if km < 2 or km / hours < JUMP_KMH:
            return True
        station['suspect'] = here
        return False
