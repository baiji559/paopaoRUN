"""Read markers and convert map distances from locally captured Android frames."""
from dataclasses import dataclass,asdict
from pathlib import Path
import math
import numpy as np
from PIL import Image

@dataclass
class Marker:
    x: float
    y: float
    bounds: tuple
    area: int

def components(mask):
    height,width=mask.shape
    remaining=set(np.flatnonzero(mask).tolist())
    while remaining:
        start=remaining.pop();stack=[start];pixels=[start]
        while stack:
            i=stack.pop();y,x=divmod(i,width)
            for dy in (-1,0,1):
                yy=y+dy
                if not 0<=yy<height:continue
                for dx in (-1,0,1):
                    xx=x+dx
                    if not 0<=xx<width:continue
                    j=yy*width+xx
                    if j in remaining:remaining.remove(j);stack.append(j);pixels.append(j)
        a=np.asarray(pixels);ys=a//width;xs=a%width
        yield (int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1),len(pixels),xs,ys

def image_array(image):
    if isinstance(image, (str, Path)):
        with Image.open(image) as frame:
            return np.asarray(frame.convert('RGB'))
    return np.asarray(image.convert('RGB'))

def detect_markers(image):
    a=image_array(image);height,width=a.shape[:2];r,g,b=(a[:,:,i] for i in range(3))
    in_map=np.zeros((height,width),dtype=bool);in_map[int(height*.065):int(height*.83),:]=True
    yellow=(r>230)&(g>175)&(b<90)&in_map
    green=(r<80)&(g>135)&(b>70)&(b<205)
    targets=[]
    scale=width/900.0
    for bounds,area,xs,ys in components(yellow):
        left,top,right,bottom=bounds;w=right-left;h=bottom-top
        if not (18*scale<=w<=90*scale and 25*scale<=h<=115*scale and area>=90*scale*scale):continue
        patch=green[top:bottom,left:right]
        if np.count_nonzero(patch)<30*scale*scale:continue
        gy,gx=np.nonzero(patch)
        # A yellow drop pin has a green centre in its upper half.
        if np.mean(gy)>h*.7 or abs(np.mean(gx)-w/2)>w*.3:continue
        targets.append(Marker((left+right-1)/2,bottom-1,bounds,area))
    if len(targets)!=1:
        raise ValueError(f'Expected one yellow/green target marker, found {len(targets)}. Keep the target visible on the map.')
    dark=(r<55)&(g<55)&(b<55)&in_map
    # User position is normally near the centre; map labels outside this region
    # are irrelevant and make component detection unnecessarily expensive.
    dark[:,:int(width*.08)]=False;dark[:,int(width*.92):]=False
    dark[:int(height*.14),:]=False;dark[int(height*.71):,:]=False
    candidates=[]
    reference=np.array([width*.5,height*.53])
    for bounds,area,xs,ys in components(dark):
        left,top,right,bottom=bounds;w=right-left;h=bottom-top
        if not (14*scale<=w<=52*scale and 14*scale<=h<=52*scale):continue
        if not (area>=95*scale*scale and area/(w*h)>.38):continue
        x=(left+right-1)/2;y=(top+bottom-1)/2
        radius=max(w,h)/2+3*scale
        angles=np.linspace(0,2*math.pi,32,endpoint=False)
        xx=np.clip(np.round(x+radius*np.cos(angles)).astype(int),0,width-1)
        yy=np.clip(np.round(y+radius*np.sin(angles)).astype(int),0,height-1)
        whiteness=float(np.mean(np.min(a[yy,xx],axis=1)>225))
        if whiteness<.18:continue
        distance=float(np.linalg.norm(np.array([x,y])-reference))
        score=distance/max(width,height)-whiteness*.12
        candidates.append((score,Marker(x,y,bounds,area)))
    if not candidates:
        # After a checkpoint the passed pin can cover the fixed follow-camera
        # centre. Only infer that centre when a passed pin actually overlaps it.
        cx=width*.5;cy=height*.5
        if any(abs(p['x']-cx)<27*scale and -8*scale<p['y']-cy<48*scale for p in passed_markers(image)):
            return {'width':width,'height':height,'target':asdict(targets[0]),
                    'current':asdict(Marker(cx,cy,(cx-12,cy-12,cx+12,cy+12),0)),
                    'current_occluded_by_passed_pin':True}
        target=targets[0]
        # The SDK's dark checkpoint info window can also cover the follow
        # centre. Confirm its position and dark fill before inferring centre.
        if abs(target.x-cx)<110*scale and 50*scale<target.y-cy<150*scale:
            patch=a[int(cy-6*scale):int(cy+6*scale),int(cx-8*scale):int(cx+8*scale)]
            if np.mean(np.max(patch,axis=2)<100)>.65:
                return {'width':width,'height':height,'target':asdict(target),
                        'current':asdict(Marker(cx,cy,(cx-12,cy-12,cx+12,cy+12),0)),
                        'current_occluded_by_info_window':True}
        raise ValueError('Current-position marker is not visible.')
    current=min(candidates,key=lambda x:x[0])[1]
    return {'width':width,'height':height,'target':asdict(targets[0]),'current':asdict(current)}

