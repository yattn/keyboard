"""Preliminary matrix schematic and MX placement; deliberately no production outputs."""
import json
import math
import shutil
import subprocess
from pathlib import Path
import uuid
import xml.etree.ElementTree as ET

import pcbnew as pcb

ROOT = Path(__file__).resolve().parents[1]
LIB = Path("/usr/share/kicad")
MX_LIB = ROOT/"pcb/C4.pretty"
MX = "SW_Hotswap_Kailh_MX_1.00u"
DIODE = "D_SOD-123"


def uid(side, name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"c4-matrix/{side}/{name}"))


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def stock_symbol(library, name):
    # KiCad 9 stock libraries use one tab for each top-level symbol.
    lines = (LIB/"symbols"/f"{library}.kicad_sym").read_text().splitlines()
    first = next(i for i, line in enumerate(lines) if line == f'\t(symbol "{name}"')
    last = next(i for i in range(first+1, len(lines)) if lines[i] == "\t)")
    block = "\n".join(lines[first:last+1])
    return block.replace(f'(symbol "{name}"', f'(symbol "{library}:{name}"', 1)


def schematic(side, data, path):
    root = uid(side, "root")
    project = path.stem
    entries = [f'(kicad_sch (version 20250114) (generator "c4_matrix") (uuid "{root}") (paper "A3")',
               '(title_block (title "C4 preliminary matrix - not for manufacture"))',
               '(lib_symbols '+stock_symbol("Device", "D_Small")+" "+stock_symbol("Switch", "SW_Push")+")"]
    expected = {}
    def wire(x1, x2, y, key):
        entries.append(f'(wire (pts (xy {x1:.2f} {y:.2f}) (xy {x2:.2f} {y:.2f})) '
                       f'(stroke (width 0) (type default)) (uuid "{uid(side,key)}"))')
    def label(net, x, y, key):
        entries.append(f'(label {quote(net)} (at {x:.2f} {y:.2f} 0) '
                       f'(effects (font (size 1.00 1.00)) (justify left bottom)) (uuid "{uid(side,key)}"))')
    def symbol(lib, ref, value, footprint, x, y, angle, pins):
        entries.append(f'(symbol (lib_id "{lib}") (at {x:.2f} {y:.2f} {angle}) '
                       f'(unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
                       f'(uuid "{uid(side,ref)}")')
        for i, (name, val) in enumerate((("Reference", ref), ("Value", value), ("Footprint", footprint))):
            hide = "(hide yes)" if name == "Footprint" else ""
            entries.append(f'(property "{name}" {quote(val)} (at {x:.2f} {y-5.08+i*2.54:.2f} 0) '
                           f'(effects (font (size 1.00 1.00)) {hide}))')
        for pin, net in pins.items():
            entries.append(f'(pin "{pin}" (uuid "{uid(side,ref+pin)}"))')
            expected[(ref,pin)] = net
        entries.append(f'(instances (project "{project}" (path "/{root}" (reference "{ref}") (unit 1)))))')
    for index, item in enumerate(data["inputs"], 1):
        # Each cell is shown as ROW -> diode A/K -> switch -> COL.
        # Common labels preserve the actual sparse matrix, not visual grid wiring.
        x = 38.10+190.50*((index-1)//13)
        y = 25.40+17.78*((index-1)%13)
        n = item["nets"]
        d, sw = f"D{index}", f"SW{index}"
        symbol("Device:D_Small", d, "D_Small", f"Diode_SMD:{DIODE}", x, y, 180,
               {"1": n["diode_cathode"], "2": n["diode_anode"]})
        symbol("Switch:SW_Push", sw, item["id"], f"C4:{MX}" if item["switch"]=="mx" else "",
               x+22.86, y, 0, {"1": n["switch_a"], "2": n["switch_b"]})
        wire(x-12.70, x-2.54, y, d+"row")
        label(n["diode_anode"], x-12.70, y, d+"rowlabel")
        wire(x+2.54, x+17.78, y, d+"junction")
        label(n["diode_cathode"], x+2.54, y, d+"jlabel")
        wire(x+27.94, x+38.10, y, sw+"col")
        label(n["switch_b"], x+27.94, y, sw+"label")
    path.write_text("\n".join(entries)+")\n", encoding="utf-8")
    return expected


def verify_schematic(path, expected):
    netlist = path.with_suffix(".xml")
    subprocess.run(["kicad-cli","sch","export","netlist","--format","kicadxml",
                    "--output",str(netlist),str(path)], check=True)
    actual = {}
    for net in ET.parse(netlist).getroot().find("nets"):
        for node in net.findall("node"):
            actual[(node.attrib["ref"],node.attrib["pin"])] = net.attrib["name"].lstrip("/")
    if actual != expected:
        raise ValueError(f"{path.name}: KiCad netlist differs from matrix plan: "
                         f"{set(expected.items())-set(actual.items())}")
    print(f"{path.name}: {len(actual)} symbol pins match matrix plan")


def point(x, y):
    return pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y))


