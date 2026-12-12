"""Publish only complete, newly generated CAD directories."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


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
