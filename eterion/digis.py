"""Przekaźniki (digipeatery) rozpoznane z odebranych ramek i ścieżki, które z nich wynikają."""
import re
import threading

CALL = re.compile(r'^(?:[A-Z]{1,2}|[A-Z][0-9]|[0-9][A-Z]{1,2})[0-9]{1,4}[A-Z]{1,4}(?:-[0-9]{1,2})?$')
WIDE = re.compile(r'^WIDE([1-7])(?:-([0-7]))?$')
Q = re.compile(r'^qA[A-Za-z]$')
SURE = 2  # tyle punktów trzeba, żeby uznać zdolność; niepewny wniosek daje jeden
MEMORY = 7 * 86400
BASIC = (
    ('', 'bez przekaźników', 'Usłyszą Cię tylko stacje w bezpośrednim zasięgu.', None),
    ('WIDE1-1', 'jeden skok', 'Przez najbliższy przekaźnik, także domowy.', 'wide1'),
    ('WIDE2-1', 'jeden skok', 'Przez przekaźnik o dużym zasięgu.', 'widen'),
    ('WIDE1-1,WIDE2-1', 'dwa skoki', 'Najpierw najbliższy przekaźnik, potem duży. Dobra dla stacji ruchomych.', 'wide1'),
    ('WIDE2-2', 'dwa skoki', 'Przez dwa przekaźniki o dużym zasięgu. Mocniej zajmuje kanał.', 'widen'),
)


def used_hops(path):
    """(skoki już wykorzystane, pozostałe), bez gwiazdek i części dopisanej przez APRS-IS."""
    for i, hop in enumerate(path):
        if Q.match(hop):
            path = path[:i]
            break
    last = max([i for i, hop in enumerate(path) if hop.endswith('*')] or [-1])
    clean = [hop.rstrip('*') for hop in path]
    return clean[:last + 1], clean[last + 1:]


def real(hops):
    return [h for h in hops if CALL.match(h)]


def skills(used, rest, original=None):
    """Co przekaźniki obsłużyły w tej ramce: [(znak, 'wide1' albo 'widen', punkty)].

    Nowy sposób zostawia po przekaźniku wyczerpany alias (SR9A,WIDE1*) albo zmniejszony licznik
    (SR9A*,WIDE2-1). Sam zapis SR9A*,WIDE2-1 jest niejednoznaczny: mogło być WIDE1-1,WIDE2-1 albo WIDE2-2.
    `original` to ścieżka przed pierwszym przekaźnikiem, jeśli ją znamy.
    """
    out = []
    for i, hop in enumerate(used):
        if not CALL.match(hop):
            continue
        after = WIDE.match(used[i + 1]) if i + 1 < len(used) else None
        if after:
            out.append((hop, 'wide1' if after.group(1) == '1' else 'widen', 2))
            continue
        if i + 1 < len(used):
            continue
        left = WIDE.match(rest[0]) if rest else None
        earlier = bool(real(used[:i]))
        if left and left.group(2):
            n, count = int(left.group(1)), int(left.group(2))
            if n > 2 and count < n:
                out.append((hop, 'widen', 2))
            elif n > 1 and count == n and not earlier:
                out.append((hop, 'wide1', 2))
            elif n == 2 and count < n and earlier:
                out.append((hop, 'widen', 1))
        elif not rest and earlier:
            out.append((hop, 'widen', 1))
    first = real(used)[:1]
    alias = WIDE.match(original[0]) if original else None
    if first and alias:
        out.append((first[0], 'wide1' if alias.group(1) == '1' else 'widen', 2))
    return out


