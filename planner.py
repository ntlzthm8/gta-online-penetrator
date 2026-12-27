"""Screen-derived target tracking and projectile reservation."""
from dataclasses import dataclass
from functools import lru_cache
from vision import delta, lane


@dataclass
class Track:
    id: int
    phase: float
    rho: float
    seen: float
    velocity: float = .30
    pending_until: float = 0.
    fired_at: float = -1.
    shots: int = 0
    samples: int = 1
    size: float = 0.
    step_rho: float = 0.
    step_at: float = 0.
    steps_seen: int = 0
    fired_rho: float = 0.
    attempts: int = 0

    def __post_init__(self):
        self.step_rho=self.rho
        self.step_at=self.seen

    @property
    def stage(self):
        # Approximate stage label only; matching uses measured positions.
        return min(6,max(1,1+round((self.rho-.29)/.14)))


def match_lane(old, observations, now, previous_visible=None):
    """Monotonic discrete-step association. Cubes cannot overtake each other.

    A new cube is cheaper to introduce at the bottom than on a higher stage.
    This distinguishes an advancing cube plus a newly spawned cube from a
    stationary cube plus an impossible new cube farther out.
    """
    a=sorted(old,key=lambda t:t.rho)
    b=sorted(observations,key=lambda t:t[1])
    previous_visible=set(previous_visible or ())

    def weight(t,rho,size):
        age=now-t.seen
        if age>(.65 if t.shots else .30):
            return None
        dr=rho-t.rho
        # A discrete jump (one full stage) is valid even 1 frame after
        # the previous observation. A smooth velocity gate is wrong here.
        max_jump=.245+min(.19,max(0.,age-.09)*.75)
        if dr<-.045 or dr>max_jump:
            return None
        cost=abs(dr)/.245*.39 + min(age,.65)*.20
        # A disappearing outer square must not steal the ID of an inner
        # square which is still visible and has just advanced to its position.
        if t.id not in previous_visible and age>.10:
            cost+=.65+min(.30,age*.35)
        if size and t.size:
            # A larger or similarly sized cube on the same lane remains
            # eligible; size does not define identity.
            if dr>.055 and size<t.size*.68:
                cost+=.45
            elif abs(dr)<.045 and size>t.size*1.65:
                cost+=.15
        return cost

    @lru_cache(None)
    def solve(i,j):
        if i==len(a) and j==len(b):
            return 0.,()
        options=[]
        if i<len(a):
            c,rest=solve(i+1,j)
            options.append((c+.55,rest))
        if j<len(b):
            # Fresh cubes normally enter from the innermost stage.
            c,rest=solve(i,j+1)
            spawn=max(.25,min(1.9,.32+3.0*max(0.,b[j][1]-.29)))
            options.append((c+spawn,rest))
        if i<len(a) and j<len(b):
            idx,rho,size=b[j]
            w=weight(a[i],rho,size)
            if w is not None:
                c,rest=solve(i+1,j+1)
                options.append((c+w,((a[i].id,idx),)+rest))
        return min(options,key=lambda pair:pair[0])

    return solve(0,0)[1]


