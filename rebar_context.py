import cv2
import numpy as np

def filter_rebar(rgb, raw, roi, concrete):
    h,w=raw.shape; scale=min(h,w); keep=np.zeros_like(raw); uncertain=np.zeros_like(raw); stats=[]
    n,labels,st,_=cv2.connectedComponentsWithStats(raw.astype('uint8'),8)
    near=cv2.dilate(concrete.astype('uint8'),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(max(3,int(scale*.025)|1),)*2))>0
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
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
        # Context is supportive, never a prerequisite; uncertain candidates remain visible separately.
        if suspect: uncertain|=m
        else: keep|=m
        stats.append(dict(area=area,width=round(width,2),aspect=round(aspect,2),edge=bool(edge),blue=round(blue,2),concrete_near=round(context,2),yolo=round(support,2),status='uncertain' if suspect else 'candidate'))
    return keep,uncertain,stats
