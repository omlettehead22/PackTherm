"""The sample cell fitted in the browser against packtherm fit on the same files (v0.15.1).

    python web/e2e/compare_fit.py <browser_fit.json> <samples folder> <tests.yaml from the page>

A fit searches, so the last digits depend on how the machine rounds: values the tests pin down must agree to
0.1 %, and each error the fit reports to 0.05 mV.
"""

import json
import shutil
import sys
import time
from pathlib import Path

from packtherm.fitting.testlist import read_test_list, run_test_list


def main() -> int:
    browser = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    folder = Path(sys.argv[2])
    tests = folder / "tests.yaml"
    shutil.copy(sys.argv[3], tests)
    text = tests.read_text(encoding="utf-8")
    tests.write_text(text.replace("name:", "like: 30T-LUMPED\nname:", 1), encoding="utf-8")
    t0 = time.time()
    _, native, _ = run_test_list(read_test_list(tests), progress=lambda _: None)
    print(f"packtherm fit: {time.time() - t0:.0f} s here")
    native = json.loads(json.dumps(native, default=float))
    bad = []
    A, B = (d["model"]["ecm"]["by_temperature"] for d in (native, browser))
    for ra, rb in zip(A["rows"], B["rows"], strict=True):
        for name, a, b in zip(A["columns"], ra, rb, strict=True):
            off = abs(a - b) / max(abs(a), 1e-9)
            print(f"  {ra[0]:g} K {name}: {a:g} native, {b:g} in the browser")
            if off > 1e-3:
                bad.append(f"{ra[0]:g} K {name}: {a:g} native, {b:g} in the browser")
    Ea, Eb = native["errors"]["fitted_on"], browser["errors"]["fitted_on"]
    for k in Ea:
        if abs(Ea[k]["rmse_mV"] - Eb[k]["rmse_mV"]) > 0.05:
            bad.append(f"error, {k}: {Ea[k]['rmse_mV']:.2f} mV native, {Eb[k]['rmse_mV']:.2f} in the browser")
    print("\n".join(bad) if bad else "The fit in the browser matches packtherm fit.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
