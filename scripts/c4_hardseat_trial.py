"""Offline #81 fit screen: two fixed hooks and one side release, no AA rail."""
from itertools import product
from math import degrees

from build123d import Compound, Cylinder, Face, Plane, Pos, Rot, Wire, extrude

from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.candidate import (default_shape, electronics_placement, manual_outlines,
                               shape_dimensions, validate_shape)
from scripts.case_outline import case_plan
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection

# Trial dimensions only. Both assembly and removal use a finger on the
# button; the shoulders are horizontal, not snap-over ramps.
PUSH, SPAN = 2.30, 32
BUTTON_Y, FIXED_Y = -50, (-17.8, -84.8)
FACE = 3.6
XY_SAMPLE = .15  # Registration offsets, not measured print tolerances.


def catch(mobile):
    a, b, half, high = (2.5, 4.1, 4, 6) if mobile else (2.16, 3.6, 2.5, 5.2)
    gap = .65 if mobile else .18
    # Split the unsupported first layer of the toe. Keep the seating
    # height and give the leading flat extra clearance into the window.
    # Neither bearing relies on the intervening 45-degree slope.
    nose, step = (.50, .4) if mobile else (.80, .2)
    land = 1.50
    shoulder = min(a, 2.20)
    profile = [(a,0), (b,0), (b,high), (nose,high), (nose,FACE+step),
               (land-step,FACE+step), (land,FACE), (shoulder,FACE)]
    if a > shoulder:
        profile.append((a,FACE-(a-shoulder)))
    wire = Wire.make_polygon([(x,-half,z) for x,z in profile], close=True)
    tooth = extrude(Face(wire), amount=2*half, dir=(0,1,0))
    window = block(-.1,2.12,-half-gap,half+gap,FACE-.2,high+.4)
    # Two 45-degree ribs flank a flat bearing face. Leave 1.68 mm of
    # continuous shell across their reliefs for the roof-down bridge.
    for y in (-half, half-1):
        rib = [(1.9,y,FACE), (a,y,FACE-(a-1.9)), (a,y,FACE)]
        tooth += extrude(Face(Wire.make_polygon(rib,close=True)), amount=1, dir=(0,1,0))
        window += block(1.68,2.12,y-gap,y+1+gap,1.1,FACE)
    if not mobile:
        # Only flare the cavity-side mouth. Retain the blind-side guide and
        # the complete horizontal bearing ledge under each fixed toe.
        for sign in (-1,1):
            y = sign*(half+gap)
            lip = [(1.5,y,FACE-.2),(2.12,y,FACE-.2),(2.12,y+sign*.62,FACE-.2)]
            window += extrude(Face(Wire.make_polygon(lip,close=True)), amount=high-FACE+.6, dir=(0,0,1))
    return tooth.clean(), window.clean()


def end_profile(points, lo, hi):
    wire = Wire.make_polygon([(lo,y,z) for y,z in points], close=True)
    return extrude(Face(wire), amount=hi-lo, dir=(1,0,0))


def install(upper, bottom, outside, side, floor, wall, trial):
    """Same inputs as c4_latch.fasten, not selected in the standard generator."""
    bb = outside.bounding_box()
    if abs(bb.size.X-150.574) > .01 or floor != 1.2 or wall != 2:
        raise ValueError('unmodified C4 only')
    x0,x1,s = (bb.min.X,bb.max.X,1) if side == 'right' else (bb.max.X,bb.min.X,-1)

    def place(p, y=BUTTON_Y, outer=False):
        if (s>0) == outer:
            p = p.mirror(Plane.YZ)
        return Pos(x1 if outer else x0,y)*p

    tip,window = catch(False)
    anchors = []
    for y in FIXED_Y:
        tab = place(tip,y)
        anchors.append(tab)
        upper -= place(window,y)
        bottom += tab
    # Rigid datums opposite both fixed shanks. Do not preload the button.
    for y in (-14.5,-68):
        bottom += place(block(2.18,4,-2.5,2.5,0,3.6),y,True)

    tip,window = catch(True)
    upper -= place(window,outer=True)
    # The 45-degree shoe arrests upward flex of the nose. It moves sideways
    # over the entire release stroke; it is not the case retention face.
    shoe = end_profile([(-6.15,0),(-3.5,0),(-3.5,3.35),(-4,3.35),(-6.15,1.2)],2.5,4.1)
    head = place(tip+shoe,outer=True)
    slot = block(1.2,7,-6.55,SPAN,-.1,1.3) + block(6.8,7.3,-6.55,0,-.1,1.3)
    for x,r in ((1.85,.65),(5.55,1.45)):
        slot += Pos(x,SPAN,.6)*Cylinder(r,2)
    bottom -= place(slot,outer=True)
    rest = end_profile([(-9,0),(-6.55,0),(-6.55,1.2),(-4.4,3.35),(-4.4,5),(-9,5)],2.3,7.3)
    stop = place(block(7.3,9,-8,0,0,4.8)+rest,outer=True)
    bottom += stop
    blade = block(2.5,4.1,3.5,SPAN+2,0,6)
    # Full-depth filleted slot end in the XY plane.
    heel = block(2.3,7,SPAN,SPAN+4,0,6)
    heel -= slot + Pos(5.55,SPAN,3)*Cylinder(1.45,7) + Pos(1.85,SPAN,3)*Cylinder(.65,7)
    bottom += place(blade+heel,outer=True)
    envelope = place(block(2.5,6.9,3.5,SPAN+2,0,6),outer=True)
    return upper.clean(), (bottom+head).clean(), dict(
        pivot=x0, sign=s, z=floor, x=x1-s*3.3, fixed=anchors, stop=stop,
        rigid=Compound(children=[bottom.clean(),envelope]), head=head)


