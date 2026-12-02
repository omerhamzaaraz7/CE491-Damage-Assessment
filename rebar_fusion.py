"""Experimental spatial agreement, not verified pixel labels."""
import numpy as np
import cv2
from PIL import Image, ImageDraw

def fuse_rebar(rgb, masks, boxes, predict, max_runs=6):
    h,w=rgb.shape[:2]; raw=np.zeros((h,w),bool)
    for m in masks: raw |= m
    roi=np.zeros_like(raw); recovered=np.zeros_like(raw); regions=[]; errors=[]; runs=0
    for k,v,xy in sorted(boxes,key=lambda b:-b[1]):
        if k not in ('exposed_rebar','rebar_buckling','rebar_fracture') or v<.25: continue
        x,y,X,Y=xy; a,b=max(0,int(np.floor(x))),max(0,int(np.floor(y))); c,d=min(w,int(np.ceil(X))),min(h,int(np.ceil(Y)))
        if c<=a or d<=b: continue
        roi[b:d,a:c]=True; regions.append((a,b,c,d,k,v))
    for a,b,c,d,k,v in regions:
        # Retry only weakly covered boxes; padding is context, not evidence.
        if runs>=max_runs: break
        if (raw|recovered)[b:d,a:c].sum()>=max(16,.02*(c-a)*(d-b)): continue
        dx,dy=max(8,round((c-a)*.25)),max(8,round((d-b)*.25))
        l,t,r,z=max(0,a-dx),max(0,b-dy),min(w,c+dx),min(h,d+dy)
        if min(r-l,z-t)<16: continue
        runs+=1
        try:
            for m in predict(rgb[t:z,l:r]):
                m=np.asarray(m,dtype=bool)
                if m.shape!=(z-t,r-l): raise ValueError('ROI mask shape mismatch')
                n=int(m.sum()); inside=m[b-t:d-t,a-l:c-l]
                if n and inside.sum()>=max(8,.5*n): recovered[b:d,a:c] |= inside
        except Exception as e: errors.append(str(e))
    supported=raw&roi; independent=raw&~roi; recovered &= ~raw
    out=rgb.copy()
    for m,color in [(supported,(35,70,255)),(recovered,(0,190,170))]: out[m]=(rgb[m]*.45+np.array(color)*.55).astype(np.uint8)
    im=Image.fromarray(out); draw=ImageDraw.Draw(im); unresolved=0
    for a,b,c,d,k,v in regions:
        if not (supported|recovered)[b:d,a:c].any():
            unresolved+=1; draw.rectangle((a,b,c-1,d-1),outline='orange',width=max(2,w//250))
    diagnostic=rgb.copy(); diagnostic[independent]=(rgb[independent]*.45+np.array([150,150,150])*.55).astype(np.uint8)
    return np.array(im),diagnostic,dict(method='V2.9.6 YOLO-guided candidate fusion',raw_mask_px=int(raw.sum()),overlap_px=int(supported.sum()),recovered_px=int(recovered.sum()),independent_px=int(independent.sum()),roi_runs=runs,roi_boxes=len(regions),unresolved_boxes=unresolved,roi_errors=errors,thresholds={'box_conf':.25,'retry_coverage':.02,'crop_inside_fraction':.5,'max_runs':max_runs})
