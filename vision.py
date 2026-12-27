"""Screen-only detection and geometry; no OS/input dependencies."""
from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class Box:
    x0: int
    y0: int
    x1: int
    y1: int
    area: int
    x: float
    y: float


@dataclass(frozen=True)
class Target:
    phase: float
    rho: float
    box: Box


def components(mask):
    """Run-length connected components with one missing CRT scanline allowed."""
    m = np.pad(mask, ((0, 0), (1, 1)), constant_values=False)
    yy, xx = np.nonzero(m[:, 1:] != m[:, :-1])
    if len(xx) > 16000:
        return []
    runs = []
    parent = []
    history = []
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    k = 0
    while k < len(xx):
        y = int(yy[k])
        j = k
        while j < len(xx) and yy[j] == y:
            j += 1
        history = [(py, rr) for py, rr in history if y - py <= 2]
        row = []
        for n in range(k, j - 1, 2):
            x0, x1 = int(xx[n]), int(xx[n + 1])
            i = len(runs)
            runs.append((y, x0, x1))
            parent.append(i)
            for _, prev in history:
                for pa, pb, pi in prev:
                    if pb < x0 - 1:
                        continue
                    if pa > x1 + 1:
                        break
                    parent[find(i)] = find(pi)
            row.append((x0, x1, i))
        history.append((y, row))
        k = j
    acc = {}
    for i, (y, a, b) in enumerate(runs):
        n = b - a
        p = find(i)
        t = acc.setdefault(p, [a, y, b, y+1, 0, 0., 0.])
        t[0] = min(t[0], a); t[1] = min(t[1], y)
        t[2] = max(t[2], b); t[3] = max(t[3], y+1)
        t[4] += n; t[5] += (a + b - 1)*n/2; t[6] += y*n
    return [Box(a,b,c,d,n,sx/n,sy/n) for a,b,c,d,n,sx,sy in acc.values() if n]


def phase_xy(x, y, projected):
    """Clockwise position on square perimeter in [0,4); corners 0,1,2,3."""
    rho = max(abs(x), abs(y))
    if rho < 1e-8:
        return 0., rho
    if projected:
        x, y = x/rho, y/rho
    x, y = max(-1., min(1., x)), max(-1., min(1., y))
    if abs(y) >= abs(x):
        phase = (x + 1)/2 if y < 0 else 2 + (1 - x)/2
    else:
        phase = 1 + (y + 1)/2 if x > 0 else 3 + (1 - y)/2
    return phase % 4, rho


def delta(a, b):
    return (b-a+2) % 4 - 2


def lane(phase, count):
    return round(phase * count) / count % 4


