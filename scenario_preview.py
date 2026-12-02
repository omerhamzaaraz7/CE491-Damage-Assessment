def preview(results,elements,category,ex,complete,permit,non):
    missing=[]
    if not category: missing.append('Kategori 1 betonarme kapsamının doğrulanması')
    if ex=='Bilinmiyor': missing.append('Dış inceleme bilgisi')
    if not complete: missing.append('Aynı yapıya ait eksiksiz eleman envanteri')
    if any(not e.get('id') or not e.get('floor') or e.get('type') not in ('vertical','horizontal','stair') for e in elements): missing.append('Eleman kimliği, kat ve türü')
    if any(r.get('grade')=='undetermined' or r.get('errors') for _,r in results): missing.append('Belirsiz veya hatalı eleman analizleri')
    if permit=='Bilinmiyor': missing.append('Gerekirse 2011 ruhsat / 4708 kapsamı')
    if non=='Bilinmiyor': missing.append('Taşıyıcı olmayan deprem hasarı bilgisi')
    preds={r.get('prediction') for _,r in results if not r.get('errors')}
    if 'D' in preds: title='Ağır hasar olasılığı'; detail='D tahmini doğrulanır ve düşey elemanda bulunursa, Kategori 1 ağır hasar koşulu gündeme gelir; ruhsat ve 4708 istisnası ayrıca değerlendirilir.'
    elif 'C' in preds: title='Orta / ağır hasar olasılığı'; detail='C tahmini doğrulanırsa eleman türü ve aynı kattaki farklı düşey eleman sayısı sonucu etkiler.'
    elif preds & {'A','B'}: title='Az hasar ile uyumlu bulgu'; detail='Yalnızca incelenen görüntüler için; diğer elemanlarda C/D bulunmadığı gösterilmeden yapı az hasarlı sayılamaz.'
    else: title='Yeterli bulgu yok'; detail='Hasarsızlık veya güvenli kullanım sonucu çıkarılamaz.'
    if not category: detail='Kategori 1 varsayımı altında: '+detail
    return dict(title=title,detail=detail,missing=missing)
