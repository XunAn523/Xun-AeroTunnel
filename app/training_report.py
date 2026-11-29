"""Inspect an ongoing batch or verify and export its latest numerical snapshot without running CFD."""
from app.campaign import *
import argparse

def validate(data,version):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        manifest=json.loads(z.read('manifest.json'))
        lines=z.read('dataset.csv')
        if manifest['version']!=version or hashlib.sha256(lines).hexdigest()!=manifest['csv_sha256']:
            raise ValueError('Snapshot mismatch')
        rows=list(csv.DictReader(io.StringIO(lines.decode('utf-8-sig'))))
        if [r['tag'] for r in rows]!=[r['tag'] for r in manifest['rows']]:raise ValueError('Manifest out of order')
        if any(r['engineering_release']!='False' for r in rows):raise ValueError('Unexpected release')
        from app.surrogate import eligible,train
        if not all(eligible(r,manifest['profile']) for r in manifest['rows']):raise ValueError('Ineligible record')
        reproduced=train(manifest['rows'])
        if digest(reproduced)!=digest(manifest['models']):raise ValueError('Model verification failed')
        return manifest

def snapshot():
    b=get(KIND,ACTIVE)
    if not b.get('artifact'):raise ValueError('No dataset yet')
    data=export(b['version']);m=validate(data,b['version'])
    rows=[(r['tag'],r['vehicle_id'],r['source'],r['stage'],r.get('error') or ','.join(r.get('quality',{}).get('reasons',[]))) for r in b['items']]
    return b,data,m,rows

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--export',action='store_true',help='Write a versioned ZIP and an audit CSV to work/p6')
    ap.add_argument('--evidence',action='store_true',help='Also verify all admitted evidence archives')
    args=ap.parse_args()
    b,data,m,rows=snapshot()
    print(b['id'],b['state'],b['version'],len(m['rows']),'accepted of',len(rows))
    for model in m['models'].values():
        print(model['name'],model['axes'],'groups',model['groups'],'MAE',model['mae'],'approved',model['approved'])
    if args.evidence:
        for r in m['rows']:
            with zipfile.ZipFile(io.BytesIO(objects.read(r['evidence']))) as z:
                if z.testzip() or json.loads(z.read('quality.json'))!=r['quality']:
                    raise ValueError('Evidence mismatch '+r['tag'])
                cond=json.loads(z.read('condition.json'))
                if (r['kmh10'],r['parts'],r['mesh'])!=(cond['kmh10'],cond['parts'],cond['mesh_version']):
                    raise ValueError('Inputs mismatch '+r['tag'])
        print('Evidence verified',len(m['rows']))
    if args.export:
        folder=ROOT/'work/p6'
        folder.mkdir(exist_ok=True,parents=True)
        name='p6-'+b['version']
        publish(folder/(name+'.zip'),data)
        buf=io.StringIO(newline='')
        w=csv.writer(buf);w.writerow(('tag','vehicle','source','stage','issue'))
        for row in rows:
            w.writerow(["'"+s if isinstance(s,str) and s.startswith(('=','-','+','@')) else s for s in row])
        publish(folder/(name+'-status.csv'),buf.getvalue().encode('utf-8-sig'))
        print(folder/(name+'.zip'))

if __name__=='__main__':main()
