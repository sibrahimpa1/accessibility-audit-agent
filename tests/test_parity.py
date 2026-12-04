import json
import shutil
import subprocess
from pathlib import Path

import pytest

from curbcut import dom, fixes as F, audit

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_contrast_in_the_page_matches_python():
    res = audit.run()
    pairs = [[f["fg"], f["bg"]] for f in res["findings"] if f["rule"] == "color-contrast"]
    for fx in F.propose(res["web"], res["findings"], res["causes"]):
        if fx.get("swatch"):
            pairs += [[o["color"], b] for o in fx["swatch"]["options"] for b in fx["swatch"]["bgs"]]
    out = subprocess.run(["node", str(ROOT / "tests" / "parity.js"), json.dumps(pairs)], capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    assert js == [round(dom.contrast(a, b), 4) for a, b in pairs]
