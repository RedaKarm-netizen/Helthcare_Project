"""Build notebooks/01_eda.ipynb by executing the cells of notebooks/eda_source.py.

Cells are marked with '# %%' (code) and '# %% [markdown]' (text).
    python scripts/build_notebook.py
"""
import ast
import base64
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                      # draw charts without a screen
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks" / "eda_source.py"
OUT = ROOT / "notebooks" / "01_eda.ipynb"


def parse_cells(text):
    cells, kind, buf = [], None, []
    for line in text.splitlines():
        m = re.match(r"^# %%(\s*\[markdown\])?\s*$", line)
        if m:
            if kind:
                cells.append((kind, buf))
            kind, buf = ("markdown" if m.group(1) else "code"), []
        else:
            buf.append(line)
    if kind:
        cells.append((kind, buf))
    out = []
    for kind, lines in cells:
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and not lines[0].strip():
            lines.pop(0)
        if kind == "markdown":
            lines = [re.sub(r"^# ?", "", l) for l in lines]
        out.append((kind, "\n".join(lines)))
    return out


def lines_for_json(src):
    parts = src.split("\n")
    return [p + "\n" for p in parts[:-1]] + [parts[-1]]


def run_code_cell(code, ns, count):
    outputs, buf = [], io.StringIO()

    def display(obj):
        data = {"text/plain": repr(obj)}
        if isinstance(obj, (pd.DataFrame, pd.Series)):
            data["text/plain"] = obj.to_string()
            data["text/html"] = (obj.to_frame() if isinstance(obj, pd.Series) else obj).to_html()
        outputs.append({"output_type": "display_data", "data": {k: lines_for_json(v) for k, v in data.items()}, "metadata": {}})

    ns["display"] = display
    tree = ast.parse(code)
    last_value = None
    with contextlib.redirect_stdout(buf):
        body, last = tree.body, None
        if body and isinstance(body[-1], ast.Expr):
            last = ast.Expression(body[-1].value)
            body = body[:-1]
        exec(compile(ast.Module(body, []), "<cell>", "exec"), ns)
        if last is not None:
            last_value = eval(compile(last, "<cell>", "eval"), ns)
    stream = buf.getvalue()
    result = []
    if stream:
        result.append({"output_type": "stream", "name": "stdout", "text": lines_for_json(stream)})
    result.extend(outputs)
    if last_value is not None and not isinstance(last_value, (plt.Figure, plt.Axes)):
        display(last_value)
        o = outputs[-1]
        result.append({"output_type": "execute_result", "execution_count": count, "data": o["data"], "metadata": {}})
        outputs.pop()
    for num in plt.get_fignums():
        fig = plt.figure(num)
        b = io.BytesIO()
        fig.savefig(b, format="png", dpi=110, bbox_inches="tight")
        result.append({"output_type": "display_data", "metadata": {},
                       "data": {"image/png": base64.b64encode(b.getvalue()).decode(), "text/plain": ["<Figure>"]}})
    plt.close("all")
    return result


def main():
    os.chdir(ROOT / "notebooks")           # same folder a user would open the notebook from
    sys.path.insert(0, str(ROOT))
    ns = {"__name__": "__main__"}
    nb_cells, count = [], 0
    for kind, src in parse_cells(SRC.read_text(encoding="utf-8")):
        if kind == "markdown":
            nb_cells.append({"cell_type": "markdown", "metadata": {}, "source": lines_for_json(src)})
            continue
        count += 1
        try:
            outs = run_code_cell(src, ns, count)
        except Exception as e:
            print(f"ERROR in code cell {count}:\n{src[:300]}\n-> {type(e).__name__}: {e}")
            raise
        nb_cells.append({"cell_type": "code", "metadata": {}, "execution_count": count,
                         "source": lines_for_json(src), "outputs": outs})
    nb = {"cells": nb_cells, "nbformat": 4, "nbformat_minor": 4,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}}}
    OUT.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(f"Notebook written: {OUT.relative_to(ROOT)}  ({count} code cells executed, {len(nb_cells)} cells total)")


if __name__ == "__main__":
    main()
