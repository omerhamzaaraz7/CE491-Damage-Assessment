import numpy as np
import cv2

def tile_windows(w,h):
    tw,th=min(w,max(64,round(w*.65))),min(h,max(64,round(h*.65)))
    return list(dict.fromkeys((x,y,x+tw,y+th) for y in (0,h-th) for x in (0,w-tw)))

def tiled_masks(model,rgb,key,existing):
    h,w=rgb.shape[:2]; masks={}; scores={}; runs=0
    for x1,y1,x2,y2 in tile_windows(w,h):
        if (x1,y1,x2,y2)==(0,0,w,h): continue
        crop=rgb[y1:y2,x1:x2]; runs+=1
        r=model.predict(cv2.cvtColor(crop,cv2.COLOR_RGB2BGR),imgsz=640,rect=False,conf=.25,device='cpu',retina_masks=True,verbose=False)[0]
        if r.masks is None: continue
        for m,c,s in zip(r.masks.data.cpu().numpy(),r.boxes.cls.cpu().tolist(),r.boxes.conf.cpu().tolist()):
            label=str(r.names[int(c)]); local=cv2.resize(m,(x2-x1,y2-y1),interpolation=cv2.INTER_NEAREST)>.5
            if not local.any(): continue
            masks.setdefault(label,np.zeros((h,w),bool))[y1:y2,x1:x2] |= local
            scores[label]=max(scores.get(label,0),float(s))
    return [(label,mask,scores[label]) for label,mask in masks.items()],runs
