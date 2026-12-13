"""Exercise KiCad generation and CLI on an unrelated synthetic two-resistor board."""
import subprocess
from pathlib import Path
import tempfile

import pcbnew as pcb

ROOT = Path(__file__).resolve().parents[1]
LIB = Path("/usr/share/kicad/footprints")


def point(x, y):
    return pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y))


def sample(path):
    board = pcb.BOARD()
    for a, b in zip(((0, 0), (30, 0), (30, 20), (0, 20)),
                    ((30, 0), (30, 20), (0, 20), (0, 0))):
        edge = pcb.PCB_SHAPE(board)
        edge.SetShape(pcb.SHAPE_T_SEGMENT)
        edge.SetStart(point(*a))
        edge.SetEnd(point(*b))
        edge.SetLayer(pcb.Edge_Cuts)
        edge.SetWidth(pcb.FromMM(0.05))
        board.Add(edge)

    def footprint(library, name, reference, value, x, y):
        fp = pcb.FootprintLoad(str(LIB/f"{library}.pretty"), name)
        if fp is None:
            raise RuntimeError(f"missing footprint: {library}:{name}")
        fp.SetFPID(pcb.LIB_ID(library, name))
        fp.SetReference(reference)
        fp.SetValue(value)
        fp.SetPosition(point(x, y))
        board.Add(fp)
        return fp

    r1 = footprint("Resistor_SMD", "R_0805_2012Metric", "R1", "1k", 10, 10)
    r2 = footprint("Resistor_SMD", "R_0805_2012Metric", "R2", "1k", 20, 10)
    footprint("MountingHole", "MountingHole_2.2mm_M2", "H1", "MountingHole_2.2mm_M2", 5, 5)
    net = pcb.NETINFO_ITEM(board, "PROBE_LINK")
    board.Add(net)
    a = next(p for p in r1.Pads() if p.GetNumber() == "2")
    b = next(p for p in r2.Pads() if p.GetNumber() == "1")
    for pad in (a, b):
        pad.SetNet(net)
    track = pcb.PCB_TRACK(board)
    track.SetStart(a.GetPosition())
    track.SetEnd(b.GetPosition())
    track.SetWidth(pcb.FromMM(0.25))
    track.SetLayer(pcb.F_Cu)
    track.SetNet(net)
    board.Add(track)
    pcb.SaveBoard(str(path), board)


def run(*args):
    subprocess.run(["kicad-cli", *map(str, args)], check=True)


def main():
    # No manufacturing artifacts are retained or uploaded for this synthetic board.
    with tempfile.TemporaryDirectory(prefix="keyboard-kicad-probe-") as tmp:
        out = Path(tmp)
        path = out/"probe.kicad_pcb"
        sample(path)
        board = pcb.LoadBoard(str(path))
        if len(list(board.GetFootprints())) != 3 or len(list(board.GetTracks())) != 1:
            raise RuntimeError("unexpected board round-trip")
        run("version")
        run("pcb", "drc", "--severity-error", "--exit-code-violations",
            "--output", out/"drc.rpt", path)
        (out/"gerber").mkdir()
        run("pcb", "export", "gerbers", "--output", str(out/"gerber")+"/", path)
        (out/"drill").mkdir()
        run("pcb", "export", "drill", "--output", str(out/"drill")+"/", path)
        if not any(p.stat().st_size for p in (out/"gerber").glob("*.gbr")):
            raise RuntimeError("no Gerber files")
        if not any(p.stat().st_size for p in (out/"drill").glob("*.drl")):
            raise RuntimeError("no drill files")
        print("Synthetic KiCad board generation, round-trip, DRC and exports passed.")


if __name__ == "__main__":
    main()
