"""Integral perimeter closure for C4 shells and a separate two-sided print trial."""
from build123d import Box, Cylinder, Face, Plane, Pos, Rot, Wire, extrude

# Physical trial dimensions, not manufacturing tolerances.
HEAD_WIDTH = 6.0
BEAM_LENGTH = 20.0
RELEASE_PUSH, RELEASE_TRAVEL = .85, 1.0
HOOK_Z, FLOOR_DROP = 2.0, .25  # catch shoulder and play down to the pocket ledge
PROFILE = ((.4, 0), (1.6, 0), (1.6, 3.4), (.4, 3.4),
           (-.5, 2.5), (-.5, HOOK_Z), (.4, HOOK_Z))


def block(x0, x1, y0, y1, z0, z1):
    return Pos((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)*Box(x1-x0,y1-y0,z1-z0)


def tools(x0, x1, floor, wall, trial):
    hook_y, latch_y = (-y for y in trial["latch_pocket_y_mm"])
    half = trial["latch_pocket_width_mm"]/2
    pocket_depth = trial["latch_pocket_depth_mm"]

    def features(x,y,sign):
        coords = [(x+sign*(wall+dx),y-HEAD_WIDTH/2,floor+dz) for dx,dz in PROFILE]
        head = extrude(Face(Wire.make_polygon(coords, close=True)), amount=HEAD_WIDTH, dir=(0,1,0))
        foot = block(*sorted((x+sign*(wall+.4),x+sign*(wall+1.6))),
                     y-HEAD_WIDTH/2,y+HEAD_WIDTH/2,floor-.1,floor+.2)
        pocket = block(*sorted((x+sign*(wall-pocket_depth),x+sign*(wall+.2))),
                       y-half,y+half,floor+HOOK_Z-FLOOR_DROP,floor+3.65)
        return head+foot,pocket

    hook, hook_pocket = features(x0,hook_y,1)
    head, latch_pocket = features(x1,latch_y,-1)
    end, shoulder = latch_y-HEAD_WIDTH/2, latch_y+HEAD_WIDTH/2
    root = shoulder+BEAM_LENGTH
    u,v = x1-wall-.4,x1-wall-1.6
    beam = block(v,u,shoulder-.2,root+2,floor-.1,floor+1.5)
    slot = block(u,u+.5,end-.6,root,-.1,floor+.1).fuse(
        block(v-1.25,v,end-.6,root,-.1,floor+.1),
        block(v-1.25,u+.5,end-.6,end,-.1,floor+.1),
        block(u,u+1.2,end-.6,shoulder,-.1,floor+.1))
    return hook,head,beam,slot,(hook_pocket,latch_pocket)


def fasten(upper, bottom, outside, side, floor, wall, trial):
    bb = outside.bounding_box()
    x0,x1 = bb.min.X,bb.max.X
    hook,head,beam,slot,pockets = tools(x0,x1,floor,wall,trial)
    pivot,sign = x0,1
    if side == "left":
        mirror = Plane(origin=((x0+x1)/2,0,0),x_dir=(0,1,0),z_dir=(1,0,0))
        hook,head,beam,slot,*pockets = [part.mirror(mirror)
                                       for part in (hook,head,beam,slot,*pockets)]
        pivot,sign = x1,-1
    for part, pocket in zip((hook,head),pockets):
        cut = upper & pocket
        engagement = (Pos(0,0,-.4)*part) & cut if cut is not None else None
        if engagement is None or engagement.volume < .05:
            raise ValueError(f"{side}: outer edge cannot seat the perimeter latch")
        upper = upper - pocket
    base = bottom-slot+hook+beam
    return upper.clean(),(base+head).clean(),{
        "pivot":pivot,"sign":sign,"z":floor,"rigid":base,"head":head,
    }


def removal_poses(motion):
    x,z,sign = (motion[key] for key in ("pivot","z","sign"))
    # A rigid latch head at prescribed displacement, not an elastic analysis.
    path = [(0,0,0,s) for s in (.25,.5,RELEASE_PUSH)]
    path += [(a,0,0,RELEASE_PUSH) for a in (.25,.5,1,1.5,2)]
    path += [(2,t,0,RELEASE_PUSH) for t in (.25,.5,.75,RELEASE_TRAVEL)]
    path += [(2,RELEASE_TRAVEL,0,s) for s in (.5,.25,0)]
    path += [(2,RELEASE_TRAVEL,d,0) for d in (.5,1,2,5,10,20)]
    for angle, travel, depth, stroke in path:
        yield Pos(sign*travel,0,-depth)*Pos(x,0,z)*Rot(Y=sign*angle)*Pos(-x,0,-z),stroke


def coupon():
    """B2: fixed calibration pair, not a scaled slice of an edited case."""
    height, floor, roof, wall = 18.4, 1.2, 1.5, 2
    guide = .22
    mid = Plane(origin=(0,18,0), x_dir=(1,0,0), z_dir=(0,1,0))
    upper = block(-10,34,0,36,floor,height)-block(-8,32,wall,36-wall,0,height-roof)
    bottom = block(-10,34,0,36,0,floor)

    # Opposed 3.2 mm catches, blind against the exterior. Only the heads
    # retain the floor; separate guides take up side play before it can slip.
    pocket = block(-5.15,5.15,1,2.1,3,5)
    for x0,x1 in ((-5.15,-1.6),(1.6,5.15)):
        pocket += block(x0,x1,1,2.1,1.1,3.2)
    slot = block(-5.2,5.2,-1,8.45,-1,floor+.1)+block(4,26,1.55,5.55,-1,floor+.1)
    upper = upper-pocket-pocket.mirror(mid)
    bottom = bottom-slot-slot.mirror(mid)

    # A continuous 1.2 mm leaf lies flat on the bed, with a rounded root.
    arm = block(4.3,26,2.4,3.6,0,3.6)
    for y,cy in ((1.6,1.6),(3.6,4.4)):
        arm += block(25.2,26,y,y+.8,0,3.6)-Pos(25.2,cy,1.8)*Cylinder(.8,4)
    arm -= block(24.5,26.1,1.4,2.4,floor,4)
    head = block(-4.3,4.3,2.4,6.4,0,3.6)+block(-4.3,4.3,2.4,4.3,3.6,4.6)
    profile = [(1.35,0),(2.45,0),(2.45,4.6),(2.4,4.6),(1.35,3.55)]
    lip = Face(Wire.make_polygon([(-4.3,y,z) for y,z in profile], close=True))
    head += extrude(lip,amount=8.6,dir=(1,0,0))-block(-2.35,2.35,1.15,2.4,-.1,3.2)
    for y in (3.1,4.9):
        head -= block(-3.5,3.5,y,y+.8,-.1,.4)

    for part in (block(26,30,2.4,4.8,0,3.6), arm+head,
                 block(-7.3,-5.5,wall+guide,5,.5,3.6), block(28.5,31,wall+guide,5,.5,3.6),
                 block(-8+guide,-5.75+guide,6,9.5,.7,3.6), block(29.75-guide,32-guide,6,9.5,.7,3.6)):
        bottom += part
        bottom += part.mirror(mid)
    return Pos(0,36,height)*Rot(X=180)*upper.clean(), bottom.clean()