def passed_markers(image):
    """White drop pins with yellow ticks, used to register checkpoint zooms."""
    a=image_array(image);height,width=a.shape[:2];r,g,b=(a[:,:,i] for i in range(3));scale=width/900
    yellow=(r>230)&(g>175)&(b<90)
    yellow[:int(height*.065)]=False;yellow[int(height*.83):]=False
    result=[]
    for bounds,area,xs,ys in components(yellow):
        left,top,right,bottom=bounds;w=right-left;h=bottom-top
        if not (12*scale<=w<=36*scale and 10*scale<=h<=32*scale and 50*scale*scale<=area<=500*scale*scale):continue
        x=(left+right-1)/2;y=(top+bottom-1)/2
        patch=a[max(0,int(y-22*scale)):min(height,int(y+32*scale)),max(0,int(x-26*scale)):min(width,int(x+26*scale))]
        if np.mean(np.min(patch,axis=2)>235)<.35:continue
        angles=np.linspace(0,2*math.pi,48,endpoint=False)
        ring_x=np.clip(np.rint(x+17*scale*np.cos(angles)).astype(int),0,width-1)
        ring_y=np.clip(np.rint(y+17*scale*np.sin(angles)).astype(int),0,height-1)
        # The tick must sit inside the white head of a drop pin.
        if np.mean(np.min(a[ring_y,ring_x],axis=1)>235)<.75:continue
        result.append({'x':x,'y':y+31*scale,'bounds':bounds})
    return result

def east_north(origin,point):
    radius=6371008.8
    return np.array([math.radians(point['longitude']-origin['longitude'])*radius*math.cos(math.radians(origin['latitude'])),math.radians(point['latitude']-origin['latitude'])*radius])

def offset_point(origin,east,north):
    radius=6371008.8
    return {'longitude':origin['longitude']+math.degrees(east/(radius*math.cos(math.radians(origin['latitude'])))),
            'latitude':origin['latitude']+math.degrees(north/radius)}

def target_position(image,gps,camera):
    markers=detect_markers(image)
    if (markers['width'],markers['height'])!=(camera['frame_width'],camera['frame_height']):
        raise ValueError('Frame resolution changed; recalibrate the map.')
    displacement=np.array([markers['target']['x']-markers['current']['x'],markers['target']['y']-markers['current']['y']])
    east,north=np.linalg.solve(np.asarray(camera['pixels_per_meter_matrix']),displacement)
    point=offset_point(gps,float(east),float(north))
    return {'coordinate_system':'WGS84',**point,'distance_meters':float(math.hypot(east,north)),'markers':markers}

if __name__=='__main__':
    import argparse,json
    parser=argparse.ArgumentParser();parser.add_argument('image');args=parser.parse_args()
    print(json.dumps(detect_markers(args.image),ensure_ascii=False,indent=2))
