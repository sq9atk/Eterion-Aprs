"""Zarządzanie Direwolfem na udawanym programie o innej nazwie; prawdziwego nie dotyka."""
import os
import shutil
import socket
import tempfile
import time
import unittest

from eterion import config
from eterion.direwolf import Direwolf, wanted

NAME = 'fakedw{}'.format(os.getpid() % 100000)


def wait(test):
    end = time.time() + 15
    while not test():
        if time.time() > end:
            raise AssertionError('za długo')
        time.sleep(0.05)


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def settings(radio, internet=True, host='127.0.0.1'):
    return config.validate({
        'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'aprsis': {'enabled': internet},
        'direwolf': {'enabled': radio, 'host': host, 'port': free_port()}})


class DirewolfTest(unittest.TestCase):
    def test_wanted(self):
        self.assertIs(wanted(settings(True)), True)
        self.assertIs(wanted(settings(False)), False)
        self.assertIsNone(wanted(settings(False, internet=False)))
        self.assertIsNone(wanted(settings(True, host='192.168.1.5')))

    def test_start_and_stop(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        program = os.path.join(folder, NAME)
        with open(program, 'w') as f:
            f.write('#!/bin/sh\necho "args $*"\nwhile :; do sleep 1; done\n')
        os.chmod(program, 0o755)
        path = os.environ['PATH']
        os.environ['PATH'] = folder + os.pathsep + path
        self.addCleanup(os.environ.__setitem__, 'PATH', path)
        wolf = Direwolf(NAME, folder, folder)
        self.addCleanup(wolf.stop_running)
        self.addCleanup(wolf.close)

        wolf.apply(settings(True))  # bez direwolf.conf nic nie uruchamia
        time.sleep(0.5)
        self.assertEqual(wolf.running(), [])
        with open(wolf.conf, 'w'):
            pass
        wolf.apply(settings(True))
        wait(lambda: wolf.running())
        wait(lambda: 'args -t 1 -c ' + wolf.conf in open(wolf.log, encoding='utf-8').read())
        wolf.apply(settings(True))  # drugi raz nie uruchamia drugiego
        time.sleep(0.5)
        self.assertEqual(len(wolf.running()), 1)
        wolf.apply(settings(False))
        wait(lambda: not wolf.running())
        wait(lambda: 'zatrzymany' in open(wolf.log, encoding='utf-8').read())


if __name__ == '__main__':
    unittest.main()
