---
name: python-basics
summary: Python 3.13 essentials for beginners on Andopy: program structure, input/print in the console, common errors and how to read a traceback.
---
# Python basics on Andopy

Use this when the user is new to Python, or asks "how do I start", "what does this error mean", etc.
Explain in small steps; the screen is small, so short examples beat long lectures.

## Running code
- The editor's Run button runs the whole open file as `__main__`. Output goes to the console.
- `print()` writes to the console; `input("Prompt: ")` waits for the user to type a line there
  (the soft keyboard opens). Ctrl-C interrupts, Ctrl-D ends input (EOFError).
- There's also an interactive console (REPL) for trying one-liners.
- `sys.argv` is `[script path]`; there are no command-line arguments.

## A good first program shape
```python
def main():
    name = input("What's your name? ")
    print(f"Hello, {name}!")

if __name__ == "__main__":
    main()
```

## Core language, in one screen
- Variables need no declaration: `count = 0`, `name = "Ada"`, `ratio = 0.5`, `done = False`.
- Text: f-strings `f"{x:.2f}"`, `s.split()`, `s.strip()`, `s.lower()`, `", ".join(items)`.
- Numbers from text: `int(input(...))` raises ValueError on bad input; wrap in try/except.
- Collections: list `[1, 2]`, dict `{"a": 1}`, set `{1, 2}`, tuple `(1, 2)`.
  Comprehensions: `[x * x for x in nums if x > 0]`.
- Control flow: `if/elif/else`, `for item in items:`, `for i, item in enumerate(items):`,
  `while cond:`, `break`, `continue`, `match value:` (3.10+).
- Functions: `def area(w, h=1): return w * h`; keyword args `area(h=2, w=3)`.
- Classes: `class Dog:` with `def __init__(self, name): self.name = name`; `@dataclass` for records.
- Errors: `try: ... except ValueError as e: ... finally: ...`; raise with `raise ValueError("msg")`.
- Files: `with open("data.txt", encoding="utf-8") as f: text = f.read()`.
  Relative paths are relative to the script's own folder.
- Modules: `import random, math, time, json, datetime, pathlib, collections, itertools, re`.
  The whole standard library is available (except what Android can't do; see andopy-environment).

## Reading a traceback
Read it from the bottom: the last line is the error type and message; the line above it is
where it happened (file and line number). Common ones:
- `IndentationError` / `SyntaxError`: mismatched indentation or a missing `:` / bracket.
- `NameError: name 'x' is not defined`: a typo, or used before assignment.
- `TypeError: can only concatenate str (not "int") to str`: use an f-string or `str(n)`.
- `ValueError: invalid literal for int()`: the input wasn't a number.
- `IndexError` / `KeyError`: list index or dict key that doesn't exist.
- `AttributeError: 'NoneType' object has no attribute ...`: a function returned None
  (often a method like `list.sort()` that works in place).
- `ModuleNotFoundError: No module named 'x'`: install the package (see the packages guide)
  or fix the name.

## Style tips worth teaching
- 4-space indentation; `snake_case` names; small functions.
- Keep game/GUI state in a class or a dict rather than many globals.
