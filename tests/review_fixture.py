"""Generate a standalone replay example with locally captured Cp views. No persistence."""
from unittest.mock import patch
from app import projects,objects
from app.spec import ROOT,decode,digest

def main():
    path=ROOT/'work/p131415'
    pictures=decode(path/'fixture-images.json')
    study=projects.review(dict(example=True,mode='previous'))
    data=dict(study,name='尾翼与前风刃 · 双车逐级复盘',version=1,unavailable=projects.evidence_issues(study['runs']),
              notes='离线示例，未写入项目库。两车只有 108 km/h 同时具备三套方案。Cayman S 加装前风刃后前轴仍有净升力，风阻增量在两个步段方向相反。GR86 的尾翼参照未通过后轴载荷稳定性检查。')
    assert not data['unavailable'] and data['comparable']==len(pictures)
    for fmt in ('json','csv'):(path/('review.'+fmt)).write_bytes(projects.export(data,fmt))
    cache={}
    def memory(content,kind,name):
        assert kind=='engineering_capture'
        aid='file-'+digest([name,len(cache)])[:32]
        cache[aid]=content
        return aid
    with patch.object(objects,'register',side_effect=memory),patch.object(objects,'info',return_value=('','','engineering_capture',0)),patch.object(objects,'read',side_effect=cache.__getitem__):
        data['selection']['view']['pairs']={key:dict(label='壁面 Cp · −1.5 至 +1',images=[projects.capture(i)['artifact_id'] for i in pair]) for key,pair in pictures.items()}
        projects.check_images(data['selection'],data['rows'])
        html=projects.export(data,'html')
        assert html.count(b'data:image/png;base64,')==2*data['comparable']
        (path/'review.html').write_bytes(html)
        print('Standalone report',len(html),'bytes',len(cache),'frames')
if __name__=='__main__':main()
