from collections import Counter, defaultdict
ORDER='OABCD'
def assess(rows, category, exterior, complete, permit, non):
    groups={}; missing=[]; uncertain=0
    for e in rows:
        if not e['id'].strip() or not e['floor'].strip() or e['type'] not in ('vertical','horizontal','stair'):
            missing.append('Eleman kimliği, katı veya türü eksik.'); continue
        key=(e['floor'].strip().casefold(),e['id'].strip().casefold())
        if key in groups and groups[key]['type']!=e['type']:
            missing.append('Aynı eleman için çelişkili tür bilgisi.'); continue
        g=groups.setdefault(key,dict(e,grade='?',uncertain=False))
        p=e['grade']; g['uncertain'] |= e.get('uncertain',False) or p not in ORDER or len(p)!=1
        if p in list(ORDER) and (g['grade']=='?' or ORDER.index(p)>ORDER.index(g['grade'])): g['grade']=p
    floors=defaultdict(list)
    for g in groups.values(): floors[g['floor'].strip().casefold()].append(g)
    stats=[]
    for f,es in floors.items():
        c=Counter(e['grade'] for e in es); vc=sum(e['type']=='vertical' and e['grade']=='C' for e in es); vd=sum(e['type']=='vertical' and e['grade']=='D' for e in es)
        stats.append(dict(floor=f,counts=dict(c),vc=vc,vd=vd,n=len(es),heavy=bool(vd or vc>=2)))
    stats.sort(key=lambda s:(s['heavy'],s['vd'],s['vc'],s['counts'].get('D',0),s['counts'].get('C',0),s['counts'].get('B',0),s['counts'].get('A',0)),reverse=True)
    uncertain=sum(g['uncertain'] for g in groups.values()); counts=Counter(g['grade'] for g in groups.values())
    if not complete: missing.append('İnceleme kapsamı eksiksiz olarak bildirilmedi.')
    if exterior=='Bilinmiyor': missing.append('Dış inceleme bilgisi eksik.')
    if uncertain: missing.append(f'{uncertain} elemanda düşük güven veya model belirsizliği var.')
    if counts['?']: missing.append('Bazı elemanlarda kullanılabilir O–D tahmini yok.')
    def out(s,r): return dict(scenario=s,reason=r,missing=list(dict.fromkeys(missing)),stats=stats,counts=dict(counts),critical=stats[0]['floor'] if stats else '—',n=len(groups),official_grade=False)
    if not category: return out('Kapsam dışı / doğrulanmadı','Kategori 1 betonarme kapsamı gerekli.')
    if exterior in ('Yıkık','Acil Yıktırılacak','Ağır Hasar'): return out(exterior,'Kullanıcının bildirdiği dış inceleme sonucu önceliklidir.')
    if any(s['heavy'] for s in stats):
        if permit=='Evet': return out('Kategori 2 gerekli','Şekil 2.8 ruhsat ve 4708 istisnası; kapsam dışı.')
        if permit!='Hayır': return out('Ağır hasar adayı','Düşey eşik sağlandı; ruhsat/4708 bilgisi gerekli.')
        return out('Ağır Hasarlı','Şekil 2.8: aynı katta en az bir düşey D veya iki farklı düşey C tahmini.')
    if counts['C'] or counts['D']: return out('Orta Hasarlı','Şekil 2.8: C/D tahmini mevcut; gözlenen düşey ağır hasar eşiği sağlanmadı.')
    if counts['A'] or counts['B']: return out('Az Hasarlı','Şekil 2.8: gözlenen A/B tahminleri, C/D yok; eksik kapsam daha ağır hasarı dışlamaz.')
    if counts['O'] and not counts['?'] and non=='Var': return out('Az Hasarlı','O tahminleri ve bildirilen taşıyıcı olmayan deprem hasarı.')
    if counts['O'] and not counts['?'] and non=='Yok' and complete and not missing: return out('Hasarsız','Tüm bildirilen elemanlar O; taşıyıcı olmayan deprem hasarı bildirilmedi.')
    return out('Sınıflandırılamadı','Hasarsızlık için yeterli veri yok; güvenli kullanım sonucu çıkarılamaz.')
