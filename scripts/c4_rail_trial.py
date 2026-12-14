"""Offline C4 underside retention trial. Prints two parts, reuses the slide lid."""
from itertools import product

from build123d import Compound, Cylinder, Face, Plane, Pos, Rot, Wire, extrude

from scripts.aa_slide_trial import models as hatch
from scripts.c4_latch import block
from scripts.c4_aa import placed
from scripts.cad_output import fresh_output
from scripts.candidate import (default_shape, electronics_placement, manual_outlines,
                               shape_dimensions, validate_shape)
from scripts.case_outline import case_plan
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection as overlap

# Physical trial only. No release-force or fatigue inference from rigid probes.
STROKE, GUIDE = 2.25, .22
SPAN, HEAD, FACE, LEDGE = 51, 7, 4, 3.6


def across(profile, lo, hi):
    edge=Wire.make_polygon([(x,lo,z) for x,z in profile],close=True)
    return extrude(Face(edge),amount=hi-lo,dir=(0,1,0))


def stop():
    # The cantilever bends towards the battery opening. Only the root-side
    # ear contacts the rigid stop, to allow the pad's small in-plane turn.
    return across([(1.7,8.9),(3.33,8.9),(3.33,7.4),(4.13,7.4),
                   (4.13,8.9),(1.7,11.28)],-5.5,-3.8)


def catch(rail, moving):
    half = 5 if moving else 4.5
    a, b = (rail, rail+1.2) if moving else (2.3, 4.5)
    shoulder = block(.6,b,-half,half,FACE,HEAD)
    gap = .50 if moving else .32
    window = block(-.5,2.2,-half-gap,half+gap,LEDGE,8.9 if moving else HEAD+.4)
    if moving:
        shoulder += across([(.3,HEAD),(.6,HEAD-.3),(1.15,HEAD-.3),(1.15,8.4),(.3,8.4)],-5,-4)
    for sign in (-1,1):
        # Clear the two print braces below the flat bearing area.
        lo, hi = sorted((sign*(half-1),sign*half))
        points = [(1.9,lo,FACE),(a+.1,lo,FACE-(a+.1-1.9)),(a+.1,lo,FACE)]
        shoulder += extrude(Face(Wire.make_polygon(points,close=True)),amount=hi-lo,dir=(0,1,0))
        relief = 1.7 if moving else 1.4
        y0,y1=sorted((sign*(half-relief),sign*(half+gap)))
        window += block(1.65,2.2,y0,y1,1,LEDGE+.1)
    if not moving:
        shoulder += block(a,b,-half,half,0,HEAD)
    return shoulder.clean(),window.clean()


def geometry(design=ROOT/'design'):
    data = default_shape(design)
    parts,_ = validate_shape(data,design)
    case = read_yaml(design/'case.yaml')
    e = {**read_yaml(design/'electronics.yaml')['c4_placement'], **electronics_placement(data)}
    d = shape_dimensions(data['dimensions'],design)
    plan = case_plan(parts,case['mirror_axis_mm'],d,e,case,manual_outlines(data))
    x0,_,x1,_ = plan['outer'].bounds
    y = -e['battery']['y']
    t = case['mechanical_trial']['lid_thickness_mm']
    rail = e['battery']['x']-x0-e['battery_opening_mm'][1]/2-1.5*t
    if (abs(rail-2.44)>.01 or e['battery']['angle']!=90 or d['wall']!=2 or t!=1.2
            or abs(y+50)>.01 or abs(x1-x0-150.57)>.01):
        raise ValueError('this test requires the unedited slide-hatch assembly')
    return x0,x1,y,rail,d['height'],t


def install(upper,bottom,outer,side,floor,wall,trial):
    x0,x1,y,r,_,t=geometry()
    ext=outer.bounding_box()
    if ext.size.X<93.99 or floor!=t or wall!=2:
        raise ValueError('unexpected enclosure size')
    x,sign=(ext.max.X,-1) if side=='right' else (ext.min.X,1)
    other=ext.min.X if sign<0 else ext.max.X

    def place(p, y_=y, fixed=False):
        reverse=sign<0 if fixed else sign>0
        return Pos(x if fixed else other,y_)*(p.mirror(Plane.YZ) if reverse else p)

    tooth,window=catch(r,True)
    upper=upper-place(window,y+16)+place(stop(),y+16)
    # Deepen the outer rail for vertical stiffness. Its original contact
    # faces and the two anti-roll ribs still belong to the sliding hatch.
    l=SPAN/2
    slot=block(r-1.2,r+.2,-l,l,-.2,1.35)
    for s in (-1,1):
        slot+=Pos(r-.65,l*s,.5)*Cylinder(.55,2.2)
    bottom=bottom-place(slot)+place(block(r,r+t,-l-1,l+1,0,HEAD))
    bottom-=place(block(r-1,r+2,22,23.5,-1,HEAD+1))
    bottom+=place(block(r,r+t,-l-1,10,HEAD,11))
    tip=place(tooth,y+16)
    bottom+=tip
    tabs=[]
    fixed,opening=catch(r,False)
    for z in (-21,-68):
        tab=place(fixed,z,True)
        bottom+=tab
        tabs.append(tab)
        upper-=place(opening,z,True)

    # Sweep a conservative box around the deflected wall. Only the central
    # pad projects into the release window. Remove the cell and cover first.
    span=place(block(-1,5,-l,l,-.1,11.5)-block(-1,r-1.09,-l-1,l+1,-.2,1.22))
    rigid=bottom-span
    envelope=block(r,r+1.8+3,-l,l,0,HEAD)
    envelope+=block(r,r+1.8+3,-l,10,HEAD,11)
    envelope+=block(r,r+1.8+3,12.6,15.1,HEAD,8.95)
    envelope=place(envelope)
    for dx,dy in product((-GUIDE,GUIDE),repeat=2):
        empty(upper,Pos(dx,dy)*bottom,'shifted closure binds')
        pull=Pos(dx,dy,-.6)
        for finger in (*tabs, Pos(X=-sign*.8)*tip):
            if overlap(upper,pull*finger)<.5:
                raise ValueError('lost horizontal shoulder')
    return upper.clean(),bottom.clean(),dict(pivot=x,sign=sign,z=floor,
        rigid=Compound(children=[rigid,envelope]),head=tip)


