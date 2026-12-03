"""Walking-graph routing and coordinate interpolation using WGS84 coordinates."""
import heapq
import json
import math
from pathlib import Path
import numpy as np
from campus_vision import east_north, offset_point
from mumu_bridge import checked_point, distance

class RoadGraph:
    def __init__(self, source):
        data = source if isinstance(source, dict) else json.loads(Path(source).read_text(encoding='utf8'))
        self.nodes={};self.edges=[];self.adj={}
        self.attribution=data.get('attribution','Manually reviewed local walking graph')
        if 'elements' in data:
            nodes={str(e['id']):{'longitude':e['lon'],'latitude':e['lat']} for e in data['elements'] if e['type']=='node'}
            for way in data['elements']:
                if way['type']!='way':continue
                tags=way.get('tags',{})
                if tags.get('foot') in ('no','use_sidepath') or tags.get('highway') in ('motorway','motorway_link','trunk','trunk_link','construction','proposed'):continue
                ids=list(map(str,way.get('nodes',[])))
                for a,b in zip(ids,ids[1:]):
                    if a in nodes and b in nodes:self.nodes[a]=nodes[a];self.nodes[b]=nodes[b];self.edges.append((a,b))
        else:
            self.nodes={str(k):checked_point(v) for k,v in data['nodes'].items()}
            self.edges=[tuple(map(str,e)) for e in data['edges']]
        if not self.edges:raise ValueError('No walking graph edges.')
        self.origin=next(iter(self.nodes.values()))
        self.xy={k:east_north(self.origin,p) for k,p in self.nodes.items()}
        for a,b in self.edges:
            d=distance(self.nodes[a],self.nodes[b])
            self.adj.setdefault(a,[]).append((b,d));self.adj.setdefault(b,[]).append((a,d))

    def project(self,point):
        xy=east_north(self.origin,point);best=None
        for a,b in self.edges:
            av,bv=self.xy[a],self.xy[b];dv=bv-av
            f=float(np.clip(np.dot(xy-av,dv)/max(1e-10,np.dot(dv,dv)),0,1))
            snap=av+dv*f;gap=float(np.linalg.norm(xy-snap))
            if best is None or gap<best[0]:best=(gap,a,b,f,snap)
        return best

    def route(self,start,end,max_snap=35):
        s=self.project(start);t=self.project(end)
        if max(s[0],t[0])>max_snap:
            raise ValueError(f'Point too far from mapped walking roads (start {s[0]:.1f} m, target {t[0]:.1f} m). Review/add roads first.')
        # Attach temporary nodes to both ends of their nearest road segments.
        adj={k:list(v) for k,v in self.adj.items()}
        for key,pr in [('@start',s),('@end',t)]:
            _,a,b,f,xy=pr
            adj[key]=[]
            for k in (a,b):
                d=float(np.linalg.norm(xy-self.xy[k]));adj[key].append((k,d));adj.setdefault(k,[]).append((key,d))
        if set(s[1:3])==set(t[1:3]):
            d=float(np.linalg.norm(s[4]-t[4]));adj['@start'].append(('@end',d));adj['@end'].append(('@start',d))
        best={'@start':0.};parents={};queue=[(0.,'@start')]
        while queue:
            cost,key=heapq.heappop(queue)
            if cost>best[key]+1e-9:continue
            if key=='@end':break
            for nxt,extra in adj.get(key,[]):
                candidate=cost+extra
                if candidate<best.get(nxt,math.inf):best[nxt]=candidate;parents[nxt]=key;heapq.heappush(queue,(candidate,nxt))
        if '@end' not in best:raise ValueError('Start and target are in disconnected walking-road components.')
        keys=['@end']
        while keys[-1]!='@start':keys.append(parents[keys[-1]])
        keys.reverse();snaps={'@start':offset_point(self.origin,*s[4]),'@end':offset_point(self.origin,*t[4])}
        points=[start]+[(snaps[k] if k in snaps else self.nodes[k]) for k in keys]+[end]
        compact=[checked_point(points[0])]
        for p in points[1:]:
            if distance(compact[-1],p)>.05:compact.append(checked_point(p))
        return compact,{'start_road_gap_m':s[0],'target_road_gap_m':t[0],
                        'distance_m':sum(distance(a,b) for a,b in zip(compact,compact[1:]))}

def interpolate(points,cumulative,meters):
    meters=max(0,min(meters,cumulative[-1]));i=0
    while i<len(points)-2 and cumulative[i+1]<=meters:i+=1
    length=cumulative[i+1]-cumulative[i]
    f=(meters-cumulative[i])/length if length else 1
    return {k:points[i][k]+(points[i+1][k]-points[i][k])*f for k in ['longitude','latitude']}
