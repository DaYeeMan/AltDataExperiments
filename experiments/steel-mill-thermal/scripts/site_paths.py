"""Find a site's files within the experiment's coverage-status folders."""

from pathlib import Path


SITES = Path(__file__).resolve().parents[1] / "sites"


def site_directory(slug):
    candidates = [SITES / status / slug for status in ("passed", "failed")]
    matches = [path for path in candidates if path.is_dir()]
    if len(matches) != 1:
        raise ValueError(f"Expected one site directory for {slug}, found {len(matches)}.")
    return matches[0]
