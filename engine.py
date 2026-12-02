from pathlib import Path
import os, io, time, json, hashlib, zipfile, tempfile, re, urllib.request
from threading import RLock
import numpy as np, cv2, torch
from PIL import Image, ImageOps, ImageDraw
from torchvision import models as tvmodels, transforms
from torch import nn
from ultralytics import YOLO
from huggingface_hub import HfApi, hf_hub_download
RELEASE = 'https://github.com/omerhamzaaraz7/CE491-Damage-Assessment/releases/download/models-v1/'
def release_model(name):
    folder=Path.home()/'.cache'/'ce491-models-v1'; folder.mkdir(parents=True,exist_ok=True)
    path=folder/name
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            tmp=Path(f.name)
            try:
                with urllib.request.urlopen(RELEASE+name,timeout=90) as r:
                    import shutil
                    shutil.copyfileobj(r,f)
                f.flush(); tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
    return path
ENGINE_VERSION="2.8"
from rebar_context import filter_rebar
from tiling import tiled_masks
CLASSES=['O','A','B','C','D','SIVA']
# Candidate evidence is NOT a verified engineering measurement.
import re

def hybrid(a, evidence, errors):
    raw=a.get('prediction','unavailable')
    if raw not in CLASSES or errors:
        return dict(hybrid_prediction=raw,hybrid_grade='undetermined',priority='review',hybrid_reason='incomplete inference')
    p={c:float(a['p_'+c]) for c in CLASSES}
    def norm(s): return re.sub(r'[^a-z0-9]+',' ',str(s).lower()).strip()
    valid=[d for d in evidence if d['score']>=.50 and d['area_px']>0]
    crushing=any(d['model']=='damage' and 'crush' in norm(d['label']) for d in valid)
    spall=any(d['model']=='damage' and 'spall' in norm(d['label']) for d in valid)
    exposed=any(d['model']=='rebar' or (d['model']=='damage' and 'rebar' in norm(d['label']) and 'expos' in norm(d['label'])) for d in valid)
    severe=p['C']+p['D']; reason=[]; pred=raw
    # Raise screening priority only when model probability supports the alternative.
    if raw in ['O','A','B','SIVA'] and severe>=.30 and (crushing or (spall and exposed)):
        pred=max(['C','D'],key=p.get); reason.append('severe alternative plus damage candidates')
    if pred=='C' and crushing and p['D']>=.25 and p['D']>=.65*p['C']:
        pred='D'; reason.append('D alternative plus crushing candidate')
    priority='high' if pred in ['C','D'] or severe>=.30 or crushing else 'routine_screening'
    grade=a.get('element_grade','undetermined')
    if pred!=raw or (raw in ['O','A','B','SIVA'] and priority=='high') or (raw=='C' and crushing):
        grade='undetermined'; reason.append('conflicting evidence; no verified grade')
    return dict(hybrid_prediction=pred,hybrid_grade=grade,priority=priority,hybrid_reason='; '.join(reason) or 'baseline retained',candidate_crushing=crushing,candidate_spall=spall,candidate_exposed=exposed,p_severe=severe)


