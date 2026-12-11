"""Run selected contract tests with guards installed BEFORE app/conftest imports."""
import os
from pathlib import Path
import socket
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'

def blocked(*args, **kwargs):
    raise AssertionError('Slice 1A forbids external network / child processes')

_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
_socketpair_code = socket.socketpair.__code__

def guarded_connect(self, address):
    # Windows asyncio implements its internal wakeup socketpair via loopback.
    # Permit only the stdlib socketpair frame, never arbitrary localhost I/O.
    if sys._getframe(1).f_code is _socketpair_code:
        return _connect(self, address)
    return blocked()

def guarded_connect_ex(self, address):
    if sys._getframe(1).f_code is _socketpair_code:
        return _connect_ex(self, address)
    return blocked()

socket.socket.connect = guarded_connect
socket.socket.connect_ex = guarded_connect_ex
socket.create_connection = blocked
subprocess.Popen.__init__ = blocked
# Never read developer dotenv files, including credentials, during app import.
from pydantic_settings.sources import DotEnvSettingsSource
DotEnvSettingsSource._read_env_files = lambda self: {}

import pytest
raise SystemExit(pytest.main(sys.argv[1:] or ['-q', 'tests/test_slice1a_contract.py']))
