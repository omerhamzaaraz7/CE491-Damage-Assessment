import os, io, hashlib
from pathlib import Path
from xml.sax.saxutils import escape
import streamlit as st
from engine import Engine, building_scenario
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
st.set_page_config(page_title='CE491 | Hasar analizi',layout='wide')
st.title('CE491 | Deprem sonrası hasar analizi')
st.caption('V2.0 • Kategori 1 betonarme • Deneysel ön değerlendirme')
st.warning('Resmî hasar tespiti veya binaya giriş izni değildir. Görüntüde tespit olmaması güvenli yapı anlamına gelmez.')
root='models-v1'
st.sidebar.caption('Bulut sürümü • CPU • Görüntüler analiz için 1280 piksele ölçeklenir.')
@st.cache_resource
def load(root):
    engine=Engine()
    if engine.errors: raise RuntimeError('; '.join(engine.errors))
    return engine
files=st.file_uploader('Fotoğraflar',type=['jpg','jpeg','png','webp'],accept_multiple_files=True)
key=tuple((f.name,hashlib.sha256(f.getvalue()).hexdigest()) for f in files)
if len(files)>6:
    st.warning('Bellek sınırı nedeniyle bir seferde en fazla 6 fotoğraf yükleyin.'); st.stop()
if st.button('Analizi başlat',disabled=not files,type='primary'):
    st.session_state.pop('results',None)
    try:
        with st.spinner('Modeller yükleniyor…'): engine=load(root)
    except Exception as e:
        st.error(f'Modeller yüklenemedi: {e}'); st.stop()
    results=[]
    for f in files:
        try:
            with st.spinner(f'{f.name} analiz ediliyor…'): results.append((f.name,engine.analyze(f.getvalue())))
        except Exception as e: st.error(f'{f.name}: {e}')
    st.session_state['results']=(root,key,results,engine.meta)
saved=st.session_state.get('results')
if not saved or saved[:2]!=(root,key): st.stop()
results=saved[2]; meta=saved[3]
if not results: st.stop()
labels={'crack':'Çatlak','concrete':'Beton / diğer','rebar':'Donatı','Multiscale':'Bölgesel analiz','YOLO':'Hasar türü','Orijinal':'Orijinal'}
for i,(name,r) in enumerate(results):
    with st.expander(f'{name} | Tahmin: {r["prediction"]} | Öncelik: {r["priority"]}',expanded=i==0):
        a,b,c=st.columns(3); a.metric('Model tahmini',r['prediction']); b.metric('Ön derece',r['grade']); c.metric('Süre',f'{r["seconds"]:.2f} sn')
        st.caption(f'Tam görüntü sınıflandırıcı skoru: {r["confidence"] if r["confidence"] is not None else "yok"}; nihai tahminin güven olasılığı değildir.')
        for col,(k,img) in zip(st.columns(3),list(r['images'].items())[:3]): col.image(img,caption=labels[k],use_container_width=True)
        for col,(k,img) in zip(st.columns(3),list(r['images'].items())[3:]): col.image(img,caption=labels[k],use_container_width=True)
        st.write('YOLO adayları:',r['findings']); st.dataframe(r['evidence']); st.caption(r['reason'])
        if r['errors']: st.error('; '.join(r['errors']))
st.subheader('Yapı hasarı ön değerlendirmesi')
st.caption('Yalnızca aynı yapının fotoğrafları. Fotoğraf sayısı eleman sayısı değildir. Eleman kimliği, kat ve tür bilgisi olmadan yapı derecesi hesaplanmaz.')
category=st.checkbox('Yapının Kategori 1 betonarme olduğu doğrulandı')
ex=st.selectbox('Dış inceleme sonucu',['Bilinmiyor','clear','Yıkık','Acil Yıktırılacak','Ağır Hasar'],format_func=lambda x:'Dış tehlike bulgusu yok (gözlem)' if x=='clear' else x)
complete=st.checkbox('İncelenen katların taşıyıcı eleman envanteri eksiksiz ve fotoğraflar aynı yapıya ait')
permit=st.selectbox('2011 sonrası ruhsat ve 4708 kapsamı birlikte sağlanıyor mu?',['Bilinmiyor','Evet','Hayır'])
non=st.selectbox('Taşıyıcı olmayan deprem hasarı',['Bilinmiyor','Var','Yok'])
elements=[]; seen={}; conflict=False
for i,(name,r) in enumerate(results):
    with st.expander(f'Eleman bilgisi — {name}'):
        c1,c2,c3=st.columns(3); eid=c1.text_input('Eleman kimliği',key=f'id{i}'); floor=c2.text_input('Kat',key=f'floor{i}'); typ=c3.selectbox('Eleman türü',['Bilinmiyor','vertical','horizontal','stair'],key=f'type{i}',format_func=lambda x:{'vertical':'Kolon/perde','horizontal':'Kiriş/döşeme','stair':'Merdiven'}.get(x,x))
        e=dict(id=eid,floor=floor or None,type=typ,grade=r['grade']); k=(floor,eid)
        if eid and floor and k in seen:
            if seen[k]!=e: conflict=True
        else: seen[k]=e; elements.append(e)
scenario=building_scenario(elements,category=1 if category else None,exterior=None if ex=='Bilinmiyor' else ex,complete=complete and not conflict and len(results)==len(files),nonstructural={'Var':True,'Yok':False}.get(non),post2011_4708={'Evet':True,'Hayır':False}.get(permit))
st.info(f"Ön değerlendirme: {scenario['scenario']} — {scenario['reason']}")
with st.expander('Model sürümleri ve dosya özetleri'): st.json(meta)
def pdf():
    buf=io.BytesIO(); font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'; pdfmetrics.registerFont(TTFont('CE491',font)); styles=getSampleStyleSheet()
    for s in styles.byName.values(): s.fontName='CE491'
    def para(t,style='BodyText'): return Paragraph(escape(str(t)),styles[style])
    story=[para('CE491 — Hasar analizi / V2.0','Title'),para('Deneysel ön değerlendirme. Resmî hasar tespiti veya giriş izni değildir.'),para('Yapı: '+scenario['scenario']),para(scenario['reason']),Spacer(1,12)]
    for name,r in results:
        story.extend([PageBreak(),para(name,'Heading2'),para(f"Tahmin: {r['prediction']} | Ön derece: {r['grade']} | Öncelik: {r['priority']} | {r['seconds']:.2f} sn"),para(r['reason']),para(str(r['findings'])),para('; '.join(r['errors']))])
        for k,img in r['images'].items():
            b=io.BytesIO(); img.thumbnail((1000,1000)) if False else None; img.save(b,format='JPEG',quality=85); b.seek(0); scale=min(450/img.width,200/img.height); story.extend([para(labels[k]),PDFImage(b,width=img.width*scale,height=img.height*scale),Spacer(1,8)])
    SimpleDocTemplate(buf,pagesize=A4).build(story); return buf.getvalue()
try: st.download_button('PDF raporunu indir',pdf(),'CE491_Analiz.pdf','application/pdf')
except Exception as e: st.error(f'PDF oluşturulamadı: {e}')
