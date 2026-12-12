"""Right-side REQ-037 trial latch and its short inspection coupon."""
from build123d import Box, Face, Pos, Wire, extrude

F = 1.2  # standard trial floor, checked by the generator
WALL = 2.0
C_WIDTH = 80.0
BW = 6.0
PW = 6.6
PZ = (2.95, 4.85)
PD = 1.0
U, V = 2.4, 3.6
BEAM = 20.0
CUT = 1.25
# XZ outline of the rigid hook and the free head; opposite side is mirrored.
PROFILE = ((2.4, 1.2), (3.6, 1.2), (3.6, 4.6), (2.4, 4.6),
           (1.5, 3.7), (1.5, 3.2), (2.4, 3.2))


def block(x1,x2,y1,y2,z1,z2):
    return Pos((x1+x2)/2,(y1+y2)/2,(z1+z2)/2)*Box(x2-x1,y2-y1,z2-z1)
def feature(x,y,sign):
    coords=[(x+sign*s,y-BW/2,z) for s,z in PROFILE]
    blade=extrude(Face(Wire.make_polygon(coords,close=True)),amount=BW,dir=(0,1,0))
    foot=block(*sorted((x+sign*U,x+sign*V)),y-BW/2,y+BW/2,F-.1,F+.2)
    return blade.fuse(foot).clean()
def pocket(x,y,sign):
    return block(*sorted((x+sign*(WALL-PD),x+sign*(WALL+.2))),y-PW/2,y+PW/2,*PZ)
def features(a,b,fix_y,latch_y):
    """Construct the two integral tabs, their relief slot and blind pockets."""
    end=latch_y-BW/2
    shoulder=latch_y+BW/2
    root=shoulder+BEAM
    stiffener=block(b-V,b-U,shoulder-.2,root+2,F-.1,2.7)
    side_a=block(b-U,b-U+.5,end-.6,root,-.1,F+.1)
    side_b=block(b-V-CUT,b-V,end-.6,root,-.1,F+.1)
    crosscut=block(b-V-CUT,b-U+.5,end-.6,end,-.1,F+.1)
    access=block(b-U,b-U+1.2,end-.6,shoulder,-.1,F+.1)
    return {'base-add-hook':feature(a,fix_y,1),
            'base-add-latch':feature(b,latch_y,-1).fuse(stiffener).clean(),
            'base-cut-U':side_a.fuse(side_b,crosscut,access).clean(),
            'upper-cut-hook':pocket(a,fix_y,1),
            'upper-cut-latch':pocket(b,latch_y,-1)}
