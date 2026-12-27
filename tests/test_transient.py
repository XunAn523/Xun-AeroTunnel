"""Small in-memory replay fixtures. Does not open any published case or start a solver."""
import gzip
import hashlib
import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import transient as tr


class Replay(unittest.TestCase):
    row = dict(run_id='variant', manifest='revision-2')
    base = dict(field_sha='archived-U', dims=[2, 1, 1], bounds=[[0]*3, [1]*3])

    def packed(self, **changes):
        raw = struct.pack('<12e', *range(12))
        header = dict(format=tr.FORMAT, run=self.row['run_id'], base=self.base['field_sha'],
                      manifest=self.row['manifest'], dims=self.base['dims'], bounds=self.base['bounds'],
                      dt=.0005, maxCo=2, times=[0, .001, .0025], sha256=hashlib.sha256(raw).hexdigest())
        header.update(changes)
        buf = json.dumps(header).encode()
        return gzip.compress(struct.pack('<I', len(buf)) + buf + raw)

    def test_matching_cache_only(self):
        with TemporaryDirectory() as d, patch.object(tr, 'REPLAY', Path(d)):
            dst = tr.path(self.row, self.base)
            with self.assertRaisesRegex(ValueError, '没有瞬态'):
                tr.read(self.row, self.base)
            self.assertFalse(dst.exists())
            stored = self.packed()
            dst.write_bytes(stored)
            m, body = tr.read(self.row, self.base)
            self.assertEqual(m['times'][-1], .0025)
            self.assertEqual(body, gzip.decompress(stored))
            self.assertEqual(tr.read(self.row, self.base, compressed=True)[1], stored)
            self.assertNotEqual(dst, tr.path(dict(self.row, manifest='next'), self.base))

    def test_incompatible_frames(self):
        for change in [dict(run='stock'), dict(manifest='v1'), dict(base='another U'), dict(dims=[1, 2, 1]),
                       dict(bounds=[[0]*3, [2]*3]), dict(sha256='invalid'), dict(times=[0, .01, .01]),
                       dict(times=[.001, .002, .003]), dict(times=[0, .01]), dict(times=[0, .01, float('inf')]),
                       dict(maxCo=float('nan')), dict(dt=-1)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                tr.decode(self.row, self.base, self.packed(**change))

    def test_truncated_or_damaged(self):
        for damaged in [b'1234', gzip.compress(b'x'), self.packed()[:-5], gzip.compress(b'\xff'*20)]:
            with self.assertRaises(ValueError):
                tr.decode(self.row, self.base, damaged)