class Digis(object):
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.originals = {}
        self.known, self.links = store.load_digis()

    def learn(self, source, sender, info, path, now, own=None):
        """`own` to ścieżka, z którą nadaliśmy tę ramkę, gdy wraca do nas nasza własna."""
        if any(h.rstrip('*') in ('TCPIP', 'TCPXX') for h in path):
            return
        used, rest = used_hops(path)
        with self.lock:
            original = own
            if own is None and source == 'radio':
                if len(self.originals) > 2000:
                    self.originals = dict((k, v) for k, v in self.originals.items() if now - v[0] < 60)
                if not used:
                    self.originals[sender, info] = (now, rest)
                    return
                seen = self.originals.get((sender, info))
                original = seen[1] if seen and now - seen[0] < 60 else None
            names = real(used)
            if not names:
                return
            for name, skill, points in skills(used, rest, original):
                self._row(name, now)[skill] += points
            for name in names:
                self._row(name, now)
            for a, b in zip(names, names[1:]):  # b usłyszał a
                if a != b:
                    self.links[a, b] = (self.links.get((a, b), (0, 0))[0] + 1, now)
                    self.store.save_link(a, b, *self.links[a, b])
            if source == 'radio':  # ostatni w ścieżce to ten, którego sami słyszymy
                last = self._row(names[-1], now)
                last['heard'] += 1
                last['heard_ts'] = now
            if own is not None and used[0] == names[0]:  # przed nim nikt, więc usłyszał nas wprost
                first = self._row(names[0], now)
                first['us'] += 1
                first['us_ts'] = now
            for name in set(names):
                self.store.save_digi(self.known[name])

    def _row(self, name, now):
        row = self.known.setdefault(name, {
            'name': name, 'ts': now, 'heard': 0, 'heard_ts': 0, 'us': 0, 'us_ts': 0, 'wide1': 0, 'widen': 0})
        row['ts'] = now
        return row

    def suggest(self, now, mine, peer=None, peer_path=None):
        """Ścieżki do wyboru, tylko przez przekaźniki, które potwierdziły, że słyszą nas wprost.

        `peer_path` to ścieżka ostatniej ramki rozmówcy odebranej z radia.
        """
        with self.lock:
            near = [d for d in self.known.values() 
                    if d['name'] != mine and d['us'] > 0 and now - d['us_ts'] < MEMORY]
            links = dict((k, v[0]) for k, v in self.links.items() if now - v[1] < MEMORY)
            known = dict((k, dict(v)) for k, v in self.known.items())
        near.sort(key=lambda d: (d['us'], d['heard']), reverse=True)

        def able(name, skill):
            return known.get(name, {}).get(skill, 0) >= SURE

        out = {'basic': [], 'heard': [], 'peer': [], 'digis': {}}
        for path, title, note, skill in BASIC:
            out['basic'].append({'path': path, 'title': title, 'note': note, 'skill': skill,
                                 'digis': [d['name'] for d in near if skill and able(d['name'], skill)][:4]})
        for d in near[:5]:
            name = d['name']
            out['heard'].append({'path': name, 'digis': [name], 'us': d['us'], 'ts': d['us_ts']})
            onward = sorted(((n, b) for (a, b), n in links.items() if a == name and b != mine and b != peer), reverse=True)
            if onward:
                count, second = onward[0]
                out['heard'].append({'path': name + ',' + second, 'digis': [name, second], 'link': count})
            big = [b for _, b in onward if able(b, 'widen')]
            if big:
                out['heard'].append({'path': name + ',WIDE2-1', 'digis': [name, big[0]], 'then': big[:3]})
        if peer_path is not None:
            back = [h for h in reversed(real(used_hops(peer_path)[0])) if h != mine]
            if len(back) <= 3 and (not back or any(d['name'] == back[0] for d in near)):
                out['peer'].append({'path': ','.join(back), 'digis': back})
        for part in ('basic', 'heard', 'peer'):
            for item in out[part]:
                for name in item['digis']:
                    d = known.get(name)
                    out['digis'][name] = {
                        'wide1': able(name, 'wide1'), 'widen': able(name, 'widen'),
                        'us': d['us'] if d else 0, 'heard': d['heard'] if d else 0}
        return out
