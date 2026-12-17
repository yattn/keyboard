"""Per-half C4 schematics and provisional routing; deliberately no production outputs."""
import argparse
from hashlib import sha256
import json
import math
import shutil
import subprocess
from pathlib import Path
import uuid
import xml.etree.ElementTree as ET

import pcbnew as pcb

from scripts import pcb_bmp, pcb_power, pcb_preview, pcb_routes, pcb_view
from scripts.cad_output import design_hashes, pcb_geometry, shape_digest

ROOT = Path(__file__).resolve().parents[1]
LIB = Path("/usr/share/kicad")
C4_LIB = ROOT/"pcb/C4.pretty"
MX = "SW_Hotswap_Kailh_MX_1.00u"
DIODE = "D_SOD-123"
DPAD_TRIAL = "SW_Carbon_Comb_Trial"
FPC = "GT-F0501SR10-06S1101"
AA_FP = "JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal"
AA_PART = "SM02B-SRSS-TB"
AA_SYMBOL = "Connector_Generic_MountingPin:Conn_01x02_MountingPin"
# J201 on the right carrier, not the opposite end of the same-side FPC.
PAW = {"1": "GND", "2": "PAW_SCLK", "3": "PAW_SDIO", "4": "PAW_MOTION",
       "5": "PAW_CS", "6": "PAW_POWER", "MP": "GND"}


def uid(side, name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"c4-matrix/{side}/{name}"))


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def library_symbol(library, name):
    # Embed the project and stock library definitions; no duplicate symbol source.
    directory = ROOT/"pcb" if library == "C4" else LIB/"symbols"
    lines = (directory/f"{library}.kicad_sym").read_text().splitlines()
    first = next(i for i, line in enumerate(lines) if line.lstrip() == f'(symbol "{name}"')
    indent = lines[first].split("(", 1)[0]
    last = next(i for i in range(first+1, len(lines)) if lines[i] == indent+")")
    block = "\n".join(lines[first:last+1])
    return block.replace(f'(symbol "{name}"', f'(symbol "{library}:{name}"', 1)


