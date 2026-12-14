"""Publish only complete, newly generated CAD directories."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def shape_digest(shape):
    return sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()


def pcb_geometry(shape):
    """DEV-016: ignore only the desk pose and editor metadata, never the physical design."""
    candidate = {k: v for k, v in shape["candidate"].items() if k not in ("name", "view")}
    dimensions = {k: v for k, v in shape["dimensions"].items()
                  if k not in ("gap", "left_rotation", "right_rotation")}
    return {**shape, "candidate": candidate, "dimensions": dimensions}


def design_hashes(design):
    """Bind the CAD and editor to the same shared design inputs."""
    return {name: sha256((design/name).read_bytes()).hexdigest() for name in (
        "aa-contact-test.yaml", "aa-hatch-test.yaml", "case.yaml", "catalog.yaml", "dpad-test.yaml", "electronics.yaml",
        "orbit40-test.yaml", "keyboard-shape.json", "shape-bounds.json")}


@contextmanager
def fresh_output(output):
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"output must be empty: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp)/"complete"
        staged.mkdir()
        yield staged
        staged.rename(output)  # same filesystem; won't replace a nonempty directory
