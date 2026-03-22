"""Offline integrity and consistency checks. Does not assess CFD convergence."""
import base64
import csv
import hashlib
import json
import math
import re
import statistics
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'results'


def require(condition, why):
    if not condition:
        raise ValueError(why)


def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.seen = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ('src', 'href') and value and not urlsplit(value).scheme:
                path = urlsplit(value).path
                require((BASE / path).is_file(), 'Broken link ' + path)
                self.seen.add(path)


def verify(tag, checksum, obj_digest, links):
    out = BASE / tag
    for name in ('Cayman.html', 'pressure.png', 'velocity.png', 'iterations.csv', 'summary.json', 'case.zip'):
        require(f'{tag}/{name}' in links, f'{tag} missing link to {name}')
    summary = json.loads((out / 'summary.json').read_text())
    require(summary['case'] == tag and summary['source_sha256'] == obj_digest, 'Wrong source')
    require(summary['scope'] == 'pilot_only' and not summary['engineering_release'], 'Check status')
    require(summary['checkMesh_fv'] and not summary['checkMesh_allGeometry'], 'Check mesh logs')
    path = out / 'case.zip'
    require(digest(path) == checksum, 'Archive hash differs')
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, 'Bad CRC')
        for name in ('Cayman.foam','PILOT_ONLY.txt','constant/polyMesh/faces','system/controlDict',
                     '0/U','0/p','500/U','500/p','500/k','500/omega','500/yPlus','500/phi'):
            z.getinfo('cayman/' + name)
        geo = json.loads(z.read('cayman/geometry.json'))
        require(geo['source_sha256'] == obj_digest, 'Wrong OBJ in archive')
        for patch, expected in geo['stl_sha256'].items():
            stl = z.read(f'cayman/constant/triSurface/{patch}.stl')
            require(hashlib.sha256(stl).hexdigest() == expected, 'STL differs ' + patch)
        for name in ['log.quality','log.extended','log.simpleFoam','log.export']:
            require(z.read('cayman/' + name) == (out/'logs'/name).read_bytes(), name)
        log = z.read('cayman/log.simpleFoam')
        require(b'Time = 500' in log and re.search(rb'^End\s*$',log,re.M), 'Solver incomplete')
        coeff = z.read('cayman/postProcessing/car/0/coefficient.dat').decode().splitlines()
        raw = [line.split() for line in coeff if line.strip() and not line.startswith('#')]
    with (out/'iterations.csv').open(encoding='utf-8-sig',newline='') as csvfile:
        rows = [{key:float(value) for key,value in r.items()} for r in csv.DictReader(csvfile)]
    require(len(rows) == len(raw) == 500, 'Iteration count')
    for i, (r, c) in enumerate(zip(rows,raw),1):
        require(all(map(math.isfinite,r.values())), 'Nonfinite values')
        require(r['Time'] == float(c[0]) == i, 'Iteration index')
        require(r['Cd'] == float(c[1]) and r['Cl'] == float(c[4]), 'Archive coefficients')
        require(abs(r['front_down_N']+r['rear_down_N']+r['lift_N']) < 1e-6, 'Axle balance')
    for field, stat in summary['stats'].items():
        actual = statistics.fmean(r[field] for r in rows[-100:])
        require(abs(actual-stat['mean']) < 1e-8, 'Mean differs ' + field)
    html = (out/'Cayman.html').read_text(encoding='utf8')
    embed = html.rsplit('Plotly.newPlot(',1)[1].split(',',1)[1].lstrip()
    data, _ = json.JSONDecoder().raw_decode(embed)
    surface, tracks = data
    require(surface['type']=='mesh3d' and len(surface['i'])>1000, '3D mesh')
    require(len(surface['intensity'])==len(surface['x']) and all(map(math.isfinite,surface['intensity'])), 'Pressure field')
    require(tracks['type']=='scatter3d' and len(tracks['x'])>100, 'Streamlines')
    require(base64.b64encode((out/'velocity.png').read_bytes()).decode() in html, 'Embedded PNG')
    print(f"{tag} OK | 500 rows | {len(surface['i'])} triangles | {tracks['x'].count(None)} tracks | pilot only")
    return geo['stl_sha256']


if __name__ == '__main__':
    links = Links()
    links.feed((BASE/'index.html').read_text(encoding='utf8'))
    obj = digest(ROOT / 'model/Porsche_Cayman_S_2011/Porsche_Cayman_S_2011.obj')
    archives = json.loads((ROOT/'archives.json').read_text())
    meshes = [verify(tag, value, obj, links.seen) for tag, value in archives.items()]
    require(len(meshes)==2 and meshes[0]==meshes[1], 'Compare identical surfaces only')
    print('Matched car surfaces and checked', len(links.seen), 'local links')
