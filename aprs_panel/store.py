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
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT, peer TEXT, dir TEXT, ts REAL, text TEXT, number TEXT,
                state TEXT, source TEXT, tries INTEGER DEFAULT 0, due REAL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS messages_peer ON messages(peer, id);
            CREATE TABLE IF NOT EXISTS chats(peer TEXT PRIMARY KEY, path TEXT, seen INTEGER DEFAULT 0);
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

    # --- rozmowy ---

    COLUMNS = ('id', 'peer', 'dir', 'ts', 'text', 'number', 'state', 'source', 'tries', 'due')

    def _messages(self, where, args):
        rows = self._rows('SELECT {} FROM messages {}'.format(', '.join(self.COLUMNS), where), args)
        return [dict(zip(self.COLUMNS, r)) for r in rows]

    def message(self, message_id):
        rows = self._messages('WHERE id=?', (message_id,))
        return rows[0] if rows else None

    def messages(self, peer, limit=200):
        return self._messages('WHERE peer=? ORDER BY id DESC LIMIT ?', (peer, limit))[::-1]

    def pending(self, states):
        return self._messages('WHERE dir=\'out\' AND state IN ({}) ORDER BY id'.format(
            ','.join('?' * len(states))), tuple(states))

    def add_message(self, peer, direction, ts, text, number, state, source):
        with self.lock:
            self.db.execute('INSERT OR IGNORE INTO chats(peer) VALUES(?)', (peer,))
            cur = self.db.execute(
                'INSERT INTO messages(peer, dir, ts, text, number, state, source) VALUES(?,?,?,?,?,?,?)',
                (peer, direction, ts, text, number, state, source))
            self.db.commit()
        return self.message(cur.lastrowid)

    def update_message(self, message_id, **values):
        keys = sorted(values)
        with self.lock:
            self.db.execute('UPDATE messages SET {} WHERE id=?'.format(', '.join(k + '=?' for k in keys)),
                            [values[k] for k in keys] + [message_id])
            self.db.commit()
        return self.message(message_id)

    def seen_message(self, peer, text, number, since):
        return bool(self._rows("SELECT 1 FROM messages WHERE peer=? AND dir='in' AND text=? AND number IS ? AND ts>=?",
                               (peer, text, number, since)))

    def next_number(self):
        """Kolejny numer 1-99999, ciągły także po ponownym uruchomieniu."""
        last = self._rows("SELECT seq FROM sqlite_sequence WHERE name='messages'", ())
        return last[0][0] % 99999 + 1 if last else 1

    def chat(self, peer):
        return (self.chats(peer) or [{'peer': peer, 'path': None, 'unread': 0, 'last': None}])[0]

    def chats(self, peer=None):
        out = []
        for name, path, seen in self._rows(
                'SELECT peer, path, seen FROM chats' + (' WHERE peer=?' if peer else ''), (peer,) if peer else ()):
            last = self._messages('WHERE peer=? ORDER BY id DESC LIMIT 1', (name,))
            unread = self._rows("SELECT COUNT(*) FROM messages WHERE peer=? AND dir='in' AND id>?", (name, seen))
            out.append({'peer': name, 'path': path, 'unread': unread[0][0], 'last': last[0] if last else None})
        return out

    def set_chat(self, peer, path):
        with self.lock:
            self.db.execute('INSERT OR IGNORE INTO chats(peer) VALUES(?)', (peer,))
            self.db.execute('UPDATE chats SET path=? WHERE peer=?', (path, peer))
            self.db.commit()

    def read_chat(self, peer):
        with self.lock:
            self.db.execute('UPDATE chats SET seen=(SELECT COALESCE(MAX(id), 0) FROM messages WHERE peer=?) '
                            'WHERE peer=?', (peer, peer))
            self.db.commit()

    def delete_chat(self, peer):
        with self.lock:
            self.db.execute('DELETE FROM messages WHERE peer=?', (peer,))
            self.db.execute('DELETE FROM chats WHERE peer=?', (peer,))
            self.db.commit()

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
