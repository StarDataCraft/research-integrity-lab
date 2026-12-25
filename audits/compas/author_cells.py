"""LAB FILE. Runs the notebook's own Python cells, unmodified, in their own order.

R cells need an R installation this lab does not have; compas_recompute.py
re-implements the ones that carry claims."""
import json

nb = json.load(open("Compas Analysis.ipynb"))
scope = {"__name__": "notebook"}
for k, c in enumerate(nb["cells"]):
    src = "".join(c["source"])
    if c["cell_type"] != "code" or any(l.startswith("%") for l in src.splitlines()) or not src.strip():
        continue
    print(f"[cell {k}]")
    lines = src.rstrip().split("\n")
    try:                                    # show a trailing expression, as Jupyter does
        value = eval(lines[-1], scope) if len(lines) == 1 else None
        if len(lines) > 1:
            exec(compile(src, f"cell {k}", "exec"), scope)
        elif value is not None:
            print(value)
    except SyntaxError:
        exec(compile(src, f"cell {k}", "exec"), scope)
