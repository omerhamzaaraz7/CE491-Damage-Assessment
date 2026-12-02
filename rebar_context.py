import cv2
import numpy as np

def surface_check(gray, m, pts, width, length):
    # Conservative texture heuristic, not a trained object classifier.
    center=pts.mean(axis=0); _,_,vt=np.linalg.svd(pts-center,full_matrices=False)
    axis=vt[0]; normal=vt[1]; q=(pts-center)@axis
    lo,hi=np.percentile(q,[8,92]); count=min(160,max(12,int(hi-lo)))
    t=np.linspace(lo,hi,count); offsets=np.linspace(-width*.25,width*.25,5)
    xy=center[None,None,:]+t[:,None,None]*axis+offsets[None,:,None]*normal
    patch=cv2.remap(gray,xy[:,:,0].astype('float32'),xy[:,:,1].astype('float32'),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    profile=patch.astype('float32').mean(axis=1)
    residual=profile-cv2.GaussianBlur(profile[:,None],(1,0),2).ravel()
    texture=float(np.std(residual)); bins=np.array_split(q.argsort(),8)
    widths=[np.ptp((pts[b]-center)@normal) for b in bins if len(b)>2]
    variation=float(np.std(widths)/max(1,np.mean(widths))) if widths else 1.
    return texture,variation

def filter_rebar(rgb, raw, roi, concrete):
    h,w=raw.shape; scale=min(h,w); keep=np.zeros_like(raw); uncertain=np.zeros_like(raw); stats=[]
    n,labels,st,_=cv2.connectedComponentsWithStats(raw.astype('uint8'),8)
    near=cv2.dilate(concrete.astype('uint8'),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(max(3,int(scale*.025)|1),)*2))>0
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    for i in range(1,n):
        x,y,bw,bh,area=map(int,st[i]); m=labels==i
        if area<8: continue
        pts=np.column_stack(np.where(m))[:,::-1].astype('float32'); (_, _),(a,b),_=cv2.minAreaRect(pts)
        length=max(a,b,1); width=area/length; aspect=length/max(width,1)
        edge=(x<=.025*w or x+bw>=.975*w or y<=.025*h or y+bh>=.975*h)
        blue=float(np.mean((hsv[:,:,0][m]>=80)&(hsv[:,:,0][m]<=135)&(hsv[:,:,1][m]>65)))
        support=float(roi[m].mean()); context=float(near[m].mean())
        broad=width>max(8,.035*scale); stripe=edge and (bw>3*bh or bh>3*bw)
        suspect=(blue>.45 or broad or stripe or aspect<2.5) and support<.5
        texture,variation=surface_check(gray,m,pts,width,length)
        # Only defer smooth, regular, unsupported candidates. Concrete context is not a gate.
        smooth_regular=(length>=20 and width>=3 and texture<2.5 and variation<.22)
        surface_suspect=bool(smooth_regular and support<.5 and context<.25)
        suspect=bool(suspect or surface_suspect)
        # Context is supportive, never a prerequisite; uncertain candidates remain visible separately.
        if suspect: uncertain|=m
        else: keep|=m
        stats.append(dict(area=area,width=round(width,2),aspect=round(aspect,2),edge=bool(edge),blue=round(blue,2),concrete_near=round(context,2),yolo=round(support,2),texture=round(texture,2),width_variation=round(variation,2),surface_suspect=surface_suspect,status='uncertain' if suspect else 'candidate'))
    return keep,uncertain,stats