def schematic(side, data, path, *, dpad_trial=False):
    root = uid(side, "root")
    project = path.stem
    entries = [f'(kicad_sch (version 20250114) (generator "c4") (uuid "{root}") (paper "A3")',
               f'(title_block (title "C4 {side} / circuit draft - do not fabricate or power"))',
               '(lib_symbols', library_symbol("C4", "BMP_Boost"),
               library_symbol("Device", "D_Small"), library_symbol("Switch", "SW_Push"),
               library_symbol(*AA_SYMBOL.split(":")), library_symbol("Switch", "SW_SPDT"),
               library_symbol("power", "PWR_FLAG")]
    if side == "right":
        entries.append(library_symbol("C4", "PAW_FPC"))
    entries.append(")")
    expected = {}

    def wire(x1, x2, y, key, y2=None):
        end = y if y2 is None else y2
        entries.append(f'(wire (pts (xy {x1:.2f} {y:.2f}) (xy {x2:.2f} {end:.2f})) '
                       f'(stroke (width 0) (type default)) (uuid "{uid(side,key)}"))')

    def port(net, x1, x2, y, key):
        # Label at x1, the free end of the wire. Point text towards the pin.
        wire(x1, x2, y, key)
        angle, align = (0, "left") if x1 < x2 else (180, "right")
        entries.append(f'(label {quote(net)} (at {x1:.2f} {y:.2f} {angle}) '
                       f'(effects (font (size 1.27 1.27)) (justify {align} bottom)) (uuid "{uid(side,key+"label")}"))')

    def note(x, y, text, size=1.52):
        entries.append(f'(text {quote(text)} (at {x} {y} 0) (effects (font (size {size} {size})) '
                       f'(justify left)) (uuid "{uid(side, (x, y))}"))')

    def symbol(lib, ref, value, footprint, x, y, angle, pins, at=None, *, in_bom=True):
        yes_no = "yes" if in_bom else "no"
        entries.append(f'(symbol (lib_id "{lib}") (at {x:.2f} {y:.2f} {angle}) '
                       f'(unit 1) (exclude_from_sim no) (in_bom {yes_no}) (on_board yes) (dnp no) '
                       f'(uuid "{uid(side,ref)}")')
        tx, ty = at or (x, y-5.08)
        for i, (name, val) in enumerate((("Reference", ref), ("Value", value), ("Footprint", footprint))):
            hide = "(hide yes)" if name == "Footprint" else ""
            entries.append(f'(property "{name}" {quote(val)} (at {tx:.2f} {ty+i*2.54:.2f} 0) '
                           f'(effects (font (size 1.00 1.00)) {hide}))')
        if lib == "C4:PAW_FPC":
            url = pcb.FootprintLoad(str(C4_LIB), FPC).GetFieldText("Datasheet")
            entries.append(f'(property "Datasheet" {quote(url)} (at {x} {y} 0) '
                           f'(effects (font (size 1 1)) (hide yes)))')
        for pin, net in pins.items():
            entries.append(f'(pin "{pin}" (uuid "{uid(side,ref+":"+pin)}"))')
            expected[(ref,pin)] = net
        entries.append(f'(instances (project "{project}" (path "/{root}" (reference "{ref}") (unit 1)))))')

    note(25.4, 17.78, f"C4   /   {side.upper()}   /   {len(data['inputs'])} INPUTS", 2.54)
    for index, item in enumerate(data["inputs"], 1):
        # Each cell is shown as ROW -> diode A/K -> switch -> COL.
        # Common labels preserve the actual sparse matrix, not visual grid wiring.
        x = 38.10+83.82*((index-1)//13)
        y = 30.48+17.78*((index-1)%13)
        n = item["nets"]
        d, sw = f"D{index}", f"SW{index}"
        symbol("Device:D_Small", d, "D_Small", f"Diode_SMD:{DIODE}", x, y, 180,
               {"1": n["diode_cathode"], "2": n["diode_anode"]})
        footprint = MX if item["switch"] == "mx" else DPAD_TRIAL if dpad_trial else None
        symbol("Switch:SW_Push", sw, item["id"], f"C4:{footprint}" if footprint else "",
               x+22.86, y, 0, {"1": n["switch_a"], "2": n["switch_b"]}, in_bom=item["switch"] != "rubber")
        port(n["diode_anode"], x-12.70, x-2.54, y, d+"row")
        port(n["diode_cathode"], x+2.54, x+17.78, y, d+"junction")
        port(n["switch_b"], x+38.10, x+27.94, y, sw+"col")

    note(200.66, 17.78, "BMP BOOST   /   2 x 13", 2.54)
    note(200.66, 25.4, "USB-C on module only. 5V and VCC not routed.")
    bmp = pcb_bmp.connections(data)
    symbol("C4:BMP_Boost", "U1", "BMP_Boost", "C4:BMP_Boost", 246.38, 76.2, 0,
           {str(pin): bmp.get(pin) for pin in range(1, 27)}, (246.38, 38.1))
    for direction, pins in zip((-1, 1), pcb_bmp.ROWS):
        x, end = 246.38+direction*22.86, 246.38+direction*45.72
        for row, pin in enumerate(pins):
            y = 45.72+5.08*row
            if pin in bmp:
                port(bmp[pin], end, x, y, f"U1port{pin}")
            else:
                entries.append(f'(no_connect (at {x:.2f} {y:.2f}) (uuid "{uid(side,f"nc{pin}")}"))')

    if side == "right":
        note(312.42, 17.78, "PAW3222   /   MODULE FPC", 2.54)
        note(312.42, 25.4, "6 pins, same-side contacts. Check continuity first.")
        note(312.42, 31.75, "J201.1 to module 6, J201.6 to module 1.")
        symbol("C4:PAW_FPC", "J201", FPC, f"C4:{FPC}", 365.76, 76.2, 0, PAW, (365.76, 50.8))
        for i, (pin, net) in enumerate(PAW.items()):
            port(net, 322.58, 350.52, 60.96+5.08*i, f"J201pin{pin}")
        note(312.42, 106.68, "P0.08 supply candidate only, NOT guaranteed 3.3 V.")
        note(312.42, 113.03, "Verify voltage levels, inrush and backfeed.")

    note(200.66, 130.81, "AA POWER   /   USB STARTUP", 2.54)
    power = pcb_power.connections(side)
    sw, on, off = pcb_power.SWITCH[side]
    jack = pcb_power.BATTERY[side]
    symbol(AA_SYMBOL, jack, AA_PART, f"Connector_JST:{AA_FP}", 266.70, 160.02, 0,
           {p: power[jack, p] for p in ("1", "2", "MP")}, (278.13, 156.21))
    note(271.78, 168.91, "External AA: pin 1 +, pin 2 isolated return")
    symbol("Switch:SW_SPDT", sw, "K3-1280S-F1", "C4:SW_K3-1280S-F1", 232.41, 185.42, 0,
           {p: power[sw, p] for p in ("1", "2", "3")}, (232.41, 173.99))
    ret_y, boot_y = (182.88, 187.96) if on == "1" else (187.96, 182.88)
    port("BAT+", 246.38, 261.62, 160.02, "bat")
    port("BAT_NEG", 246.38, 261.62, 162.56, "battery_return")
    port("GND", 287.02, 266.70, 170.18, "mount")
    wire(266.70, 266.70, 167.64, "mount_drop", 170.18)
    port("BAT_NEG", 254.00, 237.49, ret_y, "return")
    port("BOOT", 254.00, 237.49, boot_y, "boot")
    port("GND", 208.28, 227.33, 185.42, "gnd")
    # The cell and switch have passive pins. Identify the AA source and switched
    # return for ERC only; these flags do not supply or qualify the sensor rail.
    for ref, x, y in (("#FLG01", 246.38, 160.02), ("#FLG02", 208.28, 185.42)):
        entries.append(f'(symbol (lib_id "power:PWR_FLAG") (at {x} {y} 0) (unit 1) '
                       f'(in_bom no) (on_board no) (uuid "{uid(side,ref)}") '
                       f'(property "Reference" "{ref}" (at {x} {y} 0) (effects (font (size 1 1)) (hide yes))) '
                       f'(property "Value" "PWR_FLAG" (at {x} {y-3.81:.2f} 0) (effects (font (size 1 1)))) '
                       f'(pin "1" (uuid "{uid(side,ref+":1")}")) '
                       f'(instances (project "{project}" (path "/{root}" (reference "{ref}") (unit 1)))))')
    note(304.8, 147.32, f"ON   2-{on}   AA return closed; BOOT open.")
    note(304.8, 154.94, f"OFF   2-{off}   AA return open; BOOT low.")
    note(304.8, 162.56, "Cold USB startup in OFF selects bootloader.")
    note(304.8, 170.18, "OFF does not disconnect USB or AA positive.")
    note(200.66, 213.36, "DRAFT ONLY   /   DO NOT FABRICATE OR APPLY POWER", 2.03)
    note(200.66, 220.98, "Verify AA polarity, insulation, switch orientation and USB priority / reverse current.")
    note(200.66, 228.60, "Independent supply on each half. Host USB HID on the right; USB service on either half.")
    if dpad_trial:
        note(200.66, 236.22, "D-pad carbon contact pattern: photo-estimate trial, not qualified.")
    path.write_text("\n".join(entries)+")\n", encoding="utf-8")
    return expected


def verify_schematic(path, expected):
    netlist = path.with_suffix(".xml")
    subprocess.run(["kicad-cli","sch","export","netlist","--format","kicadxml",
                    "--output",str(netlist),str(path)], check=True)
    actual = {}
    xml = ET.parse(netlist)
    for net in xml.getroot().find("nets"):
        nodes = net.findall("node")
        name = net.attrib["name"].lstrip("/")
        if len(nodes) == 1:
            if not nodes[0].attrib.get("pintype", "").endswith("+no_connect"):
                raise ValueError(f"{path.name}: open net {name}")
            name = None
        for node in nodes:
            actual[(node.attrib["ref"], node.attrib["pin"])] = name
    if actual != expected:
        raise ValueError(f"{path.name}: wrong KiCad netlist; missing={set(expected.items())-set(actual.items())}, "
                         f"extra={set(actual.items())-set(expected.items())}")
    print(f"{path.name}: {len(actual)} symbol pins match the draft")
    return xml


def verify_carrier(side, data, xml):
    """Check the actual connector-to-connector paths and the two MP solder tabs."""
    pcb_bmp.verify(xml, data)
    pins = {}
    for net in xml.getroot().find("nets"):
        for n in net.findall("node"):
            pins[n.get("ref"), n.get("pin")] = net.attrib["code"]
    pcb_power.verify_isolation(side, pins)
    sw = pcb_power.SWITCH[side][0]
    footprints = [(sw, "SW_K3-1280S-F1", ["1", "2", "3"])]
    jack = pcb_power.BATTERY[side]
    fp = pcb.FootprintLoad(str(LIB/"footprints"/"Connector_JST.pretty"), AA_FP)
    if (fp is None or xml.findtext(f"./components/comp[@ref='{jack}']/footprint") != f"Connector_JST:{AA_FP}"
            or sorted(p.GetNumber() for p in fp.Pads()) != ["1", "2", "MP", "MP"]):
        raise ValueError(f"{side}: wrong AA connector footprint")
    if side == "right":
        footprints.append(("J201", FPC, ["1", "2", "3", "4", "5", "6", "MP", "MP"]))
    for i, item in enumerate(data["inputs"], 1):
        row, col = data["rows"][item["row"]][0], data["columns"][item["column"]][0]
        if (pins["U1", str(row)] != pins[f"D{i}", "2"]
                or pins[f"D{i}", "1"] != pins[f"SW{i}", "1"]
                or pins["U1", str(col)] != pins[f"SW{i}", "2"]):
            raise ValueError(f"{side}: broken matrix connection at SW{i}")
    for ref, part, expected in footprints:
        fp = pcb.FootprintLoad(str(C4_LIB), part)
        if (fp is None or xml.findtext(f"./components/comp[@ref='{ref}']/footprint") != f"C4:{part}"
                or sorted(p.GetNumber() for p in fp.Pads() if p.GetNumber()) != expected):
            raise ValueError(f"{side}: wrong pads or footprint for {ref}")


def point(x, y):
    return pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y))


