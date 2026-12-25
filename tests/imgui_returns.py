"""Checks that every program here takes what the imgui functions give back for what it is: a plain bool can't be
unpacked or indexed, and a (changed, value) pair is always true in an "if". Such a line only fails once its window
or drop-down is open, so running the programs can miss it.

Run: python tests/imgui_returns.py  (exits nonzero on failure; needs nothing but Python)
"""
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "app", "src", "main")
IMGUI = os.path.join(MAIN, "python", "andopy_gui", "imgui")


def functions():
    """{function: how many values it returns (1: not a tuple)}, for those that always return as many."""
    out = {}
    for name in sorted(os.listdir(IMGUI)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(IMGUI, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                got = set()
                values = {t.id: n.value for n in ast.walk(node) if isinstance(n, ast.Assign) for t in n.targets
                          if isinstance(t, ast.Name)}
                for n in ast.walk(node):
                    if isinstance(n, ast.Return) and n.value is not None:
                        v = values.get(n.value.id, n.value) if isinstance(n.value, ast.Name) else n.value
                        got.add(len(v.elts) if isinstance(v, ast.Tuple) else
                                1 if isinstance(v, (ast.Call, ast.Compare, ast.Constant)) else None)
                out[node.name] = got.pop() if len(got) == 1 else None
                if ast.get_docstring(node) and not ast.get_docstring(node).startswith(("bool ", "void ")) \
                        and out[node.name] == 1:
                    out[node.name] = None                       # (a vector, say: it can be unpacked)
            elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in out:
                out.update((t.id, out[node.value.id]) for t in node.targets if isinstance(t, ast.Name))
    return out


def wrong(path, returns):
    """[(line, what's wrong)] in a program."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = {"imgui", "im"} if "imgui" in ast.dump(tree) else set()

    def call(n):
        """How many values an imgui call returns, and its name; or None."""
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id in names:
            k = returns.get(n.func.attr)
            return k and (k, n.func.attr)

    out = []

    def truth(n):
        if isinstance(n, ast.BoolOp):
            for v in n.values:
                truth(v)
        elif isinstance(n, ast.UnaryOp):
            truth(n.operand)
        elif (call(n) or (1,))[0] > 1:
            out.append((n.lineno, f"{call(n)[1]} gives {call(n)[0]} values: that's always true"))

    for n in ast.walk(tree):
        if isinstance(n, ast.Subscript) and (call(n.value) or (2,))[0] == 1:
            out.append((n.lineno, f"{call(n.value)[1]} gives one value: it can't be indexed"))
        elif isinstance(n, ast.Assign) and call(n.value):
            for t in n.targets:
                if isinstance(t, ast.Tuple) and len(t.elts) != call(n.value)[0]:
                    out.append((n.lineno, f"{call(n.value)[1]} gives {call(n.value)[0]}, not {len(t.elts)}"))
        elif isinstance(n, (ast.If, ast.While, ast.IfExp)):
            truth(n.test)
        elif isinstance(n, ast.BoolOp):
            truth(n)
    return sorted(set(out))


def main():
    returns = functions()
    assert returns["selectable"] == 1 and returns["button"] == 1 and returns["checkbox"] == 2, "can't read imgui"
    bad = seen = 0
    for top in (MAIN, os.path.join(ROOT, "tests"), os.path.join(ROOT, "pc")):
        for where, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in ("build", "cpp", "node_modules", "dist") and not d.startswith(".")]
            for name in files:
                path = os.path.join(where, name)
                if name.endswith(".py") and not os.path.samefile(where, IMGUI):
                    seen += 1
                    for line, what in wrong(path, returns):
                        bad += 1
                        print(f"FAIL {os.path.relpath(path, ROOT)}:{line}: {what}")
    print(f"{seen} programs, {bad} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
