import os, io, hashlib
from pathlib import Path
from xml.sax.saxutils import escape
import streamlit as st
from engine import Engine, building_scenario, ENGINE_VERSION
from scenario_preview import preview
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
st.set_page_config(page_title='CE491 | Structural Assessment',page_icon='🏗️',layout='wide')
st.markdown("""<style>
.block-container{max-width:1250px;padding-top:2rem;padding-bottom:3rem}
.ce-hero{background:linear-gradient(120deg,#10243a,#214b68);color:white;padding:42px;border-radius:18px;margin-bottom:18px}
.ce-hero h1{color:white;font-size:2rem;margin:8px 0}.ce-hero p{color:#dbeafe;margin:0}
.ce-kicker{font-size:.75rem;letter-spacing:.15em;font-weight:700;color:#9ed9ef}
[data-testid="stSidebar"]{border-right:1px solid #64748b44}
[data-testid="stMetric"]{border:1px solid #dbe3eb;border-radius:12px;padding:18px}
.stButton button,.stDownloadButton button{border-radius:9px;font-weight:600}
[data-testid="stExpander"]{border-radius:12px}
[data-testid="stFileUploaderDropzone"]{border:1px dashed #64748b;border-radius:12px}
</style><div class="ce-hero"><div class="ce-kicker">GEBZE TEKNİK ÜNİVERSİTESİ · CE491 / V2.5.1</div><h1>Yapısal Hasar Analiz Platformu</h1><p>Görüntü tabanlı eleman analizi ve betonarme yapı ön değerlendirmesi</p></div>""",unsafe_allow_html=True)
a,b,c=st.columns(3)
a.metric('01 · Görüntü','Çoklu analiz'); b.metric('02 · Eleman','O–D'); c.metric('03 · Yapı','Kategori 1')
st.warning('Araştırma amaçlı ön değerlendirme. Resmî hasar tespiti veya binaya giriş izni değildir. Tespit bulunmaması güvenlik göstergesi değildir.')
with st.sidebar:
    st.header('CE491 | Analiz merkezi')
    st.caption('V2.5.1 • Betonarme yapılar • CPU')
    st.markdown('**İş akışı**  \n01 Fotoğraf yükleme  \n02 Görüntü analizi  \n03 Yapı bilgileri  \n04 PDF raporu')
    st.divider()
    st.markdown('**Hasar haritası renkleri**  \n🟡 Çatlak  \n🔴 Beton / diğer  \n🔵 Donatı  \n🟠 Bölgesel analiz / YOLO')
    st.caption('Renkler model adaylarını gösterir; doğrulanmış fiziksel ölçüm değildir.')
st.header('01 / Görüntü yükleme')
st.caption('Aynı yapıya ait, net ve farklı elemanları gösteren fotoğraflar seçin. En fazla 6 fotoğraf; analiz çözünürlüğü 1280 piksel.')
root='models-v1:ui-2.5.1:engine-'+ENGINE_VERSION
if ENGINE_VERSION != '2.5.1':
    st.error('Engine sürümü uyumsuz. app.py ve engine.py birlikte güncellenmeli.'); st.stop()
st.caption('Arayüz 2.5.1 | Motor '+ENGINE_VERSION)

@st.cache_resource
def load(root):
    engine=Engine()
    if engine.errors: raise RuntimeError('; '.join(engine.errors))
    return engine
files=st.file_uploader('Fotoğraflar',type=['jpg','jpeg','png','webp'],accept_multiple_files=True)
key=tuple((f.name,hashlib.sha256(f.getvalue()).hexdigest()) for f in files)
if len(files)>6:
    st.warning('Bellek sınırı nedeniyle bir seferde en fazla 6 fotoğraf yükleyin.'); st.stop()
if files: st.caption(f'{len(files)} fotoğraf seçildi')
if st.button('Analizi başlat',disabled=not files,type='primary'):
    st.session_state.pop('results',None)
    try:
        with st.spinner('Modeller yükleniyor…'): engine=load(root)
    except Exception as e:
        st.error(f'Modeller yüklenemedi: {e}'); st.stop()
    results=[]
    progress=st.progress(0,text="Görüntüler işleniyor")
    for idx,f in enumerate(files):
        try:
            with st.spinner(f'{f.name} analiz ediliyor…'): results.append((f.name,engine.analyze(f.getvalue())))
        except Exception as e:
            st.error(f'{f.name}: {e}')
            with st.expander('Teknik hata ayrıntısı', expanded=True):
                st.exception(e)
        progress.progress((idx+1)/len(files),text=f'{idx+1}/{len(files)} fotoğraf işlendi')
    st.session_state['results']=(root,key,results,engine.meta)
