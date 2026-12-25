#!/usr/bin/env python3
"""Robi aprs_panel/vendor/aprs_deviceid/tocalls.json ze spisu aprs-deviceid.

Użycie: tools/urzadzenia.py tocalls.yaml (z github.com/aprsorg/aprs-deviceid). Wymaga PyYAML, tylko tutaj.
"""
import json
import os
import re
import sys

import yaml

OUT = os.path.join(os.path.dirname(__file__), '..', 'aprs_panel', 'vendor', 'aprs_deviceid', 'tocalls.json')
CALLSIGN = re.compile(r'\b[A-Z]{1,2}\d[A-Z]{1,4}\b|,')  # autor jako „vendor” nic czytającemu nie mówi


def entry(item):
    vendor, model = str(item.get('vendor', '')), str(item.get('model', ''))
    if vendor in ('Unknown', 'Open Source') or (model and CALLSIGN.search(vendor)):
        vendor = ''
    if model == 'Unknown' or model == 'Experimental':
        return None
    name = model if model.startswith(vendor) else (vendor + ' ' + model).strip()
    return [name, item.get('class', '')] if name else None


def main(path):
    with open(path, encoding='utf-8') as f:
        data = yaml.safe_load(f)
    out = {
        'source': 'https://github.com/aprsorg/aprs-deviceid',
        'license': 'CC BY-SA 2.0, http://creativecommons.org/licenses/by-sa/2.0/',
        'tocalls': dict((t['tocall'], entry(t)) for t in data['tocalls'] if entry(t)),
        'mice': dict((m['suffix'], entry(m)) for m in data['mice']),
        'legacy': [[m['prefix'], m.get('suffix', ''), entry(m)] for m in data['micelegacy']],
    }
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, sort_keys=True, indent=0)
        f.write('\n')
    print(len(out['tocalls']), len(out['mice']), len(out['legacy']))


if __name__ == '__main__':
    main(sys.argv[1])
