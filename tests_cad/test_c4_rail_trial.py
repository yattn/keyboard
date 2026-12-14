import unittest
from itertools import product

from build123d import Pos, Rot

from scripts import c4_rail_trial as trial
from scripts.c4_latch import block
from scripts.plate import volume_intersection as overlap


class RailClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        roof, cls.bottom = trial.coupon()
        cls.upper = Pos(Z=13.2)*Rot(X=180)*roof
        cls.x, _, cls.y, cls.r, _, _ = trial.geometry()

    def test_closed_pull_without_cell_or_lid_and_missing_tooth(self):
        x, y = self.x, self.y+16
        movable = self.bottom & block(x-1,x+5,y-5.9,y+5.9,1.4,9)
        broken = movable - block(x-1,x+self.r,y-6,y+6,1,10)
        for dx,dy in product((-trial.GUIDE, trial.GUIDE), repeat=2):
            shift = Pos(dx+.8,dy)
            self.assertGreater(overlap(self.upper,Pos(Z=-.6)*shift*movable),.5)
            self.assertAlmostEqual(overlap(self.upper,Pos(Z=-.6)*shift*broken),0)
            peel = Pos(x+122,0,1.2)*Rot(Y=-.3)*Pos(-x-122,0,-1.2)
            self.assertGreater(overlap(self.upper,peel*shift*movable),.5)

    def test_ear_limits_inward_motion(self):
        tip, _ = trial.catch(self.r,True)
        def press(stroke):
            turn=trial.bend(self.x+self.r+.6,self.y+16,stroke)
            return turn*Pos(self.x,self.y+16)*tip
        self.assertAlmostEqual(overlap(self.upper,press(trial.STROKE)),0)
        pressed = press(2.65)
        self.assertGreater(overlap(self.upper,pressed),0)
        no_ear = pressed-block(self.x,self.x+8,self.y+10,self.y+22,trial.HEAD,9)
        self.assertAlmostEqual(overlap(self.upper,no_ear),0)


if __name__=='__main__':
    unittest.main()