class Planner:
    """Reserve individual targets, never wait on one when another lane needs fire."""
    def __init__(self, lanes=5, impact_scale=.95, retry_extra=.25):
        self.lanes=lanes
        self.impact_scale=impact_scale
        self.retry_extra=retry_extra
        self.tracks={}
        self.next_id=1
        self.visible=set()
        self.flights=[]
        self.hits=0
        self.rescues=0
        self.last_shot=-10.
        self.locked_lane=None
        self.lock_seen_at=0.

    def flight_time(self,rho,velocity=.30):
        # Approximation until enough live frames establish projectile timing.
        # The target and projectile approach one another.
        return max(.10,min(.75,(1.-rho)*self.impact_scale+.055))

    def update(self, detections, now):
        self.flights=[(i,end) for i,end in self.flights if end>now]
        obs=[]
        for t in detections:
            phase=lane(t.phase,self.lanes)
            if abs(delta(phase,t.phase))>.095:
                continue
            box=getattr(t,"box",None)
            size=max(box.x1-box.x0,box.y1-box.y0) if box is not None else 0.
            obs.append((phase,t.rho,size))
        old_by_lane={};new_by_lane={}
        for t in self.tracks.values():
            old_by_lane.setdefault(t.phase,[]).append(t)
        for j,(phase,rho,size) in enumerate(obs):
            new_by_lane.setdefault(phase,[]).append((j,rho,size))
        pairs=[]
        for phase,new in new_by_lane.items():
            pairs.extend(match_lane(old_by_lane.get(phase,[]),new,now,self.visible))
        used_tracks=set();used_obs=set()
        for i,j in pairs:
            if i in used_tracks or j in used_obs:
                continue
            t=self.tracks[i];_,rho,size=obs[j]
            # Estimate velocity over a complete stage transition, not the
            # instantaneous apparent velocity of a single discontinuous jump.
            advance=rho-t.step_rho
            dt=now-t.step_at
            if advance>=.075 and dt>=.018:
                observed=max(.06,min(2.,advance/max(.10,dt)))
                t.velocity=.70*t.velocity+.30*observed
                t.step_rho=rho;t.step_at=now
                t.steps_seen+=1
            t.rho=rho;t.seen=now;t.samples+=1
            if size:t.size=size
            used_tracks.add(i);used_obs.add(j)
        for j,(phase,rho,size) in enumerate(obs):
            if j in used_obs:
                continue
            i=self.next_id;self.next_id+=1
            self.tracks[i]=Track(i,phase,rho,now,size=size)
            used_tracks.add(i)
        self.visible=used_tracks
        # A normal accepted shot removes its victim long before stage 4
        # in the recorded run. If it is visibly still present and far beyond
        # the conservative flight grace, the input may not have been accepted.
        # Rescue it once; ordinary two/three-stage changes never clear a mark.
        for i in self.visible:
            t=self.tracks[i]
            if t.shots and t.attempts<2 and t.stage>=3:
                # First-stage shots normally disappeared after 1–2 seconds.
                # The late-stage requirement avoids retriggering on stage 2.
                base=2.85 if t.stage==3 else 2.4
                safe_wait=max(.55,base*(1.02-t.fired_rho)/.75)
                if now-t.fired_at>=safe_wait:
                    t.shots=0
                    t.pending_until=0.
                    self.rescues+=1
                    self.flights=[f for f in self.flights if f[0]!=i]
        for i,t in list(self.tracks.items()):
            if now-t.seen>(.65 if t.shots else .20):
                # Require multiple absent frames before inferring a hit.
                if t.shots and t.rho<.98:
                    self.hits+=1
                self.flights=[f for f in self.flights if f[0]!=i]
                del self.tracks[i]
        return [self.tracks[i] for i in self.visible]

    def pending(self,t,now):
        return now<t.pending_until

    def record_shot(self,t,now):
        if t.shots:
            return
        # A sent key is not proof of an accepted in-game shot.
        # Reserve one slot until the square vanishes.
        flight=self.flight_time(t.rho,t.velocity)
        t.pending_until=now+flight+self.retry_extra
        t.fired_at=now
        t.fired_rho=t.rho
        t.shots+=1
        t.attempts+=1
        self.last_shot=now
        self.flights.append((t.id,now+flight+.06))

    def can_shoot(self,now):
        # In the actual log the two successive same-lane inputs 125 ms apart
        # did not both connect. Observed successful consecutive inputs were
        # at least ~218 ms apart. Enforce a conservative click separation,
        # even if a saved settings file still contains the old 95 ms value.
        if now-self.last_shot < .235:
            return False
        # Never free a projectile slot purely because its predicted flight
        # expired while its assigned square is still visibly alive.
        visible_assigned={i for i in self.visible if self.tracks[i].shots}
        briefly_missing={i for i,end in self.flights if end>now and i not in self.visible}
        return len(visible_assigned|briefly_missing)<5

    def choose(self,player_phase,now,move_seconds):
        # Shots hit the first unassigned target in each lane. The shot already
        # in flight will hit the outer marked square, so the next shot can
        # be assigned to the next square without waiting for impact.
        outer={}
        for i in self.visible:
            t=self.tracks[i]
            if t.shots:
                continue
            if t.phase not in outer or t.rho>outer[t.phase].rho:
                outer[t.phase]=t
        p=lane(player_phase,self.lanes)
        available=list(outer.values())
        # A rare rejected shot near the rim can interrupt an earlier-stage
        # route once. This exception is based on the late-shot failure check,
        # not on the appearance of an ordinary new cube.
        rescue_targets=[t for t in available if t.attempts and t.stage>=3]
        if self.locked_lane is not None and rescue_targets:
            current_lock=outer.get(self.locked_lane)
            if current_lock is not None and current_lock.stage<=2:
                nearest=min(rescue_targets,key=lambda t:abs(delta(p,t.phase)))
                if (nearest.phase!=self.locked_lane and
                    abs(delta(p,nearest.phase))<=abs(delta(p,self.locked_lane))+1/self.lanes):
                    self.locked_lane=nearest.phase
        # A lane is a commitment, not a fresh decision on every frame.
        # Finish its entire unshot queue, then release the commitment.
        if self.locked_lane is not None:
            locked=outer.get(self.locked_lane)
            if locked is not None:
                self.lock_seen_at=now
                return locked
            missing=any(t.phase==self.locked_lane and not t.shots and
                        now-t.seen<.14 for t in self.tracks.values())
            if missing:
                return None
            self.locked_lane=None
        if not available:
            return None
        # Fire directly ahead before spending movement on another lane.
        current=outer.get(p)
        if current is not None:
            self.locked_lane=p
            self.lock_seen_at=now
            return current
        # All six-stage squares advance under the same game pace. Avoid
        # overreacting to a noisy instantaneous jump of a single square.
        speeds=sorted(t.velocity for t in self.tracks.values() if t.steps_seen>=2)
        speed=speeds[len(speeds)//2] if speeds else .30
        def rank(t):
            steps=abs(delta(p,t.phase))*self.lanes
            move=steps*move_seconds
            eta=max(0.,1.02-t.rho)/max(.12,speed)
            slack=eta-move-self.flight_time(t.rho,t.velocity)
            # Reachable deadlines first; do not chase a hopeless far-away
            # cube at the expense of multiple reachable ones.
            return (slack<-.12, slack+.12*steps)
        target=min(available,key=rank)
        self.locked_lane=target.phase
        self.lock_seen_at=now
        return target
