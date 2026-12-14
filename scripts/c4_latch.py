"""Integral perimeter closure for C4 shells."""
from build123d import Box, Face, Plane, Pos, Rot, Wire, extrude

# Physical trial dimensions, not manufacturing tolerances.
HEAD_WIDTH = 6.0
BEAM_LENGTH = 20.0
RELEASE_PUSH, RELEASE_TRAVEL = .85, 1.0
PROFILE = ((.4, 0), (1.6, 0), (1.6, 3.4), (.4, 3.4),
           (-.5, 2.5), (-.5, 2.0), (.4, 2.0))


def block(x0, x1, y0, y1, z0, z1):
    return Pos((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)*Box(x1-x0,y1-y0,z1-z0)


def tools(x0, x1, floor, wall, trial):
    hook_y, latch_y = (-y for y in trial["latch_pocket_y_mm"])
    half = trial["latch_pocket_width_mm"]/2
    pocket_depth = trial["latch_pocket_depth_mm"]

    def features(x,y,sign):
        coords = [(x+sign*(wall+dx),y-HEAD_WIDTH/2,floor+dz) for dx,dz in PROFILE]
        head = extrude(Face(Wire.make_polygon(coords, close=True)), amount=HEAD_WIDTH, dir=(0,1,0))
        # Bond at the floor datum. Extending into the floor would also
        # protrude through the battery lid recess under the fixed hook.
        pocket = block(*sorted((x+sign*(wall-pocket_depth),x+sign*(wall+.2))),
                       y-half,y+half,floor+1.75,floor+3.65)
        return head,pocket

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