saved=st.session_state.get('results')
if not saved or saved[:2]!=(root,key): st.stop()
results=saved[2]; meta=saved[3]
if not results: st.stop()
st.header('02 / Eleman analiz sonuçları')
a,b,c=st.columns(3)
a.metric('İşlenen fotoğraf',f'{len(results)}/{len(files)}'); b.metric('Belirsiz ön derece',sum(r['grade']=='undetermined' for _,r in results)); c.metric('Toplam çıkarım',f'{sum(r["seconds"] for _,r in results):.2f} sn')
labels={'crack':'Çatlak','concrete':'Beton / diğer','rebar':'V2.5.1 | Birleşik donatı haritası','Multiscale':'Bölgesel analiz','YOLO':'Hasar türü','Orijinal':'Orijinal'}
for i,(name,r) in enumerate(results):
    with st.expander(f'{name} | Tahmin: {r["prediction"]} | Öncelik: {r["priority"]}',expanded=i==0):
        a,b,c=st.columns(3); a.metric('Model tahmini',r['prediction']); b.metric('Ön derece',r['grade']); c.metric('Süre',f'{r["seconds"]:.2f} sn')
        st.caption(f'Tam görüntü sınıflandırıcı skoru: {r["confidence"] if r["confidence"] is not None else "yok"}; nihai tahminin güven olasılığı değildir.')
        for col,(k,img) in zip(st.columns(3),list(r['images'].items())[:3]): col.image(img,caption=labels[k],use_container_width=True)
        for col,(k,img) in zip(st.columns(3),list(r['images'].items())[3:]): col.image(img,caption=labels[k],use_container_width=True)
        st.caption('Donatı haritası: mavi = YOLO ile örtüşen segmentasyon; turkuaz = bağımsız segmentasyon adayı; turuncu kutu = YOLO adayı. Örtüşme doğrulama değildir.')
        with st.expander('Teknik donatı tanısı'): st.json(r['rebar_alignment'])
        if not r['rebar_alignment']['overlap_px'] and r['rebar_alignment']['independent_px']: st.info('YOLO ile örtüşme yok; bağımsız donatı adayları turkuaz gösteriliyor.')
        elif not r['rebar_alignment']['overlap_px']: st.info('Donatı segmentasyon maskesi bulunamadı; varsa YOLO kutuları yalnızca adaydır.')
        st.markdown('**Hasar bulguları**')
        st.dataframe([{'Hasar türü':k,'Model skoru':round(v,3)} for k,v in r['findings']],use_container_width=True)
        with st.expander('Model kanıtları ve karar gerekçesi'):
            st.dataframe(r['evidence']); st.caption(r['reason'])
        if r['errors']: st.error('; '.join(r['errors']))
st.header('03 / Yapı hasarı ön değerlendirmesi')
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
conditional=preview(results,elements,category,ex,complete and not conflict and len(results)==len(files),permit,non)
c1,c2=st.columns(2)
c1.metric('Kurallı ön değerlendirme',scenario['scenario'])
c2.metric('Görüntüye dayalı koşullu senaryo',conditional['title'])
st.caption(conditional['detail'])
if conditional['missing']:
    st.markdown('**Tamamlanması gereken bilgiler**')
    for item in conditional['missing']: st.write('• '+item)
if conflict: st.warning('Aynı eleman için çelişkili kayıtlar var.')
st.caption('Koşullu senaryo, bina hasar derecesi veya güvenlik kararı değildir.')
with st.expander('Model sürümleri ve dosya özetleri'): st.json(meta)
def pdf():
    buf=io.BytesIO(); font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'; pdfmetrics.registerFont(TTFont('CE491',font)); styles=getSampleStyleSheet()
    for s in styles.byName.values(): s.fontName='CE491'
    def para(t,style='BodyText'): return Paragraph(escape(str(t)),styles[style])
    story=[para('CE491 — Hasar analizi / V2.5.1','Title'),para('Deneysel ön değerlendirme. Resmî hasar tespiti veya giriş izni değildir.'),para('Yapı: '+scenario['scenario']),para(scenario['reason']),para('Koşullu senaryo: '+conditional['title']),para(conditional['detail']),para('Eksikler: '+ '; '.join(conditional['missing'])),Spacer(1,12)]
    for name,r in results:
        story.extend([PageBreak(),para(name,'Heading2'),para(f"Tahmin: {r['prediction']} | Ön derece: {r['grade']} | Öncelik: {r['priority']} | {r['seconds']:.2f} sn"),para(r['reason']),para(str(r['findings'])),para('Donatı: mavi YOLO bölgesindeki segmentasyon, turuncu YOLO kutusu. Bölge dışı maskeler gösterilmez. Örtüşme doğrulama değildir.'),para('; '.join(r['errors']))])
        for k,img in r['images'].items():
            b=io.BytesIO(); img.thumbnail((1000,1000)) if False else None; img.save(b,format='JPEG',quality=85); b.seek(0); scale=min(450/img.width,200/img.height); story.extend([para(labels[k]),PDFImage(b,width=img.width*scale,height=img.height*scale),Spacer(1,8)])
    SimpleDocTemplate(buf,pagesize=A4).build(story); return buf.getvalue()
st.header('04 / Analiz raporu')
if st.button('PDF raporunu hazırla'):
    try: st.download_button('PDF raporunu indir',pdf(),'CE491_Analiz.pdf','application/pdf')
    except Exception as e: st.error(f'PDF oluşturulamadı: {e}')