# Fixed exploratory thresholds.
def windows(w,h):
    result=[]
    for scale in (.65,.85):
        a,b=round(w*scale),round(h*scale)
        for x,y in [(0,0),(w-a,0),(0,h-b),(w-a,h-b),((w-a)//2,(h-b)//2)]:
            box=(x,y,x+a,y+b)
            if min(a,b)>=32 and box not in result: result.append(box)
    return result

def fuse(base, crops):
    pred=base['hybrid_prediction']; grade=base['hybrid_grade']; priority=base['priority']
    # Never downgrade a severe full-image prediction. Require two agreeing crops
    # and at least one spatially supported damage candidate for promotion.
    for c in ['D','C']:
        hits=[r for r in crops if r['prediction']==c and r['confidence']>=.80 and r['support']]
        if pred in ['O','A','B','SIVA'] and len(hits)>=2:
            return c,'undetermined','high','two supported severe crops'
    if pred in ['O','A','B','SIVA'] and any(r['prediction'] in ['C','D'] and r['confidence']>=.65 for r in crops):
        return pred,'undetermined','high','severe crop alternative'
    return pred,grade,priority,'baseline retained'
def combine_yolo(pred, grade, priority, det, error=''):
    severe=any(k in ('core_crushing','rebar_buckling','rebar_fracture') and v>=.25 for k,v in det)
    physical=any(k in ('exposed_rebar','cover_spalling','cover_crushing') and v>=.40 for k,v in det)
    if error: return pred,'undetermined','review','YOLO unavailable'
    if pred in ('O','A','SIVA') and (physical or severe): return pred,'undetermined','high','YOLO conflict with low prediction'
    if pred=='B' and severe: return pred,'undetermined','high','YOLO severe candidate'
    return pred,grade,priority,'baseline retained; YOLO evidence only'
# Category 1 RC scenario only — source PDF pp.9–10, Figure 2.8.
# Inputs are explicit hypothetical/observed facts, never inferred from unrelated photos.
def building_scenario(elements, *, category=None, exterior=None, complete=False, nonstructural=None, post2011_4708=None):
    def out(s,why): return {'scenario':s,'reason':why,'official_grade':False}
    if category!=1: return out('Belirsiz','Only RC category 1 implemented')
    if exterior is None: return out('Belirsiz','External inspection missing')
    if exterior in ('Yıkık','Acil Yıktırılacak','Ağır Hasar'): return out(exterior,'Explicit external scenario input')
    if exterior!='clear': return out('Belirsiz','External status unknown')
    if not complete or not elements: return out('Belirsiz','Incomplete inventory')
    seen=set(); floors={}
    for e in elements:
        if not e.get('id') or e.get('floor') is None or e.get('type') not in ('vertical','horizontal','stair') or e.get('grade') not in ('O','A','B','C','D'): return out('Belirsiz','Missing element facts')
        key=(e['floor'],e['id'])
        if key in seen: return out('Belirsiz','Duplicate element ID')
        seen.add(key); floors.setdefault(e['floor'],[]).append(e)
    if all(e['grade']=='O' for e in elements):
        if nonstructural is None: return out('Belirsiz','Nonstructural seismic damage unknown')
        return out('Az Hasar' if nonstructural else 'Hasarsız','All structural O scenario')
    severe=any(e['grade'] in ('C','D') for e in elements)
    if not severe: return out('Az Hasar','No C/D scenario')
    heavy=any(any(e['type']=='vertical' and e['grade']=='D' for e in es) or sum(e['type']=='vertical' and e['grade']=='C' for e in es)>=2 for es in floors.values())
    if heavy:
        if post2011_4708 is not False: return out('Belirsiz','Category 2 referral or permit status unknown')
        return out('Ağır Hasar','At least one vertical D or two vertical C on same floor')
    return out('Orta Hasar','C/D present; vertical heavy threshold not met')

def align_rebar(rgb, masks, boxes, concrete):
    """Visual agreement only; boxes are not pixel-level damage labels."""
    h,w=rgb.shape[:2]; roi=np.zeros((h,w),bool); raw=np.zeros_like(roi)
    for mask in masks: raw |= mask
    for k,v,xy in boxes:
        if k not in ('exposed_rebar','rebar_buckling','rebar_fracture') or v<.25: continue
        x1,y1,x2,y2=xy; dx=0; dy=0
        a=max(0,int(np.floor(x1-dx))); b=max(0,int(np.floor(y1-dy))); c=min(w,int(np.ceil(x2+dx))); d=min(h,int(np.ceil(y2+dy)))
        if c>a and d>b: roi[b:d,a:c]=True
    raw, uncertain, components = filter_rebar(rgb, raw, roi, concrete)
    supported=raw & roi; independent=raw & ~roi
    out=rgb.copy()
    for mask,color in [(independent,(35,210,190)),(supported,(35,100,255))]:
        out[mask]=(out[mask]*.35+np.array(color)*.65).astype(np.uint8)
    im=Image.fromarray(out); draw=ImageDraw.Draw(im)
    for k,v,xy in boxes:
        if k in ('exposed_rebar','rebar_buckling','rebar_fracture') and v>=.25:
            draw.rectangle(xy,outline='orange',width=max(2,w//250))
    return np.array(im), {'overlap_px':int(supported.sum()),'independent_px':int(independent.sum()),'yolo_roi_px':int(roi.sum()),'uncertain_px':int(uncertain.sum()),'components':components}

class Engine:
    def __init__(self):
        self.lock=RLock()
        torch.set_num_threads(2)
        self.models={}; self.meta={}; self.errors=[]; self.classifier=None; self.yolo=None
        api=HfApi()
        for key,repo,ext in [('rebar','iaac-maai/concrete-evidence-rebar','.onnx'),('damage','iaac-maai/day4-group4-rc-damage-segmentation','.pt')]:
            try:
                rev=api.model_info(repo).sha
                candidates=[x for x in api.list_repo_files(repo,revision=rev) if x.endswith(ext)]
                best=[x for x in candidates if Path(x).name=='best'+ext]; chosen=best if len(best)==1 else candidates
                assert len(chosen)==1, candidates
                path=hf_hub_download(repo,chosen[0],revision=rev)
                self.models[key]=YOLO(path,task='segment'); self.meta[key]={'revision':rev,'file':chosen[0],'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()}
            except Exception as e: self.errors.append(f'{key}: {e}')
        try:
            path=release_model('classifier.pth')
            ck=torch.load(path,map_location='cpu',weights_only=True)
            assert ck['architecture']=='efficientnet_b2' and list(ck['classes'])==CLASSES
            m=tvmodels.efficientnet_b2(weights=None); m.classifier[1]=nn.Linear(m.classifier[1].in_features,6); m.load_state_dict(ck['model_state_dict']); m.eval()
            self.tf=transforms.Compose([transforms.ToTensor(),transforms.Normalize(ck['mean'],ck['std'])]); self.temperature=float(ck.get('temperature',1)); assert self.temperature>0
            self.classifier=m; self.meta['classifier']={'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        except Exception as e: self.errors.append(f'classifier: {e}')
        try:
            weights=release_model('yolo11s.pt')
            model=YOLO(str(weights)); assert model.task=='detect' and list(model.names.values())==['concrete_crack','core_crushing','cover_crushing','cover_spalling','exposed_rebar','rebar_buckling','rebar_fracture']; self.yolo=model
            self.meta['yolo']={'sha256':hashlib.sha256(weights.read_bytes()).hexdigest()}
        except Exception as e: self.errors.append(f'yolo: {e}')
    def probs(self, images):
        batch=torch.stack([self.tf(ImageOps.pad(Image.fromarray(x),(384,384),method=Image.Resampling.BILINEAR,color=(124,116,104))) for x in images])
        with torch.inference_mode(): return (self.classifier(batch)/self.temperature).softmax(1).numpy()
    def analyze(self,data):
        with self.lock: return self._analyze(data)
    def _analyze(self,data):
        t=time.perf_counter(); im=ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB'); im.thumbnail((1280,1280)); rgb=np.array(im); h,w=rgb.shape[:2]
        layers={k:rgb.copy() for k in ['crack','concrete','rebar']}; union=np.zeros((h,w),bool); evidence=[]; errors=list(self.errors); det=[]; crops=[]; rebar_masks=[]; rebar_boxes=[]
        for key,model in self.models.items():
            try:
                r=model.predict(cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),imgsz=640,rect=False,conf=.25,device='cpu',retina_masks=True,verbose=False)[0]
                if r.masks is None: continue
                for mask,cls,score in zip(r.masks.data.cpu().numpy(),r.boxes.cls.cpu().tolist(),r.boxes.conf.cpu().tolist()):
                    label=str(r.names[int(cls)]); layer='rebar' if key=='rebar' else ('crack' if 'crack' in label.lower() else 'concrete'); mask=cv2.resize(mask,(w,h),interpolation=cv2.INTER_NEAREST)>.5; union|=mask
                    if key=='rebar': rebar_masks.append(mask)
                    color={'crack':(255,180,0),'concrete':(255,70,70),'rebar':(35,70,255)}[layer]; layers[layer][mask]=(layers[layer][mask]*.45+np.array(color)*.55).astype(np.uint8)
                    evidence.append(dict(model=key,label=label,score=score,area_px=int(mask.sum())))
            except Exception as e: errors.append(str(e))
        a={'prediction':'unavailable','element_grade':'undetermined'}; confidence=None
        try:
            probs=self.probs([rgb])[0]; order=np.argsort(probs)[::-1]; pred=CLASSES[order[0]]; confidence=float(probs[order[0]])
            uncertain=confidence<.65 or confidence-float(probs[order[1]])<.15 or pred in ('O','SIVA') or (pred in ('O','A','B','SIVA') and probs[3]+probs[4]>=.20)
            if pred in ('O','A','SIVA') and any(x['model']=='rebar' or 'crack' not in x['label'].lower() for x in evidence): uncertain=True
            a=dict(prediction=pred,element_grade='undetermined' if uncertain else pred,**{'p_'+c:float(v) for c,v in zip(CLASSES,probs)})
        except Exception as e: errors.append(str(e))
        base=hybrid(a,evidence,errors); crop_image=im.copy(); draw=ImageDraw.Draw(crop_image)
        try:
            if not errors and (base['hybrid_prediction'] in ['O','A','B','SIVA'] or base['hybrid_grade']=='undetermined'):
                boxes=windows(w,h); total=int(union.sum())
                for i in range(0,len(boxes),4):
                    group=boxes[i:i+4]; pp=self.probs([rgb[y1:y2,x1:x2] for x1,y1,x2,y2 in group])
                    for box,pr in zip(group,pp):
                        x1,y1,x2,y2=box; k=int(pr.argmax()); inside=int(union[y1:y2,x1:x2].sum()); c=CLASSES[k]; v=float(pr[k]); crops.append(dict(prediction=c,confidence=v,support=bool(total and inside/total>=.10 and inside>=16)))
                        if c in ('C','D') and v>=.65: draw.rectangle(box,outline='orange',width=max(2,w//250)); draw.text((x1,y1),f'{c} {v:.2f}',fill='orange',stroke_width=2,stroke_fill='black')
        except Exception as e: errors.append(str(e))
        pred,grade,priority,reason=fuse(base,crops); yimg=im.copy(); draw=ImageDraw.Draw(yimg)
        try:
            r=self.yolo.predict(im,imgsz=640,conf=.15,iou=.5,device='cpu',verbose=False)[0]
            for b in r.boxes:
                k=self.yolo.names[int(b.cls.item())]; v=float(b.conf.item()); xy=b.xyxy[0].tolist(); det.append((k,v)); rebar_boxes.append((k,v,xy))
                if v>=.25: draw.rectangle(xy,outline='orange',width=max(2,w//250)); draw.text(tuple(xy[:2]),f'{k} {v:.2f}',fill='orange',stroke_width=2,stroke_fill='black')
        except Exception as e: errors.append(str(e))
        # Refine only inside YOLO rebar candidates; never paint roi_x1 box as roi_x1 mask.
        refined=[]
        for k,v,xy in sorted(rebar_boxes,key=lambda roi_y1:roi_y1[1],reverse=True):
            if k not in ('exposed_rebar','rebar_buckling','rebar_fracture') or v<.25: continue
            x1,y1,x2,y2=xy; dx=.12*(x2-x1); dy=.12*(y2-y1)
            roi_x1=max(0,int(np.floor(x1-dx))); roi_y1=max(0,int(np.floor(y1-dy))); roi_x2=min(w,int(np.ceil(x2+dx))); roi_y2=min(h,int(np.ceil(y2+dy)))
            if roi_x2-roi_x1<8 or roi_y2-roi_y1<8 or 'rebar' not in self.models: continue
            if len(refined)>=6: break
            try:
                rr=self.models['rebar'].predict(cv2.cvtColor(rgb[roi_y1:roi_y2,roi_x1:roi_x2],cv2.COLOR_RGB2BGR),imgsz=640,rect=False,conf=.25,device='cpu',retina_masks=True,verbose=False)[0]
                merged=np.zeros((h,w),bool)
                if rr.masks is not None:
                    for mask in rr.masks.data.cpu().numpy():
                        merged[roi_y1:roi_y2,roi_x1:roi_x2] |= cv2.resize(mask,(roi_x2-roi_x1,roi_y2-roi_y1),interpolation=cv2.INTER_NEAREST)>.5
                refined.append(merged)
            except Exception as e: errors.append('Rebar ROI: '+str(e))
        tile_stats={}; tile_evidence=[]
        for key,model in self.models.items():
            try:
                found,runs=tiled_masks(model,rgb,key,None)
                tile_stats[key]={'runs':runs,'labels':len(found)}
                for label,mask,score in found:
                    layer='rebar' if key=='rebar' else ('crack' if 'crack' in label.lower() else 'concrete')
                    if key=='rebar': rebar_masks.append(mask)
                    else:
                        color={'crack':(255,180,0),'concrete':(255,70,70)}[layer]
                        layers[layer][mask]=(rgb[mask]*.45+np.array(color)*.55).astype(np.uint8)
                    tile_evidence.append(dict(model=key,label=label,score=score,area_px=int(mask.sum()),source='tile_union_candidate'))
            except Exception as e:
                tile_stats[key]={'error':str(e)}
        layers['rebar'], alignment=align_rebar(rgb,rebar_masks+refined,rebar_boxes,np.any(layers['concrete']!=rgb,axis=2))
        alignment['tile_diagnostics']=tile_stats
        alignment['tile_candidates']=tile_evidence
        alignment["roi_runs"]=len(refined)
        alignment["raw_mask_px"]=int(np.logical_or.reduce(rebar_masks).sum()) if rebar_masks else 0
        pred,grade,priority,yr=combine_yolo(pred,grade,priority,det)
        if errors: grade='undetermined'; priority='review'
        return dict(rebar_alignment=alignment,prediction=pred,grade=grade,priority=priority,confidence=confidence,raw=a['prediction'],reason=reason+'; '+yr,errors=errors,evidence=evidence,findings=[(k,v) for k,v in det if v>=.25],seconds=time.perf_counter()-t,images={'Orijinal':im,**{k:Image.fromarray(v) for k,v in layers.items()},'Multiscale':crop_image,'YOLO':yimg})
