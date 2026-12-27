import unittest
from types import SimpleNamespace
from planner import Planner


def enemy(phase,rho):
    return SimpleNamespace(phase=phase,rho=rho)


class PlannerTests(unittest.TestCase):
    def test_switch_without_waiting(self):
        p=Planner()
        p.update([enemy(.4,.8)],0.)
        t=p.choose(.4,0.,.12)
        p.record_shot(t,0.)
        p.update([enemy(.4,.82),enemy(1.2,.72)],.05)
        next_target=p.choose(.4,.05,.12)
        self.assertAlmostEqual(next_target.phase,1.2)
        self.assertNotEqual(t.id,next_target.id)

    def test_never_retry_marked_even_at_edge(self):
        p=Planner()
        p.update([enemy(.4,.60)],0.)
        t=p.choose(.4,0.,.12)
        p.record_shot(t,0.)
        for n in range(1,8):
            now=n*.05
            p.update([enemy(.4,.60+now*.1)],now)
            self.assertIsNone(p.choose(.4,now,.12))
        for n in range(8,17):
            now=n*.05
            p.update([enemy(.4,.60+now*.1)],now)
            self.assertIsNone(p.choose(.4,now,.12))
        p.update([enemy(.4,.77)],.90)
        p.update([enemy(.4,.84)],1.00)
        p.update([enemy(.4,.89)],1.1)
        self.assertIsNone(p.choose(.4,1.1,.12))
        self.assertIsNone(p.choose(1.2,1.1,.12))

    def test_no_backtracking_even_when_reservation_expires(self):
        p=Planner()
        p.update([enemy(.4,.65)],0.)
        t=p.choose(.4,0.,.12)
        p.record_shot(t,0.)
        for n in range(1,20):
            now=n*.05
            p.update([enemy(.4,.65+now*.22),enemy(1.4,.4+now*.15)],now)
        chosen=p.choose(1.4,.95,.12)
        self.assertAlmostEqual(chosen.phase,1.4)
        self.assertNotEqual(chosen.id,t.id)

    def test_long_detection_gap_keeps_mark(self):
        p=Planner()
        p.update([enemy(.4,.60)],0.)
        t=p.choose(.4,0.,.12);p.record_shot(t,0.)
        p.update([],.20)
        p.update([],.35)
        p.update([enemy(.4,.72)],.40)
        self.assertEqual(len(p.tracks),1)
        self.assertEqual(p.tracks[t.id].shots,1)
        self.assertIsNone(p.choose(1.2,.40,.12))

    def test_new_square_same_lane_is_not_marked(self):
        p=Planner()
        p.update([enemy(.4,.8)],0.)
        t=p.choose(.4,0.,.12);p.record_shot(t,0.)
        p.update([enemy(.4,.32)],.10)
        fresh=p.choose(1.2,.10,.12)
        self.assertIsNotNone(fresh)
        self.assertEqual(fresh.shots,0)
        self.assertNotEqual(fresh.id,t.id)

    def test_same_lane_two_shots_without_waiting(self):
        p=Planner()
        p.update([enemy(1.4,.50),enemy(1.4,.80)],0.)
        t=p.choose(1.4,0.,.12)
        self.assertAlmostEqual(t.rho,.80)
        p.record_shot(t,0.)
        far=p.choose(1.4,.05,.12)
        self.assertAlmostEqual(far.rho,.50)
        p.record_shot(far,.05)
        self.assertIsNone(p.choose(1.4,.08,.12))
        p.update([enemy(1.4,.53)],.09)
        self.assertIsNone(p.choose(1.4,.09,.12))

    def test_finish_second_in_lane_then_switch(self):
        p=Planner()
        p.update([enemy(.4,.8),enemy(.4,.5)],0.)
        a=p.choose(.4,0.,.12);p.record_shot(a,0.)
        p.update([enemy(.4,.82),enemy(.4,.52),enemy(1.4,.96)],.05)
        b=p.choose(.4,.05,.12)
        self.assertAlmostEqual(b.phase,.4)
        self.assertNotEqual(a.id,b.id)
        p.record_shot(b,.05)
        self.assertAlmostEqual(p.choose(.4,.06,.12).phase,1.4)

    def test_one_frame_occlusion_retains_shot(self):
        p=Planner()
        p.update([enemy(.4,.7)],0.)
        t=p.choose(.4,0.,.12)
        p.record_shot(t,0.)
        p.update([], .05)
        p.update([enemy(.4,.72)],.10)
        self.assertEqual(len(p.tracks),1)
        self.assertIsNone(p.choose(.4,.10,.12))

    def test_projectile_cap(self):
        p=Planner()
        p.update([enemy(i*.2,.35) for i in range(6)],0.)
        for t in list(p.tracks.values())[:5]:
            p.record_shot(t,0.)
        self.assertFalse(p.can_shoot(.01))
        p.update([enemy(i*.2,.36) for i in range(6)],.10)
        self.assertFalse(p.can_shoot(.90))
        p.update([enemy(1.,.55)],.95)
        self.assertTrue(p.can_shoot(1.))

    def test_six_discrete_stages_keep_original_shot_mark(self):
        p=Planner()
        positions=(.29,.43,.57,.71,.85,.99)
        p.update([enemy(.4,positions[0])],0.)
        track=p.choose(.4,0.,.12);p.record_shot(track,0.)
        for i,rho in enumerate(positions[1:],1):
            now=i*.035  # intentionally abrupt jumps in adjacent frames
            p.update([enemy(.4,rho)],now)
            self.assertEqual(p.visible,{track.id})
            self.assertEqual(p.tracks[track.id].shots,1)
            self.assertEqual(p.tracks[track.id].stage,i+1)
            self.assertIsNone(p.choose(1.2,now,.12))

    def test_stage_two_and_new_stage_one_same_frame(self):
        p=Planner()
        p.update([enemy(.4,.29)],0.)
        old=p.choose(.4,0.,.12);p.record_shot(old,0.)
        p.update([enemy(.4,.29),enemy(.4,.43)],.035)
        self.assertAlmostEqual(p.tracks[old.id].rho,.43)
        new=p.choose(1.4,.035,.12)
        self.assertIsNotNone(new)
        self.assertAlmostEqual(new.rho,.29)
        self.assertNotEqual(new.id,old.id)

    def test_two_marked_cubes_advance_together(self):
        p=Planner()
        p.update([enemy(.4,.29),enemy(.4,.43)],0.)
        old=sorted(p.tracks.values(),key=lambda t:t.rho)
        for t in old:p.record_shot(t,0.)
        p.update([enemy(.4,.43),enemy(.4,.57)],.035)
        self.assertEqual(p.visible,{t.id for t in old})
        self.assertAlmostEqual(old[0].rho,.43)
        self.assertAlmostEqual(old[1].rho,.57)
        self.assertIsNone(p.choose(1.4,.035,.12))

    def test_stage_change_and_new_unmarked_on_other_lane(self):
        p=Planner()
        p.update([enemy(.4,.42)],0.)
        old=p.choose(.4,0.,.12);p.record_shot(old,0.)
        p.update([enemy(.4,.58),enemy(1.4,.42)],.035)
        self.assertAlmostEqual(p.tracks[old.id].rho,.58)
        self.assertAlmostEqual(p.choose(1.4,.035,.12).phase,1.4)

    def test_lane_lock_survives_new_urgent_target_mid_move(self):
        p=Planner()
        p.update([enemy(1.4,.68)],0.)
        a=p.choose(.4,0.,.12)
        p.update([enemy(1.4,.70),enemy(3.4,.98)],.05)
        self.assertEqual(p.choose(.6,.05,.12).id,a.id)
        p.record_shot(a,.08)
        self.assertAlmostEqual(p.choose(1.4,.08,.12).phase,3.4)

    def test_three_in_a_row_committed_volley(self):
        p=Planner()
        p.update([enemy(.4,.42),enemy(.4,.56),enemy(.4,.70)],0.)
        for i in range(3):
            now=i*.10
            t=p.choose(.4,now,.12)
            self.assertAlmostEqual(t.phase,.4)
            p.record_shot(t,now)
            if i==0:
                p.update([enemy(.4,.42),enemy(.4,.56),enemy(.4,.70),
                          enemy(1.4,.96)],.05)
        self.assertAlmostEqual(p.choose(.4,.31,.12).phase,1.4)
        self.assertEqual(sum(t.shots for t in p.tracks.values()),3)

    def test_lock_retains_lane_when_one_frame_missing(self):
        p=Planner()
        p.update([enemy(.4,.60)],0.)
        a=p.choose(1.4,0.,.12)
        p.update([enemy(2.4,.92)],.06)
        self.assertIsNone(p.choose(1.2,.06,.12))
        p.update([enemy(.4,.74),enemy(2.4,.92)],.10)
        self.assertEqual(p.choose(1.2,.10,.12).id,a.id)

    def test_log_repro_outer_hit_inner_advances(self):
        # Actual observed failure at ~180–182s: outer ID 154 vanished,
        # then inner ID 155 advanced into its former stage-2 position.
        p=Planner()
        p.update([enemy(2.4,.269)],0.)
        a=p.choose(2.4,0.,.12);p.record_shot(a,0.)
        p.update([enemy(2.4,.418),enemy(2.4,.269)],.125)
        b=p.choose(2.4,.125,.12)
        self.assertNotEqual(a.id,b.id)
        p.record_shot(b,.125)
        for i in range(1,36):
            p.update([enemy(2.4,.418),enemy(2.4,.269)],.125+i*.045)
        p.update([enemy(2.4,.269)],1.813)
        p.update([enemy(2.4,.269)],2.00)
        p.update([enemy(2.4,.418)],2.156)
        self.assertEqual(p.visible,{b.id})
        self.assertEqual(b.shots,1)
        self.assertAlmostEqual(b.rho,.418)

    def test_minimum_inter_shot_spacing_from_log(self):
        p=Planner()
        p.update([enemy(.4,.269),enemy(.4,.418)],0.)
        a=p.choose(.4,0.,.12);p.record_shot(a,0.)
        self.assertFalse(p.can_shoot(.125))
        self.assertFalse(p.can_shoot(.234))
        self.assertTrue(p.can_shoot(.235))

    def test_failed_shot_rescue_only_after_late_evidence(self):
        p=Planner()
        p.update([enemy(.4,.269)],0.)
        a=p.choose(.4,0.,.12);p.record_shot(a,0.)
        for n in range(1,31):
            now=n*.10
            rho=.269 if now<.2 else .418 if now<2.1 else .57
            p.update([enemy(.4,rho)],now)
            if now<2.7:self.assertEqual(a.shots,1)
        self.assertEqual(a.shots,0)
        self.assertEqual(p.rescues,1)
        self.assertEqual(p.choose(.4,3.,.12).id,a.id)


if __name__=="__main__":
    unittest.main()
