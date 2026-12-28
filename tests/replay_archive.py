"""Read-only validation of an existing campaign's transient caches and GPU measurements."""
import csv
import math
import re
import struct
from pathlib import Path
import numpy as np
from app import gpu_archive as archive, transient
from app.store import ROOT

OUTPUT = ROOT / 'work' / 'temporal'
DOCS = ROOT / 'docs' / 'v2'


def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def save(name, rows):
    with (DOCS / name).open('w', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def check(row):
    run = row['run']
    case = archive.published(run)
    base, raw = archive.read(case, True, existing=True)
    m, body = transient.read(case, base)
    log = (OUTPUT / (run + '.solve')).read_text(encoding='utf8', errors='replace')
    steps = len(re.findall(r'^Time = ', log, re.M))
    mean = [float(x) for x in re.findall(r'Courant Number mean: (\S+)', log)]
    max_co = [float(x) for x in re.findall(r'Courant Number mean: \S+ max: (\S+)', log)]
    continuity = [abs(float(x)) for x in re.findall(r'continuity errors : sum local = \S+, global = ([^,]+)', log)]
    assert max(max_co) == m['maxCo'] <= 8 and len(continuity) >= steps
    assert math.isclose(steps * m['dt'], m['times'][-1]) and '\nEnd\n' in log
    field = np.frombuffer(raw, '<f4').reshape(-1, 6)
    offset = 4 + struct.unpack_from('<I', body)[0]
    delta = np.frombuffer(body, '<f2', offset=offset).reshape(len(m['times'])-1, len(field), 3)
    assert np.isfinite(delta).all() and not delta[:, field[:, 3] < .5].any()
    assert all(np.any(d) for d in delta)
    assert np.allclose(np.diff(m['times']), .0015, atol=1e-9)
    assert abs(base['speed'] * 3.6 - float(row['kmh'])) < .01
    return dict(run=run, vehicle=row['vehicle'], kmh=row['kmh'], cells=m['cells'], steps=steps,
                step_ms=m['dt']*1000, frames=len(m['times']), duration_ms=round(m['times'][-1]*1000, 3),
                peak_mean_Co=max(mean), peak_Co=max(max_co), peak_abs_global_continuity=max(continuity),
                cache_bytes=transient.path(case, base).stat().st_size, initial_quality=row['quality'])


def verify():
    runs = read(DOCS / 'gpu-post.csv')
    results = [check(r) for r in runs]
    velocity = OUTPUT / 'velocity.csv'
    traces = read(velocity) if velocity.is_file() else sum(
        (read(OUTPUT / (x + '-velocity.csv')) for x in ('pairs', 'fast', 'slow')), [])
    assert len(traces) == 2 * len(results)
    assert {(x['run'], x['source']) for x in traces} == {(r['run'], k) for r in results for k in ('gpu', 'replay')}
    for x in traces:
        assert all(int(x[k]) == 0 for k in ('errors', 'maskErrors', 'rewind', 'restore'))
        assert float(x['worst']) < .0001
        assert all(float(x[k]) > 0 for k in ('wake_rms_mps', 'curl_rms_per_s', 'entered', 'exited'))
    pairs = read(OUTPUT / 'pairs.csv')
    assert all(float(r['skew_ms']) == 0 and float(r['camera_delta']) < 1e-4 for r in pairs)
    assert len(pairs) == 4 * len({r['variant'] for r in pairs})
    save('transient-cases.csv', results)
    save('transient-velocity.csv', traces)
    save('transient-pairs.csv', pairs)
    save('transient-wake.csv', read(OUTPUT / 'evolution.csv'))
    print(len(results), 'cases,', len(pairs), 'pairs,', sum(int(x['checked']) for x in traces), 'components')
    print('total MiB', sum(row['cache_bytes'] for row in results)/1024**2)
    for name in ('peak_mean_Co', 'peak_Co', 'peak_abs_global_continuity', 'cells'):
        print(name, min(row[name] for row in results), max(row[name] for row in results))
    for source in ('gpu', 'replay'):
        vals = [float(row['wake_rms_mps']) for row in traces if row['source'] == source]
        print(source, min(vals), max(vals))


if __name__ == '__main__':
    verify()