def placement(data, path):
    board = pcb.BOARD()
    nets = {}
    for name in sorted({n for item in data["inputs"] for n in item["nets"].values()}):
        net = pcb.NETINFO_ITEM(board, name)
        board.Add(net)
        nets[name] = net

    def add(lib, name, ref, value, x, y, angle, pad_nets, back=False):
        directory = MX_LIB if lib=="C4" else LIB/"footprints"/f"{lib}.pretty"
        fp = pcb.FootprintLoad(str(directory), name)
        if fp is None:
            raise ValueError(f"missing footprint {lib}:{name}")
        fp.SetFPID(pcb.LIB_ID(lib,name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(point(x,y))
        # KiCad 9 FOOTPRINT::Flip calls GetBoard()->FlipLayer().
        # Register the footprint before invoking board-dependent methods.
        board.Add(fp)
        if back:
            fp.Flip(fp.GetPosition(), False)
        fp.SetOrientationDegrees(-angle)
        for num, net in pad_nets.items():
            pad, = [p for p in fp.Pads() if p.GetNumber()==num]
            pad.SetNet(nets[net])

    count = 0
    for index, item in enumerate(data["inputs"],1):
        if item["placement"] is None:
            continue  # D-pad contact and diode placement require the adopted mechanism.
        p, n = item["placement"], item["nets"]
        x, y, angle = p["x"], p["y"], p["angle"]
        add("C4", MX, f"SW{index}", item["id"], x, y, angle,
            {"1":n["switch_a"],"2":n["switch_b"]})
        # Provisional diode placement on underside, away from socket envelope.
        a = math.radians(angle)
        add("Diode_SMD", DIODE, f"D{index}", "D_Small", x-5*math.sin(a), y+5*math.cos(a), angle,
            {"1":n["diode_cathode"],"2":n["diode_anode"]}, back=True)
        count += 1
    print(f"{path.name}: save {count*2} footprints", flush=True)
    pcb.SaveBoard(str(path), board)
    print(f"{path.name}: reload", flush=True)
    reloaded = pcb.LoadBoard(str(path))
    if len(list(reloaded.GetFootprints())) != 2*count:
        raise ValueError("footprint round-trip mismatch")
    # Check all connected pad names after KiCad round-trip; no routing is claimed.
    for fp in reloaded.GetFootprints():
        index = int(fp.GetReference().removeprefix("SW").removeprefix("D"))
        n = data["inputs"][index-1]["nets"]
        expected = {"1":n["switch_a"],"2":n["switch_b"]} if fp.GetReference().startswith("SW") else {
            "1":n["diode_cathode"],"2":n["diode_anode"]}
        actual = {p.GetNumber():p.GetNetname() for p in fp.Pads() if p.GetNumber()}
        if actual != expected:
            raise ValueError(f"{fp.GetReference()}: unexpected pad nets")
    return count


def main():
    plan = json.loads((ROOT/"generated/pcb-plan/matrix.json").read_text())
    out = ROOT/"generated/pcb-draft"
    out.mkdir(parents=True, exist_ok=True)
    # Include the attributed footprint for standalone artifact inspection.
    shutil.copytree(MX_LIB, out/"C4.pretty", dirs_exist_ok=True)
    for name in ("LICENSE-KiSwitch-MIT", "README.md"):
        shutil.copyfile(ROOT/"pcb"/name, out/name)
    (out/"fp-lib-table").write_text('(fp_lib_table (version 7) (lib (name "C4") (type "KiCad") '
                                    '(uri "${KIPRJMOD}/C4.pretty") (options "") (descr "")))\n')
    report = {"status":"preliminary-matrix-only-not-for-manufacture", "sides":{}}
    for side, data in plan["sides"].items():
        path = out/f"matrix-{side}.kicad_sch"
        print(f"{side}: generate schematic", flush=True)
        expected = schematic(side,data,path)
        print(f"{side}: verify schematic netlist", flush=True)
        verify_schematic(path,expected)
        print(f"{side}: place footprints", flush=True)
        count = placement(data,out/f"placement-{side}.kicad_pcb")
        report["sides"][side] = {"schematic_inputs":len(data["inputs"]),"mx_placements":count,
                                "unplaced_inputs":len(data["inputs"])-count}
    report["unresolved"] = ["BMP, power and PAW schematic", "D-pad electrodes", "board edges and cutouts",
                             "routing", "3D fit", "product ERC/DRC"]
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
