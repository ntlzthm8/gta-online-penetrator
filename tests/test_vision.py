import time
import unittest
import numpy as np
from vision import Vision,delta,lane,choose,components


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.v=Vision(800,800,(80,80,720,720))
        self.frame=np.zeros((800,800,4),np.uint8)
        # Abstract colored geometric test primitives (not a game's rendering).
        for w in range(75,86):self.frame[w,80:721,2]=150
        for w in range(715,726):self.frame[w,80:721,2]=150
        for w in range(75,86):self.frame[80:721,w,2]=150
        for w in range(715,726):self.frame[80:721,w,2]=150
    def add_player(self,phase):
        x,y=self.v.point(phase)
        x,y=round(x),round(y)
        self.frame[y-37:y+38,x-37:x+38,2]=185
    def add_target(self,phase,rho,size=24):
        x,y=self.v.point(phase,rho)
        x,y=round(x),round(y)
        r=size//2
        self.frame[y-r:y+r,x-r:x+r,:3]=0
        self.frame[y-r:y+r,x-r:x+r,1]=180
    def test_detect(self):
        self.add_player(.4)
        self.add_target(3.2,.43)
        p,g=self.v.detect(self.frame)
        self.assertIsNotNone(p)
        self.assertEqual(len(g),1)
        self.assertAlmostEqual(lane(p.phase,5),.4)
        self.assertAlmostEqual(lane(g[0].phase,5),3.2)
    def test_all_sides(self):
        for phase in (.4,1.4,2.4,3.4,0.,1.,2.,3.):
            self.setUp();self.add_player(phase)
            p,_=self.v.detect(self.frame)
            self.assertIsNotNone(p,phase)
            self.assertAlmostEqual(delta(phase,lane(p.phase,5)),0,places=5)
    def test_scanline_gaps(self):
        self.add_player(2.6);self.add_target(1.8,.65)
        self.frame[::2,:,:]=0
        p,g=self.v.detect(self.frame)
        self.assertIsNotNone(p)
        self.assertEqual(len(g),1)
    def test_no_player(self):
        self.add_target(.2,.8)
        p,g=self.v.detect(self.frame)
        self.assertIsNone(p)
        self.assertEqual(len(g),1)
    def test_urgency(self):
        self.add_player(.4)
        self.add_target(.4,.4)
        self.add_target(.6,.95)
        p,g=self.v.detect(self.frame)
        self.assertAlmostEqual(lane(choose(p,g,5).phase,5),.6)
    def test_wrap(self):
        self.assertAlmostEqual(delta(3.8,.2),.4)
        self.assertAlmostEqual(delta(.2,3.8),-.4)

    def test_three_touching_squares_same_lane(self):
        self.add_player(.4)
        for rho,size in [(.69,50),(.83,62),(.97,74)]:
            self.add_target(1.4,rho,size)
        _,g=self.v.detect(self.frame)
        self.assertEqual(len(g),3,[(t.phase,t.rho) for t in g])
        self.assertTrue(all(lane(t.phase,5)==1.4 for t in g))
        self.assertAlmostEqual(min(t.rho for t in g),.69,delta=.07)
        self.assertAlmostEqual(max(t.rho for t in g),.97,delta=.07)

    def test_large_single_not_split(self):
        self.add_player(.4)
        self.add_target(1.4,.94,76)
        _,g=self.v.detect(self.frame)
        self.assertEqual(len(g),1)

if __name__=="__main__":
    unittest.main()