class Vision:
    def __init__(self, width, height, rail):
        # rail coordinates relative to crop (centres of the outer red frame).
        self.width, self.height = width, height
        x0,y0,x1,y1 = rail
        self.cx, self.cy = (x0+x1)/2, (y0+y1)/2
        self.hx, self.hy = (x1-x0)/2, (y1-y0)/2
        self.scale = min(self.hx, self.hy)/322.
        yy, xx = np.ogrid[:height,:width]
        self.xx = (xx-self.cx)/self.hx
        self.yy = (yy-self.cy)/self.hy
        self.rho = np.maximum(abs(self.xx), abs(self.yy))
        self.outside = (self.rho > 1.035) & (self.rho < 1.24)
        self.field = (self.rho > .21) & (self.rho < 1.16)

    def point(self, phase, rho=1.):
        side = int(phase % 4)
        t = phase % 1
        x,y = [(2*t-1,-1),(1,2*t-1),(1-2*t,1),(-1,1-2*t)][side]
        return self.cx+x*self.hx*rho, self.cy+y*self.hy*rho

    def split_green(self, q, green, lanes):
        """Recover touching squares, without treating every large cube as two."""
        phase,rho=phase_xy((q.x-self.cx)/self.hx,(q.y-self.cy)/self.hy,True)
        if rho<.22:
            return []
        p=lane(phase,lanes)
        if abs(delta(p,phase))>.105:
            return []
        rx,ry=self.point(p)
        dx,dy=rx-self.cx,ry-self.cy
        length=math.hypot(dx,dy)
        if length<1:
            return []
        ux,uy=dx/length,dy/length
        yy,xx=np.nonzero(green[q.y0:q.y1,q.x0:q.x1])
        if len(xx)<10:
            return []
        xx=xx+q.x0-self.cx; yy=yy+q.y0-self.cy
        radial=xx*ux+yy*uy
        tangent=-xx*uy+yy*ux
        radial_span=float(radial.max()-radial.min()+1)
        tangent_span=float(tangent.max()-tangent.min()+1)
        step=.14*length
        results=[]
        def candidate(ph,rr,size):
            x,y=self.point(ph,rr)
            xi,yi=round(x),round(y)
            if not (q.x0<=xi<q.x1 and q.y0<=yi<q.y1 and .26<=rr<=1.13):
                return
            k=max(2,round(3*self.scale))
            patch=green[max(0,yi-k):min(self.height,yi+k+1),
                        max(0,xi-k):min(self.width,xi+k+1)]
            if patch.size and patch.mean()>.35:
                radius=max(3,round(size/2))
                box=Box(max(0,xi-radius),max(0,yi-radius),
                        min(self.width,xi+radius+1),min(self.height,yi+radius+1),
                        round(size*size*.7),x,y)
                results.append(Target(ph,rr,box))
        # Two or more on one lane form a long component in the radial axis.
        if (abs(delta(p,phase))<=.085 and radial_span>1.32*tangent_span
                and radial_span-tangent_span>.57*step):
            n=min(5,max(2,1+round((radial_span-tangent_span)/step)))
            outer=(float(radial.max())-tangent_span/2)/length
            for i in range(n):
                rr=outer-.14*i
                candidate(p,rr,tangent_span*max(.45,rr/max(.1,outer)))
        # Side-by-side squares: a long component along the tangent axis.
        elif tangent_span>1.36*radial_span:
            for k in range(4*lanes):
                candidate(k/lanes,rho,radial_span)
        return results if len(results)>=2 else []

    def detect(self, frame, lanes=5):
        # BGRA from Windows capture. Ratios preserve dark CRT scan lines.
        b,g,r = [frame[:,:,i].astype(np.int16) for i in range(3)]
        red = (r > 65) & (r-g > 38) & (r-b > 38) & (r*2 > g*3)
        green = (g > 65) & (g-r > 33) & (g-b > 30) & (g*2 > r*3)
        scale = self.scale
        candidates = []
        for q in components(red & self.outside):
            w,h = q.x1-q.x0,q.y1-q.y0
            if q.area < 320*scale*scale or q.area > 14000*scale*scale:
                continue
            if max(w,h) < 33*scale or max(w,h)>165*scale:
                continue
            if q.area < .30*w*h:
                continue
            phase,_=phase_xy((q.x-self.cx)/self.hx,(q.y-self.cy)/self.hy,False)
            candidates.append((q.area,phase,q))
        candidates.sort(reverse=True,key=lambda v:v[0])
        player = None
        # Ambiguous similarly sized alternate red blocks => don't move.
        if candidates and (len(candidates)==1 or candidates[1][0]<candidates[0][0]*.70):
            player = Target(candidates[0][1],1.,candidates[0][2])
        enemies=[]
        for q in components(green & self.field):
            w,h=q.x1-q.x0,q.y1-q.y0
            if max(w,h)>=37*scale:
                split=self.split_green(q,green,lanes)
                if split:
                    enemies.extend(split)
                    continue
            if not (4*scale <= w <= 110*scale and 4*scale <= h <= 110*scale):
                continue
            if q.area < max(7, .23*w*h) or not .42 <= w/h <= 2.4:
                continue
            phase,rho=phase_xy((q.x-self.cx)/self.hx,(q.y-self.cy)/self.hy,True)
            if .26 <= rho <= 1.13:
                enemies.append(Target(phase,rho,q))
        # Do not let duplicate detections of the same lane/stage use two shots.
        clean=[]
        for t in sorted(enemies,key=lambda t:t.box.area,reverse=True):
            if not any(lane(t.phase,lanes)==lane(v.phase,lanes) and
                       abs(t.rho-v.rho)<.065 for v in clean):
                clean.append(t)
        return player,clean


def choose(player, targets, lanes, shot_age=None):
    """Prioritize near outer rim; prefer targets already aligned."""
    p = lane(player.phase,lanes)
    def priority(t):
        d=abs(delta(p,lane(t.phase,lanes)))
        # Risk estimate from radial position and number of movement steps.
        return 2.1*t.rho - .18*d - .11*d*lanes + (.20 if d < .001 else 0)
    return max(targets,key=priority,default=None)
