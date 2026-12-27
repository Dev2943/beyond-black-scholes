"""Reproductions of F1-F5 against the PR #19 head (synthetic and fake fixtures only)."""
import json, subprocess, sys, time, inspect, os
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests" / "integration"), str(ROOT / "scripts" / "real")]
import test_phase10b_prep as T
from amopt.validation import holdout_10b as hb
from amopt.validation import forecast_eval as fe
from amopt.validation.governance import Registry

tmp = Path(sys.argv[1]); tmp.mkdir(parents=True, exist_ok=True)

print("== F1: zero-curve unit binding")
import importlib.util
spec = importlib.util.spec_from_file_location("holdout_cli", ROOT / "scripts/real/holdout.py")
cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
src = inspect.getsource(cli._pre_binding)
print("  _pre_binding mentions the unit:", "unit" in src)
print("  registration_content binds a unit:", "unit" in inspect.getsource(hb.registration_content))

print("== F2: effective dates vs non-overlapping dates at h = 5")
rng = np.random.default_rng(0)
n = 415  # about the holdout's origin dates
e = rng.normal(size=n + 1)
dl = e[1:] - 0.9 * e[:-1]  # an MA(1) with negative autocorrelation (plausible for loss differences)
neff = fe.effective_n(dl, 5 - 1)
print(f"  n_dates {n}, non-overlapping at h=5: {n // 5}, estimated effective dates: {neff:.0f}")
t = {"family": "HB1", "style": "american", "horizon": 5, "n_eff_dates": neff,
     "reject_holm": False, "mean_diff": 0.1}
t1 = dict(t, horizon=1, n_eff_dates=400.0, reject_holm=True, mean_diff=-0.3)
c = hb.classify_hb1([t1, t], "american")
print("  classify_hb1:", c)

print("== F3: promised secondary analyses in evaluate_holdout / shareable_summary")
ev, sh_ = inspect.getsource(hb.evaluate_holdout), inspect.getsource(hb.shareable_summary)
for k in ("sensitiv", "availability", "mae", "inside", "cost"):
    print(f"  {k!r}: evaluate {k in ev}, summary {k in sh_}")

print("== F4: holdout loader vs the development pipeline")
lsrc = inspect.getsource(cli._load)
print("  applies the estimated index yield (replace(.., index_yield=..)):", "index_yield" in lsrc)
print("  runs the calendar preflight:", "preflight" in lsrc)
print("  checks the expiry exclusions against the preflight:", "exclusion" in lsrc)

print("== F5a: concurrent registry appends (4 processes x 25 entries)")
reg = tmp / "race.jsonl"
code = f"""
import sys; sys.path.insert(0, {str(ROOT / 'src')!r})
import time
from amopt.validation.governance import Registry
while not __import__('os').path.exists({str(tmp / 'go')!r}): time.sleep(0.001)
r = Registry(__import__('pathlib').Path({str(reg)!r}))
for i in range(25):
    try: r.log('note', 'RACE', {{'i': i}})
    except Exception as e: print(type(e).__name__); break
"""
ps = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(4)]
time.sleep(1.0); (tmp / "go").write_text("")
outs = [p.communicate()[0].strip() for p in ps]
lines = reg.read_text().splitlines()
seqs = [json.loads(x)["seq"] for x in lines]
print(f"  lines {len(lines)}, distinct seq {len(set(seqs))}, child errors {[o for o in outs if o]}")
try: Registry(reg).verify(); print("  chain: intact")
except Exception as e: print("  chain:", type(e).__name__, e)

print("== F5b: two processes start the same holdout at once")
(tmp / "life").mkdir(exist_ok=True)
lc = T.lifecycle(tmp / "life", None, plan=T.plan_for(T.synthetic_days(160), 120))
T.approve(lc["sh"])
(tmp / "life" / "args.json").write_text(json.dumps({"manifest": lc["manifest"], "binding": lc["binding"]}, default=str))
(tmp / "go").unlink()
code2 = f"""
import sys, json, time, os; sys.path[:0] = [{str(ROOT / 'src')!r}, {str(ROOT / 'tests/integration')!r}]
from pathlib import Path
import test_phase10b_prep as T
from amopt.validation import holdout_10b as hb
from amopt.validation.governance import Registry
d = Path({str(tmp / 'life')!r}); a = json.loads((d / 'args.json').read_text())
plan = T.plan_for(T.synthetic_days(160), 120)
sh = hb.SealedHoldout(d / 'SYN-10B-HOLDOUT.lock', Registry(d / 'registry.jsonl'), d / 'SYN-10B-HOLDOUT.toml', plan)
while not os.path.exists({str(tmp / 'go')!r}): time.sleep(0.001)
try:
    acc = sh.start(actor=sys.argv[1], current_manifest=a['manifest'], binding=a['binding'], exec_dir=d / ('exec-' + sys.argv[1]))
    print('OPENED')
except Exception as e: print(type(e).__name__, str(e)[:90])
"""
ps = [subprocess.Popen([sys.executable, "-c", code2, f"p{i}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for i in range(2)]
time.sleep(4.0); (tmp / "go").write_text("")
for p in ps: print("  child:", p.communicate()[0].strip().splitlines()[-1])
try:
    ents = Registry(tmp / "life" / "registry.jsonl").verify()
    print("  holdout_open entries:", sum(e["kind"] == "holdout_open" for e in ents),
          "| execution_started:", sum(e["kind"] == "holdout_execution_started" for e in ents))
except Exception as e: print("  registry:", type(e).__name__, e)

print("== F5c: an interrupted lock-file write")
src_w = inspect.getsource(__import__("amopt.validation.governance", fromlist=["x"]).HoldoutLock._write)
print("  _write is atomic (temp file + replace):", "replace" in src_w)
print("== F5d: an interrupted registry append (torn last line)")
torn = tmp / "torn.jsonl"; r = Registry(torn); r.log("note", "T", {"i": 0})
with torn.open("a") as fh: fh.write('{"seq": 1, "kind": "holdout_res')
try: r.verify(); print("  verify: passed (torn tail ignored?)")
except Exception as e: print("  verify:", type(e).__name__, str(e)[:80])
