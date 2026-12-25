"""Historia ramek, stacji i śladów w SQLite."""
import json
import os
import sqlite3
import threading

FRAME_DAYS = 7


class Store(object):
    def __init__(self, path):
        if path != ':memory:':
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript('''
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS frames(
                id INTEGER PRIMARY KEY, ts REAL, name TEXT, sender TEXT, data TEXT);
            CREATE INDEX IF NOT EXISTS frames_name ON frames(name, id);
            CREATE INDEX IF NOT EXISTS frames_ts ON frames(ts);
            CREATE TABLE IF NOT EXISTS stations(name TEXT PRIMARY KEY, ts REAL, data TEXT);
            CREATE TABLE IF NOT EXISTS track(name TEXT, ts REAL, lat REAL, lon REAL);
            CREATE INDEX IF NOT EXISTS track_name ON track(name, ts);
        ''')

    def add_frame(self, row):
        with self.lock:
            cur = self.db.execute('INSERT INTO frames(ts, name, sender, data) VALUES(?,?,?,?)', (
                row['ts'], row['name'], row['sender'], json.dumps(row)))
            return cur.lastrowid

    def save_station(self, station):
        with self.lock:
            self.db.execute('INSERT OR REPLACE INTO stations VALUES(?,?,?)', (
                station['name'], station['ts'], json.dumps(station)))

    def add_track(self, name, ts, lat, lon):
        with self.lock:
            self.db.execute('INSERT INTO track VALUES(?,?,?,?)', (name, ts, lat, lon))

    def _rows(self, sql, args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def stations(self, since):
        return [json.loads(r[0]) for r in self._rows('SELECT data FROM stations WHERE ts>=?', (since,))]

    def frames(self, limit, name=None):
        sql, args = 'SELECT id, data FROM frames', ()
        if name is not None:
            sql, args = sql + ' WHERE name=?', (name,)
        rows = self._rows(sql + ' ORDER BY id DESC LIMIT ?', args + (limit,))
        return [dict(json.loads(data), id=i) for i, data in rows]

    def track(self, name, since):
        return self._rows('SELECT ts, lat, lon FROM track WHERE name=? AND ts>=? ORDER BY ts', (name, since))

    def commit(self):
        with self.lock:
            self.db.commit()

    def purge(self, now, station_since):
        with self.lock:
            self.db.execute('DELETE FROM frames WHERE ts<?', (now - FRAME_DAYS * 86400,))
            self.db.execute('DELETE FROM stations WHERE ts<?', (station_since,))
            self.db.execute('DELETE FROM track WHERE ts<?', (station_since,))
            self.db.commit()

    def close(self):
        with self.lock:
            self.db.commit()
            self.db.close()
