"""Integral perimeter closure shared by both C4 shells and the print coupon."""
from build123d import Box, Face, Plane, Pos, Rot, Wire, extrude

# Physical trial dimensions, not manufacturing tolerances.
HEAD_WIDTH, POCKET_WIDTH = 6.0, 6.6
POCKET_DEPTH, BEAM_LENGTH = 1.0, 20.0
COUPON_WIDTH = 80.0
HOOK_Y, LATCH_Y = -9.5, -50.0
RELEASE_PUSH, RELEASE_TRAVEL = .85, 1.0
PROFILE = ((.4, 0), (1.6, 0), (1.6, 3.4), (.4, 3.4),
           (-.5, 2.5), (-.5, 2.0), (.4, 2.0))


def block(x0, x1, y0, y1, z0, z1):
    return Pos((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)*Box(x1-x0,y1-y0,z1-z0)


def tools(x0, x1, hook_y, latch_y, floor, wall):
    def features(x,y,sign):
        coords = [(x+sign*(wall+dx),y-HEAD_WIDTH/2,floor+dz) for dx,dz in PROFILE]
        head = extrude(Face(Wire.make_polygon(coords, close=True)), amount=HEAD_WIDTH, dir=(0,1,0))
        foot = block(*sorted((x+sign*(wall+.4),x+sign*(wall+1.6))),
                     y-HEAD_WIDTH/2,y+HEAD_WIDTH/2,floor-.1,floor+.2)
        pocket = block(*sorted((x+sign*(wall-POCKET_DEPTH),x+sign*(wall+.2))),
                       y-POCKET_WIDTH/2,y+POCKET_WIDTH/2,floor+1.75,floor+3.65)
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


def fasten(upper, bottom, outside, side, floor, wall, web):
    bb = outside.bounding_box()
    if wall < POCKET_DEPTH+web-1e-6:
        raise ValueError("perimeter latch requires a blind pocket and minimum outer web")
    x0,x1 = bb.min.X,bb.max.X
    hook,head,beam,slot,pockets = tools(x0,x1,HOOK_Y,LATCH_Y,floor,wall)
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


def coupon(floor,wall,height,deck):
    """Shorten only the width; retain the real floor, wall, head and relief."""
    w,y0,y1 = COUPON_WIDTH,-8,29
    upper = (block(0,w,y0,y1,height-deck,height)
             +block(0,wall,y0,y1,floor,height)
             +block(w-wall,w,y0,y1,floor,height))
    bottom = block(0,w,y0,y1,0,floor)
    hook,head,beam,slot,pockets = tools(0,w,0,0,floor,wall)
    upper = upper-pockets[0]-pockets[1]
    bottom = bottom-slot+hook+beam+head
    return Pos(0,y1,height)*Rot(X=180)*upper,bottom
