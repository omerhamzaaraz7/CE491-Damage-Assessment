"""Experimental context fusion. No annotation is used at inference."""
import numpy as np
import cv2
from PIL import Image, ImageDraw

def fuse_rebar(rgb,masks,boxes,predict,damage_masks=(),max_runs=6):
    h,w=rgb.shape[:2]; raw=np.zeros((h,w),bool); damage=raw.copy(); roi=raw.copy(); recovered=raw.copy(); errors=[]; regions=[]; runs=0
    for m in masks: raw |= np.asarray(m,bool)
    for m in damage_masks: damage |= np.asarray(m,bool)
    def bounds(xy):
        x,y,X,Y=xy; return max(0,int(np.floor(x))),max(0,int(np.floor(y))),min(w,int(np.ceil(X))),min(h,int(np.ceil(Y)))
    for k,v,xy in sorted(boxes,key=lambda b:-b[1]):
        if v<.25: continue
        a,b,c,d=bounds(xy)
        if c<=a or d<=b: continue
        if k in ('exposed_rebar','rebar_buckling','rebar_fracture'):
            roi[b:d,a:c]=True; regions.append((a,b,c,d))
    # Context is local, not an entire image or a large detector rectangle.
    radius=max(3,min(40,round(min(h,w)*.025)))
    context=cv2.dilate(damage.astype('uint8'),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1)))>0
    # Keep whole connected candidates if enough of the candidate is near damaged concrete or a rebar box.
    def select(mask):
        n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'),8); keep=np.zeros_like(raw)
        for i in range(1,n):
            x,y,ww,hh,area=stats[i]; sl=np.s_[y:y+hh,x:x+ww]; m=lab[sl]==i
            if (m & roi[sl]).sum()>=max(4,.12*area) or (m & context[sl]).sum()>=max(4,.35*area): keep[sl] |= m
        return keep
    supported=select(raw)
    # Retry detector boxes even if a small portion already has a mask; also retry localized damage regions.
    n,_,stats,_=cv2.connectedComponentsWithStats(damage.astype('uint8'),8)
    extra=[]
    for x,y,ww,hh,area in sorted(stats[1:],key=lambda s:-s[4]):
        if area>=max(64,.0005*h*w) and ww*hh<.85*h*w: extra.append((x,y,x+ww,y+hh))
    for a,b,c,d in (regions+extra)[:max_runs]:
        dx,dy=max(8,round((c-a)*.25)),max(8,round((d-b)*.25)); l,t,r,z=max(0,a-dx),max(0,b-dy),min(w,c+dx),min(h,d+dy)
        if min(r-l,z-t)<16: continue
        runs+=1
        try:
            for m in predict(rgb[t:z,l:r]):
                m=np.asarray(m,bool)
                if m.shape!=(z-t,r-l): raise ValueError('ROI mask shape mismatch')
                local=m & (roi[t:z,l:r]|context[t:z,l:r]);
                if local.sum()>=max(8,.35*m.sum()): recovered[t:z,l:r] |= m
        except Exception as e: errors.append(str(e))
    recovered &= ~raw; independent=raw&~supported
    # No evidence is not a negative finding: keep independent candidates visible in a separate color.
    out=rgb.copy()
    for m,color in [(supported,(35,70,255)),(recovered,(0,190,170)),(independent,(240,190,55))]: out[m]=(rgb[m]*.45+np.array(color)*.55).astype(np.uint8)
    im=Image.fromarray(out); draw=ImageDraw.Draw(im); unresolved=0
    for a,b,c,d in regions:
        if not (supported|recovered)[b:d,a:c].any(): unresolved+=1; draw.rectangle((a,b,c-1,d-1),outline='orange',width=max(2,w//250))
    diagnostic=rgb.copy(); diagnostic[independent]=(rgb[independent]*.45+np.array([240,190,55])*.55).astype(np.uint8)
    return np.array(im),diagnostic,dict(method='V2.9.7 context fusion',raw_mask_px=int(raw.sum()),overlap_px=int((raw&roi).sum()),context_supported_px=int(supported.sum()),recovered_px=int(recovered.sum()),independent_px=int(independent.sum()),roi_runs=runs,roi_boxes=len(regions),unresolved_boxes=unresolved,roi_errors=errors,thresholds={'box_conf':.25,'context_fraction':.35,'box_fraction':.12,'max_runs':max_runs})