def bent(m, push):
    # Prescribed small-angle deflection, not a release-force calculation.
    x,s = m['x'],m['sign']
    return (Pos(x-s*push,BUTTON_Y+.6*push*push/SPAN)*Rot(Z=degrees(-s*1.5*push/SPAN))
            *Pos(-x,-BUTTON_Y)*m['head'])


def poses(m):
    x,s,h = m['pivot'],m['sign'],m['z']
    for i in range(7):
        yield Pos(), PUSH*i/6
    # Lift clear of the lip before withdrawing both hooks together.
    x -= .2*s
    for angle in (.25,.5,.75,1,1.25,1.5,1.75,1.9,2.05):
        pose = Pos(x,0,h)*Rot(Y=s*angle)*Pos(-x,0,-h)
        yield pose, PUSH
    for delta in (.25,.5,.75,1,1.25,1.35):
        yield Pos(s*delta,0,0)*pose, PUSH
    for i in range(1,5):
        yield Pos(s*delta,0,0)*pose, PUSH*(1-i/4)
    for down in (.5,1,2,5,10,20):
        yield Pos(s*delta,0,-down)*pose, 0


def coupon(design=ROOT/'design'):
    data = default_shape(design)
    parts,_ = validate_shape(data,design)
    case = read_yaml(design/'case.yaml')
    e = {**read_yaml(design/'electronics.yaml')['c4_placement'], **electronics_placement(data)}
    d = shape_dimensions(data['dimensions'],design)
    plan = case_plan(parts,case['mirror_axis_mm'],d,e,case,manual_outlines(data))
    x0,_,x1,_ = plan['outer'].bounds
    t = read_yaml(design/'orbit40-test.yaml')['sensor_case_floor_mm']
    if abs(e['battery']['y']+BUTTON_Y) > .01:
        raise ValueError('unmodified C4 battery placement required')
    lo,hi,h = BUTTON_Y-45,BUTTON_Y+44,9.6

    def rect(inset, z0, z1):
        return block(x0+inset,x1-inset,lo+inset,hi-inset,z0,z1)

    frame = rect(0,t,h)-rect(d['wall'],0,h-1.4)-rect(5,0,h+1)
    base = rect(0,0,t)-block(x0+6,x1-11,lo+6,hi-6,-1,t+1)
    upper,bottom,m = install(frame,base,base,'right',t,d['wall'],case['mechanical_trial'])
    empty(upper,bottom,'closed coupon binds')
    for pose,push in poses(m):
        tip = bent(m,push)
        empty(tip,m['stop'],'release stop too early')
        for dx,dy in [(0,0), *product((-XY_SAMPLE,XY_SAMPLE),repeat=2)]:
            for part in (*m['rigid'].children,tip):
                empty(upper,pose*Pos(dx,dy)*part,'coupon removal binds')
    # A lateral offset can enter the lead-in but must still hit the hard
    # datum if it has not centred before the floor closes.
    for dy in (-.25,.25):
        for tab in m['fixed']:
            empty(upper,Pos(.85,dy)*tab,'fixed hook mouth binds')
            if volume_intersection(upper,Pos(Y=dy)*tab) < .01:
                raise ValueError('fixed hook lost its lateral datum')
    # Project only horizontal lands just inside the ledge. A collision
    # on a ramp is not proof that a partially returned button will hold.
    seats = [(tab, FACE) for tab in (*m['fixed'], m['head'])]
    for tab, z in [*seats, (bent(m,.8), FACE+.4)]:
        lands = [f for f in tab.faces()
                 if f.normal_at().Z < -.999999 and abs(f.center().Z-z) < 1e-6]
        for dx,dy in product((-XY_SAMPLE,XY_SAMPLE),repeat=2):
            probe = Pos(dx,dy,FACE-.3-z)
            if sum((probe*f & upper).area for f in lands) < .5:
                raise ValueError('lost horizontal retaining face')
    for probe in (bent(m,2.5), Pos(Z=.45)*m['head']):
        if volume_intersection(probe,m['stop']) < 1e-6:
            raise ValueError('missing travel stop or shoe')
    # An exact axis flip keeps shared bed vertices at Z=0 in binary STL.
    # Rot(X=180) left different near-zero roundoff on adjoining faces.
    roof_down = Plane(origin=(0,0,h), x_dir=(1,0,0), z_dir=(0,0,-1)).location
    return roof_down*upper,bottom


if __name__ == '__main__':
    with fresh_output(ROOT/'generated/cad/hard-seat-trial') as out:
        for label,part in zip(('upper-roof-down','bottom'),coupon()):
            save(check_solid(part,None,settings(ROOT/'design')),out/('c4-rigid-seat-'+label))
