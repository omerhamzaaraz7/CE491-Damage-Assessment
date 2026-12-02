import io, datetime
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
NAVY='#10243a'; TEAL='#087f8c'; PALE='#edf3f7'; INK='#24364b'
def make_report(results, rows, s, info, labels):
    for n,f in [('CE','DejaVuSans.ttf'),('CEB','DejaVuSans-Bold.ttf')]: pdfmetrics.registerFont(TTFont(n,'/usr/share/fonts/truetype/dejavu/'+f))
    def p(t,size=10,bold=False,color=INK): return Paragraph(escape(str(t)),ParagraphStyle('x',fontName='CEB' if bold else 'CE',fontSize=size,leading=size*1.4,textColor=colors.HexColor(color),spaceAfter=5))
    def table(data,widths):
        t=Table([[p(v,9,i==0,'#ffffff' if i==0 else INK) for v in row] for i,row in enumerate(data)],colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(NAVY)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor(PALE)]),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7)])); return t
    def heading(t): return p(t,16,True,TEAL)
    def page(c,d):
        w,h=A4;c.setFillColor(colors.HexColor(NAVY));c.rect(0,h-43,w,43,fill=1,stroke=0);c.setFillColor(colors.white);c.setFont('CEB',10);c.drawString(38,h-26,'CE491  /  YAPISAL HASAR ANALİZİ');c.setFillColor(colors.HexColor(INK));c.setFont('CE',8);c.drawString(38,24,'Araştırma amaçlı ön değerlendirme • Resmî karar veya giriş izni değildir.');c.drawRightString(w-38,24,str(d.page))
    story=[Spacer(1,25),p('GEBZE TEKNİK ÜNİVERSİTESİ  /  CE491',11,True,TEAL),p('Deprem Sonrası Yapısal Hasar\nTeknik Analiz Raporu',25,True,NAVY),p('V2.9.6  |  Kategori 1 betonarme  |  '+datetime.date.today().isoformat()),Spacer(1,20),heading('01 / Yapı hasar sınıfı tahmini'),p(s['scenario'],24,True,NAVY),p(s['reason']),p('Tahmin, incelenen verilerle sınırlıdır; resmî hasar tespiti değildir.',10,True),Spacer(1,12),table([['Yapı bilgisi','Bildirilen değer']]+[[k,v] for k,v in info.items()],[200,310]),Spacer(1,12),heading('İnceleme kapsamı'),p(f"{len(results)} fotoğraf / {s['n']} kimlikli eleman / Kritik gözlenen kat: {s['critical']}"),p('; '.join(s['missing']) or 'Bildirilen bilgilerde eksik saptanmadı.'),PageBreak(),heading('02 / Kat bazlı değerlendirme'),table([['Kat','O','A','B','C','D','?','Düşey C','Düşey D']]+[[f['floor']]+[f['counts'].get(k,0) for k in 'OABCD?']+[f['vc'],f['vd']] for f in s['stats']],[100,45,45,45,45,45,45,70,70]),Spacer(1,15),heading('Eleman hasar dağılımı')]
    palette=['#15803d','#65a30d','#ca8a04','#ea580c','#b91c1c','#64748b']
    for k,col in zip('OABCD?',palette):
        n=s['counts'].get(k,0); t=Table([[p(k,10,True),p(str(n)), '']],colWidths=[30,35,445]); t.setStyle(TableStyle([('BACKGROUND',(2,0),(2,0),colors.HexColor(col))] if n else []));
        from reportlab.graphics.shapes import Drawing,Rect,String
        d=Drawing(510,25);d.add(String(0,8,k,fontName='CEB',fontSize=10));d.add(Rect(30,5,430,12,fillColor=colors.HexColor(PALE),strokeColor=None));d.add(Rect(30,5,430*n/max(1,s['n']),12,fillColor=colors.HexColor(col),strokeColor=None));d.add(String(470,8,str(n),fontName='CE',fontSize=10));story.append(d)
    story.extend([Spacer(1,15),heading('Karar dayanağı ve sınırlamalar'),p('Afet Sonrası Hasar Tespiti Yönetmeliği, EK-1, Şekil 2.8 (PDF s. 9–10). Aynı elemanın farklı fotoğrafları tek kimlikte birleştirilir; en ağır tahmin kullanılır. Model skorları fiziksel ölçüm veya doğrulanmış olasılık değildir. Eksik inceleme daha ağır hasarı dışlamaz. Ölçeksiz görüntüden mm cinsinden çatlak genişliği doğrulanamaz.')])
    for i,((name,r),e) in enumerate(zip(results,rows),1):
        story.extend([PageBreak(),heading(f'03 / Eleman dosyası {i:02d}'),p(name,13,True),p(f"Kimlik: {e['id']} | Kat: {e['floor']} | Tür: {e['type']}"),p(f"Tahmin: {r['prediction']} | Ön derece: {r['grade']} | Süre: {r['seconds']:.2f} sn",11,True),p(r['reason'])])
        cells=[]
        for k,img in r['images'].items():
            b=io.BytesIO();img.convert('RGB').save(b,format='JPEG',quality=85);b.seek(0);scale=min(240/img.width,125/img.height);cells.append([p(labels.get(k,k),9,True),Image(b,width=img.width*scale,height=img.height*scale)])
        if len(cells)%2: cells.append('')
        story.append(Table([cells[j:j+2] for j in range(0,len(cells),2)],colWidths=[255,255],style=[('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.extend([p('Donatı: mavi = ortak aday, turkuaz = ROI adayı, turuncu = maskesiz kutu, gri = bağımsız aday. Kesin doğrulama değildir.',8),heading('Model bulguları'),table([['Hasar türü','Model skoru']]+[[k,f'{v:.3f}'] for k,v in r['findings']] or [],[360,150]),p('; '.join(r['errors']))])
    buf=io.BytesIO();SimpleDocTemplate(buf,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=60,bottomMargin=45).build(story,onFirstPage=page,onLaterPages=page);return buf.getvalue()
