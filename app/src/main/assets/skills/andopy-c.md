---
name: andopy-c
summary: Writing C for speed in Andopy programs: andopy_cc.build("fast.c") compiles C with Andopy's built-in AndoC compiler on the phone and loads it with ctypes (cached, so only the first run compiles). For hot loops (pixels, physics, simulation, noise) that pure Python makes slow. Read before moving code to C.
---
# C in Andopy programs: `andopy_cc.build`

Andopy carries a C compiler, AndoC, inside the app. A program can compile its own C and call it
through `ctypes`, no package or setup needed:

```python
import ctypes, andopy_cc

lib = andopy_cc.build("fastmath.c")          # relative to the script's folder
lib.dot.restype = ctypes.c_double
lib.dot.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.c_int]

a = (ctypes.c_double * 3)(1, 2, 3)
print(lib.dot(a, a, 3))
```

```c
/* fastmath.c */
ANDOPY_EXPORT double dot(const double *a, const double *b, int n) {
    double s = 0;
    for (int i = 0; i < n; i++) s += a[i] * b[i];
    return s;
}
```

## How it behaves
- **Cached:** the library is kept and reused until a source, a header beside it (`.h`, `.inc`), an
  option or AndoC changes. Only the first run compiles (C compiles in milliseconds to a second or so).
- `build(*sources, name=None, opt="-O2", flags=(), defines=None, include_dirs=(), libs=())`:
  several `.c` files make one library; `defines={"N": 64}` is `-DN=64`; libm is always linked;
  `opt` is `-O0` to `-O3` (`-O2`, the default, inlines and vectorizes loops).
- `andopy_cc.build_string(code, name="inline")` compiles C held in a Python string.
- Errors raise `andopy_cc.CompileError` with the compiler's messages (file:line: error). Read them,
  fix the C, run again.
- **Plain C only** (C11/C23 with GNU extensions), Android's C library (Bionic), API 24. No C++.
  No `main` needed: a library of functions. Mark helpers `static`.
- **Exporting:** `build()` also keeps a copy in `__andoc__/` beside the sources. An exported app has no
  compiler and loads that copy, so run the program once in Andopy before exporting. The copy is for
  the phone's CPU type (arm64-v8a on almost all phones); keep the folder in the project and in Git.
- On a PC (Andopy for PC), `build()` uses the PC's C compiler (gcc or clang; MSVC on Windows, or
  `ANDOPY_CC`, which can name AndoC's `andoc.exe` on Windows). Windows DLLs only export functions
  marked `ANDOPY_EXPORT` (a macro `build()` defines, empty on Android): write `ANDOPY_EXPORT double dot(...)` for each function Python calls, so the same C
  runs on the phone and on any PC.

## When to use it
- A loop over many numbers that dominates the frame time or the run: pixel buffers, image filters,
  particle and physics steps, cellular automata, noise, pathfinding grids, sorting large arrays.
  Measure first (`time.perf_counter()`); move only the hot function, keep the rest in Python.
- Not for I/O, string handling or GUI code: Python is fine there, and calls into C have a cost of
  their own (about a microsecond each). Pass whole arrays per call, not one number at a time.
- numpy may already do it (vectorized arrays) if the user has it installed; C needs no install.

## ctypes patterns
- Always set `argtypes` and `restype` (the default return type is `int`; doubles come back wrong).
- Arrays: `(ctypes.c_float * n)()`, or a `bytearray` passed as
  `(ctypes.c_uint8 * len(buf)).from_buffer(buf)` so C writes into Python's memory without copies;
  numpy arrays: `arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float))` (keep `arr` contiguous).
- Structs: `class P(ctypes.Structure): _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]`,
  matching the C struct's field order and types.
- Callbacks from C to Python: `ctypes.CFUNCTYPE(...)`; keep a reference to the callback object.
- `int` is 32-bit, `long` and pointers 64-bit; `char` is unsigned on arm64. Use `<stdint.h>` types
  (`int32_t`, `uint8_t`) for data shared with Python.
- A crash in C (bad pointer, out-of-bounds write) kills the program without a Python traceback
  (read_console reports that the process ended unexpectedly). Check sizes and indexes in C, and test with
  small inputs first.

## Workflow for the assistant
1. Write the `.c` file with create_file; keep the Python wrapper (argtypes, a small function that
   converts Python values) next to the `build()` call.
2. Run once (or with run_scratch for a quick check): a CompileError shows the C error with its line.
3. Compare the result with the Python version on a small input before swapping it in.
