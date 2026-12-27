"""Verified, disposable time-resolved velocity cache. HTTP never runs a solver."""
import gzip
import hashlib
import io
import json
import math
import struct
import zlib
from app.store import ROOT, digest

REPLAY = ROOT / 'work' / 'transient-flow'
FORMAT = 'xa-pimple-u1'
LIMIT = 128 * 1024**2


def path(row, base):
    key = digest([FORMAT, row['run_id'], row['manifest'], base['field_sha']])
    return REPLAY / (key + '.u.gz')


def decode(row, base, packed):
    """Check identity and dimensions before serving or publishing any sequence."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
            raw = stream.read(LIMIT + 1)
        if not 4 <= len(raw) <= LIMIT:
            raise ValueError('瞬态文件长度异常')
        n = struct.unpack_from('<I', raw)[0]
        if not 1 <= n <= 8192:
            raise ValueError('瞬态元数据损坏')
        m = json.loads(raw[4:4+n])
        times = m['times']
        if (not isinstance(times, list) or not 2 <= len(times) <= 65
            or times[0] != 0 or not all(math.isfinite(t) for t in times)
            or any(b <= a for a, b in zip(times, times[1:]))
            or not math.isfinite(m['dt']) or m['dt'] <= 0
            or not math.isfinite(m['maxCo']) or m['maxCo'] < 0):
            raise ValueError('瞬态序列时间或质量信息无效')
        if (m['format'] != FORMAT or m['run'] != row['run_id'] or m['base'] != base['field_sha']
            or m['manifest'] != row['manifest'] or m['dims'] != list(base['dims'])
            or m['bounds'] != base['bounds'] or len(raw)-4-n != 6*math.prod(base['dims'])*(len(times)-1)
            or hashlib.sha256(memoryview(raw)[4+n:]).hexdigest() != m['sha256']):
            raise ValueError('瞬态序列与算例、网格或数据校验值不匹配')
    except (EOFError, OSError, TypeError, KeyError, OverflowError, zlib.error, json.JSONDecodeError) as e:
        raise ValueError('瞬态序列损坏，请切回稳态或 GPU 近似') from e
    return m, raw


def read(row, base, *, compressed=False):
    p = path(row, base)
    if not p.is_file():
        raise ValueError('本算例没有瞬态序列，请切回稳态或 GPU 近似')
    with p.open('rb') as stream:
        packed = stream.read(LIMIT + 1)
    if len(packed) > LIMIT:
        raise ValueError('瞬态文件超出大小限制')
    m, raw = decode(row, base, packed)
    # Reuse the same compressed bytes that passed verification.
    return m, packed if compressed else raw
