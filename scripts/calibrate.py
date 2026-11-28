"""Generate an offline layout editor and explicitly apply its coordinate changes."""
import argparse
from dataclasses import asdict
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile

from ruamel.yaml import YAML
from scripts.layout import ROOT, load_parts, number

NAMES = ("layout.yaml", "trackball.yaml", "palm.yaml")


def revision(design):
    h = sha256()
    for name in NAMES:
        h.update(name.encode())
        h.update(b"\0")
        h.update((design / name).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def snapshot(design):
    parts, diameter = load_parts(design)
    return {"version": 1, "revision": revision(design),
            "parts": [asdict(p) for p in parts], "diameter": diameter}


def editor(design, output):
    data = json.dumps(snapshot(design), ensure_ascii=True).replace("<", "\\u003c")
    template = (ROOT / "scripts" / "calibration.html").read_text(encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__DESIGN_DATA__", data), encoding="utf-8")


def apply(design, payload):
    if not isinstance(payload, dict) or set(payload) != {"version", "revision", "changes"}:
        raise ValueError("invalid calibration format")
    if type(payload["version"]) is not int or payload["version"] != 1:
        raise ValueError("unsupported calibration version")
    base = snapshot(design)
    if payload["revision"] != base["revision"]:
        raise ValueError("design changed; regenerate the editor")
    parts = {p["id"]: p for p in base["parts"]}
    changes = payload["changes"]
    if not isinstance(changes, dict) or set(changes) - set(parts):
        raise ValueError("unknown part or invalid changes")
    yaml = YAML()
    yaml.preserve_quotes = True
    docs = {name: yaml.load((design / name).read_text(encoding="utf-8")) for name in NAMES}
    changed = set()
    expected = {}
    for ident, delta in changes.items():
        p = parts[ident]
        allowed = {"x", "y"} if p["kind"] == "ball" else {"x", "y", "angle"}
        if not isinstance(delta, dict) or not delta or set(delta) - allowed:
            raise ValueError(f"invalid fields for {ident}")
        values = {k: number(v, f"{ident}.{k}") for k, v in delta.items()}
        values = {k: v for k, v in values.items() if p[k] != v}
        if not values:
            continue
        expected[ident] = values
        if p["kind"] == "ball":
            name = "trackball.yaml"
            target = docs[name]
        elif p["kind"] == "palm":
            name = "palm.yaml"
            target = docs[name][p["side"]]
        else:
            name = "layout.yaml"
            target = docs[name].setdefault("overrides", {}).setdefault(ident, {})
        target.update(values)
        changed.add(name)

    # Validate the complete candidate before writing any original file.
    with tempfile.TemporaryDirectory(dir=design.parent) as tmp:
        staged = Path(tmp)
        for name in NAMES:
            if name in changed:
                stream = StringIO()
                yaml.dump(docs[name], stream)
                (staged / name).write_text(stream.getvalue(), encoding="utf-8")
            else:
                shutil.copyfile(design / name, staged / name)
        result, _ = load_parts(staged)
        for p in result:
            for k, v in expected.get(p.id, {}).items():
                if getattr(p, k) != v:
                    raise ValueError(f"coordinate not preserved: {p.id}.{k}")
        if revision(design) != base["revision"]:
            raise ValueError("design changed during apply")
        for name in sorted(changed):
            (staged / name).replace(design / name)
    return sorted(changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("editor", "apply"))
    parser.add_argument("--design", type=Path, default=ROOT / "design")
    parser.add_argument("--output", type=Path, default=ROOT / "generated" / "calibration.html")
    parser.add_argument("--input", type=Path, default=ROOT / "generated" / "calibration.json")
    args = parser.parse_args()
    try:
        if args.command == "editor":
            editor(args.design, args.output)
            print(args.output)
        else:
            changed = apply(args.design, json.loads(args.input.read_text(encoding="utf-8")))
            print("Updated: " + (", ".join(changed) or "(no changes)"))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"calibration: {exc}\n")


if __name__ == "__main__":
    main()
