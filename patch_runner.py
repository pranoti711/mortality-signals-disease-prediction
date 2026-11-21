from pathlib import Path
p = Path("04_scripts/run_data_pipeline.py")
s = p.read_text(encoding="utf-8").replace("\r\n", "\n")
old = '    result = subprocess.run(\n        [rscript, str(HERE / "05_transitions.R")],\n        cwd=ROOT,\n        check=False,\n    )'
new = '    cmd = [rscript, str(HERE / "05_transitions.R")]\n    if "--full" in sys.argv:\n        cmd.append("--full")   # all diseases (hours); default is a one-disease smoke run\n    result = subprocess.run(\n        cmd,\n        cwd=ROOT,\n        check=False,\n    )'
print("found:", s.count(old))
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