def placement(side, data, xml, edges, thickness, path, routed, *, dpad, trial, review=False):
    board = pcb.BOARD()
    board.GetDesignSettings().SetBoardThickness(pcb.FromMM(thickness))
    if trial:
        board.GetTitleBlock().SetTitle("C4 D-pad electrodes / trial only - do not fabricate or power")
    for pts in edges:
        edge = pcb.PCB_SHAPE(board)
        if len(pts) == 2:
            edge.SetShape(pcb.SHAPE_T_SEGMENT)
            edge.SetStart(point(*pts[0]))
            edge.SetEnd(point(*pts[1]))
        else:
            edge.SetShape(pcb.SHAPE_T_ARC)
            edge.SetArcGeometry(*(point(*p) for p in pts))
        edge.SetWidth(pcb.FromMM(.05))
        edge.SetLayer(pcb.Edge_Cuts)
        board.Add(edge)

    # Use KiCad's verified netlist, including explicit no-connect flags on U1.
    pins = {}
    for net in xml.getroot().find("nets"):
        for node in net.findall("node"):
            pins.setdefault(node.get("ref"), {})[node.get("pin")] = net.attrib["name"]
    nets = {}
    sensor_xy = data["fpc_connector_xy_mm"] if data["sensor"] else None
    names = {n for terminals in pins.values() for n in terminals.values()}
    for name in sorted(names):
        net = pcb.NETINFO_ITEM(board, name)
        board.Add(net)
        nets[name] = net

    expected = {}

    def add(lib, name, ref, value, x, y, angle, back=False):
        pad_nets = pins[ref]
        directory = C4_LIB if lib=="C4" else LIB/"footprints"/f"{lib}.pretty"
        fp = pcb.FootprintLoad(str(directory), name)
        if fp is None:
            raise ValueError(f"missing footprint {lib}:{name}")
        fp.SetFPID(pcb.LIB_ID(lib,name))
        fp.SetReference(ref)
        if name == MX:
            fp.SetExcludedFromPosFiles(True)  # Top key datum, underside socket.
        fp.SetValue(value)
        fp.SetPosition(point(x,y))
        # KiCad 9 FOOTPRINT::Flip calls GetBoard()->FlipLayer().
        # Register the footprint before invoking board-dependent methods.
        board.Add(fp)
        if back:
            fp.Flip(fp.GetPosition(), False)
        # B.Cu with USB or lever facing the same -Y direction, not backwards.
        fp.SetOrientationDegrees((180 if back else 0)-angle)
        pads = [pad for pad in fp.Pads() if pad.GetNumber()]
        if {pad.GetNumber() for pad in pads} != pad_nets.keys():
            raise ValueError(f"{ref}: unexpected pad numbers")
        for pad in pads:
            pad.SetNet(nets[pad_nets[pad.GetNumber()]])
        expected[ref] = sorted((pad.GetNumber(), pad_nets[pad.GetNumber()]) for pad in pads)

    count = 0
    electrodes = {}
    for index, item in enumerate(data["inputs"], 1):
        if item["switch"] == "rubber":
            # The rib bounds the underside diode; only its top-side switch
            # pattern and the branches to those pads depend on the actual pill.
            direction = item["id"].rsplit("_", 1)[1].lower()
            x, y = dpad["contact_centers_xy_mm"][direction]
            angle = dpad["angle_deg"]+{"up": 0, "down": 180, "left": -90, "right": 90}[direction]
            a = math.radians(angle)
            add("Diode_SMD", DIODE, f"D{index}", "D_Small",
                x-6*math.cos(a), y-6*math.sin(a), angle, back=True)
            electrodes[f"SW{index}"] = (item["id"], x, y, angle)
            continue
        p = item["placement"]
        x, y, angle = p["x"], p["y"], p["angle"]
        add("C4", MX, f"SW{index}", item["id"], x, y, angle)
        # Keep the SOD-123 cathode in line with MX.1 on the underside, below the pegs.
        a = math.radians(angle)
        add("Diode_SMD", DIODE, f"D{index}", "D_Small",
            x-5.5*math.cos(a)-3.3*math.sin(a), y-5.5*math.sin(a)+3.3*math.cos(a), angle+180, back=True)
        count += 1
    c = data["controller"]
    add("C4", "BMP_Boost", "U1", "BMP_Boost", c["x"], c["y"], c["angle"], back=True)
    add("C4", "SW_K3-1280S-F1", pcb_power.SWITCH[side][0], "K3-1280S-F1",
        *data["power_switch_xy_mm"], 0, back=True)
    if sensor_xy is not None:
        # C4 top-side mount and +Y entry toward the sensor cutout, at the CAD datum.
        add("C4", FPC, "J201", FPC, *sensor_xy, 0)
    jack = pcb_power.BATTERY[side]
    c = data["battery_connector"]
    add("Connector_JST", AA_FP, jack, AA_PART, c["x"], c["y"], c["angle"], back=True)
    fingerprints = []
    if routed:
        fingerprints.append(pcb_routes.route(board, side, edges, review=review))
    if trial:
        for ref, args in electrodes.items():
            add("C4", DPAD_TRIAL, ref, *args)
        fingerprints.append(pcb_routes.route(board, side, edges,
                            dpad_footprint=C4_LIB/f"{DPAD_TRIAL}.kicad_mod", review=review))
    omitted = [] if trial else list(electrodes)
    unplaced = sorted(pins.keys() - expected.keys())
    if unplaced != sorted(omitted):
        raise ValueError(f"{side}: unexpected unplaced symbols: {unplaced}")
    print(f"{path.name}: save {len(expected)} footprints", flush=True)
    pcb.SaveBoard(str(path), board)
    print(f"{path.name}: reload", flush=True)
    reloaded = pcb.LoadBoard(str(path))
    items = list(reloaded.GetFootprints())
    footprints = {fp.GetReference(): fp for fp in items}
    if len(items) != len(expected) or footprints.keys() != expected.keys():
        raise ValueError("footprint round-trip mismatch")
    # Retain duplicated pad numbers (two grounded J201 mounting tabs).
    for ref, fp in footprints.items():
        actual = sorted((p.GetNumber(), p.GetNetname()) for p in fp.Pads() if p.GetNumber())
        if actual != expected[ref]:
            raise ValueError(f"{ref}: unexpected pad nets")
    # Top view: switch lever faces -Y, FPC entry faces +Y. Check the saved
    # copper side and pin order even for edited boards without a routing hash.
    sw = footprints[pcb_power.SWITCH[side][0]]
    pads = sorted((p for p in sw.Pads() if p.GetNumber()), key=lambda p: p.GetPosition().x)
    if (sw.GetPosition() != point(*data["power_switch_xy_mm"])
            or sw.GetOrientationDegrees() % 360 != 180 or sw.GetLayer() != pcb.B_Cu
            or [p.GetNumber() for p in pads] != ["3", "2", "1"]
            or any(not p.IsOnLayer(pcb.B_Cu) or p.IsOnLayer(pcb.F_Cu)
                   or p.GetPosition().y <= sw.GetPosition().y for p in pads)):
        raise ValueError(f"{side}: power switch placement or pin order changed")
    fp = footprints[jack]
    sign = 1 if side == "right" else -1
    pads = {p.GetNumber(): p for p in fp.Pads() if p.GetNumber() != "MP"}
    if (fp.GetLayer() != pcb.B_Cu or fp.GetPosition() != point(c["x"], c["y"])
            or fp.GetOrientationDegrees() % 360 != (180-c["angle"]) % 360
            or any(not p.IsOnLayer(pcb.B_Cu) or p.IsOnLayer(pcb.F_Cu) for p in fp.Pads())
            or pads["1"].GetPosition() != point(c["x"]+sign*2, c["y"]+sign*.5)
            or pads["2"].GetPosition() != point(c["x"]+sign*2, c["y"]-sign*.5)
            or sorted((p.GetPosition().x, p.GetPosition().y) for p in fp.Pads() if p.GetNumber()=="MP")
                != sorted((point(c["x"]-sign*1.875,c["y"]+dy).x,
                           point(c["x"]-sign*1.875,c["y"]+dy).y) for dy in (-1.8,1.8))):
        raise ValueError(f"{side}: AA connector position, polarity or mounting tabs changed")
    if sensor_xy is not None:
        fp = footprints["J201"]
        pads = sorted((p for p in fp.Pads() if p.GetNumber() != "MP"), key=lambda p: p.GetPosition().x)
        if (fp.GetPosition() != point(*sensor_xy) or fp.GetOrientationDegrees() != 0
                or fp.GetLayer() != pcb.F_Cu
                or any(not p.IsOnLayer(pcb.F_Cu) or p.IsOnLayer(pcb.B_Cu) for p in fp.Pads())
                or [p.GetNumber() for p in pads] != ["1", "2", "3", "4", "5", "6"]
                or any(p.GetPosition().y >= fp.GetPosition().y for p in pads)):
            raise ValueError("J201: placement or pin order no longer matches the CAD datum")
    drc_path = path.with_suffix(".drc.json")
    check = None
    if routed:
        subprocess.run(["kicad-cli", "pcb", "drc", "--all-track-errors", "--severity-all",
                        "--schematic-parity", "--format", "json", "-o", str(drc_path), str(path)], check=True)
        drc = json.loads(drc_path.read_text())
        parity = drc["schematic_parity"]
        # Only the explicitly unplaced schematic parts are absent, never filter net conflicts.
        if (drc["violations"] or drc["unconnected_items"] or len(parity) != len(unplaced)
                or any(v["type"] != "missing_footprint" for v in parity)):
            if review:
                print(json.dumps(drc, ensure_ascii=False, indent=2), flush=True)
            raise ValueError(f"{side}: PCB verification failed; see {drc_path}")
        if trial:
            pcb_routes.verify_contacts(reloaded, data["inputs"], dpad)
        pcb_preview.verify(path, reloaded, footprints, unplaced, MX, set(electrodes))
        check = {"violations": len(drc["violations"]), "unconnected": len(drc["unconnected_items"])}
        if review:
            for name, fingerprint in fingerprints:
                print(f"VERIFIED ROUTE CANDIDATE {name}: {fingerprint}", flush=True)
    else:
        drc_path.unlink(missing_ok=True)  # Never display a previous routed board's result.
    return count, unplaced, {**pcb_view.board_view(reloaded), "drc": check,
                            "unplaced": unplaced}, pcb_bmp.antenna_copper(reloaded, routed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", type=Path, default=ROOT/"generated/c4-dpad")
    parser.add_argument("--plan", type=Path, default=ROOT/"generated/pcb-plan")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/pcb-draft")
    parser.add_argument("--review-routes", action="store_true",
                        help="Review changed copper with full ERC/DRC in a separate non-production directory")
    parser.add_argument("--dpad-trial", action="store_true",
                        help="Generate the photo-estimate D-pad trial separately from the PCB viewer")
    args = parser.parse_args()
    plan = json.loads((args.plan/"matrix.json").read_text())
    cad = args.integration
    cad_report = (cad/"integration-report.json").read_bytes()
    geometry = json.loads(cad_report)
    source = (cad/"keyboard-shape.json").read_bytes()
    shape = json.loads(source)
    if (geometry["asset_sha256"]["keyboard-shape.json"] != sha256(source).hexdigest()
            or geometry["design_sha256"] != design_hashes(ROOT/"design")
            or plan["design_sha256"] != geometry["design_sha256"]
            or plan["shape_sha256"] != shape_digest(shape)):
        raise ValueError("Matrix, CAD and design must be generated from the same input")
    # Require the same CAD input above even if only the display settings differ.
    registered = json.loads((ROOT/"design/keyboard-shape.json").read_text())
    routed = pcb_geometry(shape) == pcb_geometry(registered)
    if args.dpad_trial and (not routed or args.output.resolve() != ROOT/"generated/pcb-draft"):
        parser.error("--dpad-trial requires the registered PCB geometry and uses generated/dpad-pcb-trial")
    if args.review_routes:
        if not routed or args.output.resolve() != ROOT/"generated/pcb-draft":
            parser.error("route review requires the registered geometry and uses a separate output")
        out = ROOT/"generated"/("dpad-route-review" if args.dpad_trial else "pcb-route-review")
    else:
        out = ROOT/"generated/dpad-pcb-trial" if args.dpad_trial else args.output
    out.mkdir(parents=True, exist_ok=True)
    # Never publish a previous successful pair after a failed rebuild.
    (out/"pcb-view.json").unlink(missing_ok=True)
    (out/"report.json").unlink(missing_ok=True)
    # Include the attributed footprint for standalone artifact inspection.
    trial_file = f"{DPAD_TRIAL}.kicad_mod"
    if not args.dpad_trial and (out/"C4.pretty"/trial_file).exists():
        raise ValueError("Trial footprint in standard PCB output; use a clean directory")
    ignore = None if args.dpad_trial else shutil.ignore_patterns(trial_file)
    shutil.copytree(C4_LIB, out/"C4.pretty", dirs_exist_ok=True, ignore=ignore)
    for name in ("LICENSE-KiSwitch-MIT", "LICENSE-BMP-MIT", "C4.kicad_sym", "README.md",
                 "paw-right.md"):
        shutil.copyfile(ROOT/"pcb"/name, out/name)
    major = pcb.GetBuildVersion().split(".")[0]
    for kind, ext, var, libs in (("fp", "pretty", "FOOTPRINT", ["Diode_SMD", "Connector_JST"]),
                                 ("sym", "kicad_sym", "SYMBOL", ["Device", "Switch", "power", "Connector_Generic_MountingPin"])):
        paths = {"C4": f"${{KIPRJMOD}}/C4.{ext}"}
        for lib in libs:
            paths[lib] = f"${{KICAD{major}_{var}_DIR}}/{lib}.{ext}"
        entries = [f'(lib (name "{lib}") (type "KiCad") (uri "{uri}") (options "") (descr ""))'
                   for lib, uri in paths.items()]
        (out/f"{kind}-lib-table").write_text(f'({kind}_lib_table (version 7) {" ".join(entries)})\n')
    report = {"status": "preliminary-not-for-manufacture", "routed": routed, "sides": {},
              "cad_report_sha256": sha256(cad_report).hexdigest()}
    if args.dpad_trial:
        report["status"] = "dpad-electrode-trial-not-for-manufacture"
    boards = {}
    for side, data in plan["sides"].items():
        if args.dpad_trial and side != "left":
            continue
        dpad = geometry["dpad"] if side == "left" else None
        pending = [item for item in data["inputs"] if item["switch"] == "rubber"]
        if dpad is not None:
            if abs(dpad["contact_plane_z_mm"]-plan["pcb_top_z_mm"]) > 1e-6:
                raise ValueError("D-pad contact plane differs from PCB")
            contacts = dpad["contact_centers_xy_mm"]
            if set(contacts) != {item["id"].rsplit("_", 1)[1].lower() for item in pending}:
                raise ValueError("D-pad CAD directions differ from matrix")
        trial = args.dpad_trial
        path = out/f"matrix-{side}.kicad_sch"
        # A matching project file lets KiCad resolve the project library tables.
        path.with_suffix(".kicad_pro").write_text("{}\n")
        expected = schematic(side, data, path, dpad_trial=trial)
        xml = verify_schematic(path, expected)
        verify_carrier(side, data, xml)
        subprocess.run(["kicad-cli", "sch", "erc", "--severity-all", "--exit-code-violations",
                        "-o", str(path.with_suffix(".rpt")), str(path)], check=True)
        pcb_path = path.with_suffix(".kicad_pcb")
        count, absent, boards[side], antenna = placement(
            side, data, xml, geometry[side]["pcb_edges_xy_mm"], plan["pcb_thickness_mm"],
            pcb_path, routed, dpad=dpad, trial=trial, review=args.review_routes)
        path.with_suffix(".kicad_prl").unlink(missing_ok=True)
        report["sides"][side] = {"schematic_inputs": len(data["inputs"]), "schematic_pins": len(expected),
                                 "mx_placements": count, "unplaced_inputs": sum(ref.startswith("SW") for ref in absent),
                                 "unplaced_symbols": absent,
                                 "provisional_antenna_copper": antenna,
                                 "board_sha256": sha256(pcb_path.read_bytes()).hexdigest()}
        if side == "right":
            report["sides"][side]["fpc_connector_xy_mm"] = data["fpc_connector_xy_mm"]
        else:
            if trial:
                report["sides"][side]["dpad_electrodes_placed_for_trial"] = True
            report["sides"][side]["dpad_contacts_candidate"] = [
                {"id": item["id"], "center_xy_mm": contacts[item["id"].rsplit("_", 1)[1].lower()],
                 "row": item["row"], "column": item["column"],
                 "nets": [item["nets"]["switch_a"], item["nets"]["switch_b"]]}
                for item in pending]
    dpad_pending = ("D-pad electrode fit, finish and contact resistance" if args.dpad_trial
                    else "D-pad electrodes and their connections")
    report["unresolved"] = ["verify BMP/BAT/USB and PAW electrical limits", "battery contact fit, cable, insulation and polarity",
                             dpad_pending, "final board outline and cutouts",
                             "BMP antenna clearance and BLE performance", "physical fit", "product ERC/DRC"]
    if not routed:
        report["unresolved"].append("custom shape: placement only; reroute and run DRC")
    if not args.dpad_trial and not args.review_routes:
        view = json.dumps({"routed": routed, "sides": boards}, separators=(",", ":")).encode()
        report["pcb_view_sha256"] = sha256(view).hexdigest()
        (out/"pcb-view.json").write_bytes(view)
    (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