def release(motion):
    x,sign,h=(motion[k] for k in ('pivot','sign','z'))
    for s in (0,.4,.8,1.2,1.6,STROKE):
        yield Pos(),s
    for a in (.2,.4,.6,.9,1.1,1.4,1.7,2.1,2.3,2.6,2.8,3.2,3.4,4,4.6,5.4,5.8,6,6.4):
        pose=Pos(x,0,h)*Rot(Y=sign*a)*Pos(-x,0,-h)
        yield pose,STROKE if a<=4.6 else 0
        if a==4.6:
            for s in (1.25,.6,0):
                yield pose,s
    for dx,dz in ((.25,0),(.5,0),(1,0),(1.5,0),(2.2,0),(2.2,4),(2.2,18)):
        yield Pos(sign*dx,0,-dz)*pose,0


def bend(x, y, travel):
    # Segment-beam estimate from the trial cross sections at the button.
    # Include rotation and shortening; a translating tooth misses edge binds.
    f=travel/STROKE
    return Pos(x+travel,y-.093*f*f)*Rot(Z=-4.63*f)*Pos(-x,-y)


def coupon():
    design=ROOT/'design'
    x0,x1,y,r,h,t=geometry()
    x1=x0+122
    h=13.2
    lo,hi=y-43,y+43
    def ring(a,b):
        return block(x0,x1,lo,hi,a,b)-block(x0+35,x1-9,lo+7,hi-7,a-1,b+1)
    top=block(x0,x1,lo,hi,t,h)-block(x0+2,x1-2,lo+2,hi-2,0,h-1.5)
    top-=block(x0+5,x1-5,lo+5,hi-5,0,h+1)
    base=ring(0,t)
    parts,_=hatch(design,integrated=True)
    frame=parts['frame']
    bb=frame.bounding_box()
    blank=block(bb.min.X,bb.max.X,bb.min.Y,bb.max.Y,0,t)
    cell_x=default_shape(design)['electronics']['battery']['x']
    shift=Pos(cell_x,y,0)*Rot(Z=-90)
    lid=shift*parts['lid']
    base=(base-placed(blank-frame,'right',shift)).fuse(*placed(frame-blank,'right',shift).solids())
    # Omit the tops of the terminal towers for the reduced-span unpowered trial.
    base=base & block(x0,x1,lo,hi,0,h-1.85)
    top,base,motion=install(top,base,base,'right',t,2,None)
    empty(base,lid,'slide lid obstructed')
    empty(base,top,'case interference')
    # Probe just the material in the middle of the actual moving rail.
    strip=base & block(x0+r,x0+r+2,y+12,y+20,0,HEAD)
    pressed=Pos(X=.4)*strip
    if overlap(pressed,lid)<1e-6:
        raise ValueError('lid does not block transverse retraction')
    no_edge=lid-block(x0,x0+r+2.6,y+11,y+21,-1,HEAD)
    empty(pressed,no_edge,'contact is not on the rigid lip of the lid')
    empty(placed(parts['service'],'right',shift),base,'hatch access blocked')
    for pose,s in release(motion):
        empty(top,pose*motion['rigid'],'fixed section blocked')
        head=bend(x0+r+t/2,y+16,s)*motion['head']
        for dx,dy in product((-GUIDE,GUIDE),repeat=2):
            empty(top,pose*Pos(dx,dy)*head,'rail tip blocked')
    return Pos(Z=h)*Rot(X=180)*top,base


if __name__=='__main__':
    with fresh_output(ROOT/'generated/rail-trial') as out:
        for name,part in zip(('upper-roof-down','bottom'),coupon()):
            save(check_solid(part,None,settings(ROOT/'design')),out/('c4-rail-'+name))
