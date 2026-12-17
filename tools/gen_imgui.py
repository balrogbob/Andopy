"""Generates Andopy's Python bindings for Dear ImGui from cimgui's JSON description.

    python tools/gen_imgui.py <cimgui>/generator/output

<cimgui> is a checkout of https://github.com/cimgui/cimgui, branch docking_inter (commit cf9faa0,
Dear ImGui 1.93.1-docking: the version vendored
in app/src/main/cpp/cimgui). Writes:

  app/src/main/python/andopy_gui/imgui/_bindings.py   ctypes structs, enums and function wrappers
  app/src/main/cpp/andopy_imgui_layout.inc            struct sizes and field offsets, for tests

Naming follows imgui-bundle: functions and fields are snake_case (SliderFloat -> slider_float,
io.DisplaySize -> io.display_size), ImGuiFoo structs become Foo (IO, Style, Viewport), enums become
classes with snake_case members (ImGuiWindowFlags_NoTitleBar -> WindowFlags_.no_title_bar), and the
C names of enum values stay available too.

Pointer arguments become Python values: a non-const bool*/int*/float* is passed in and returned
(changed, v = slider_float("x", v, 0, 1)), fixed arrays (float[3]) take and return lists, const
arrays take any sequence (their count argument is filled in), and "out_" pointers are only returned.
An optional in/out argument (p_open=None) is returned only when it was given.
"""

import json
import keyword
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PY = os.path.join(ROOT, "app", "src", "main", "python", "andopy_gui", "imgui", "_bindings.py")
OUT_INC = os.path.join(ROOT, "app", "src", "main", "cpp", "andopy_imgui_layout.inc")

SCALARS = {
    "bool": "c_bool", "char": "c_char", "signed char": "c_byte", "unsigned char": "c_ubyte",
    "short": "c_short", "signed short": "c_short", "unsigned short": "c_ushort",
    "int": "c_int", "signed int": "c_int", "unsigned int": "c_uint",
    "long long": "c_longlong", "signed long long": "c_longlong", "unsigned long long": "c_ulonglong",
    "float": "c_float", "double": "c_double", "size_t": "c_size_t",
}

# Hand-written in _runtime.py (with conveniences), or handled specially.
RUNTIME_STRUCTS = {"ImVec2", "ImVec4", "ImVector"}

# Functions written by hand in __init__.py, or not useful from Python.
SKIP_FUNCS = {
    "igInputText", "igInputTextMultiline", "igInputTextWithHint",
    "igMemAlloc", "igMemFree", "igSetAllocatorFunctions", "igGetAllocatorFunctions",
    "igCombo_FnStrPtr", "igListBox_FnStrPtr", "igPlotLines_FnFloatPtr", "igPlotHistogram_FnFloatPtr",
    "igSetDragDropPayload", "igSetStateStorage", "igGetStateStorage",
    "igCreateContext", "igDestroyContext", "igSetCurrentContext",
    "igDebugCheckVersionAndDataLayout", "igSetNextWindowSizeConstraints",
    "igLogText", "igDebugLog", "igSetTooltip", "igSetItemTooltip",  # rewritten as plain-text calls below
    "igRenderPlatformWindowsDefault", "igUpdatePlatformWindows", "igFindViewportByPlatformHandle",
    "ImFontAtlas_AddFontFromMemoryTTF", "ImFontAtlas_AddFontFromMemoryCompressedTTF",
    "ImFontAtlas_AddFontFromMemoryCompressedBase85TTF",
}
SKIP_PATTERNS = [re.compile(p) for p in (r"Scalar", r"^igDebug(?!Text|FlashStyleColor|LogWindow)",
                                          r"_destroy$", r"^ImVector_", r"^ImSpan", r"^ImPool", r"^ImChunk",
                                          r"^ImBitArray", r"^ImStableVector", r"^ImSmallStack",
                                          r"0$")]  # cimgui's "0" variants exist only with CIMGUI_VARGS0

# Internal (imgui_internal.h) functions worth having: building dock layouts.
INTERNAL_PREFIXES = ("igDockBuilder",)

# Varargs functions get a plain text parameter instead of a format: text(s), not text("%s", s).
TEXT_PARAM = "text"


def snake(name):
    name = name.replace("RGBto", "RgbTo").replace("HSVto", "HsvTo").replace("TTF", "Ttf")
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = s.lower()
    if keyword.iskeyword(s):
        s += "_"
    return s


def pyname(name):
    """A safe Python parameter name for a C argument name."""
    if keyword.iskeyword(name):
        return name + "_"
    return name


class Gen:
    def __init__(self, src):
        load = lambda n: json.load(open(os.path.join(src, n), encoding="utf-8"))
        self.defs = load("definitions.json")
        se = load("structs_and_enums.json")
        self.structs = se["structs"]
        self.enums = se["enums"]
        self.locations = se["locations"]
        self.enumtypes = se["enumtypes"]
        self.typedefs = load("typedefs_dict.json")
        self.enum_values = {}
        for items in self.enums.values():
            for it in items:
                self.enum_values[it["name"]] = it["calc_value"]
        self.public_structs = [k for k in self.structs if self.locations.get(k, "").startswith("imgui:")
                               and k not in RUNTIME_STRUCTS]
        self.public_structs.append("ImSmallStack__ImDrawFlags__3")
        self.structs["ImSmallStack__ImDrawFlags__3"] = [
            {"name": "LocalData[3]", "size": 3, "type": "ImDrawFlags"}, {"name": "Size", "type": "ImU16"}]
        self.struct_set = set(self.public_structs) | {"ImVec2", "ImVec4"}
        self.out = []
        self.layout = []
        self.skipped = []
        self.exported = []

    # ---------------------------------------------------------------- types

    def resolve(self, t):
        """A typedef chain down to a base C type."""
        seen = 0
        while seen < 20:
            seen += 1
            if t in SCALARS or t in self.struct_set:
                return t
            if t in self.enumtypes:
                t = self.enumtypes[t]
                continue
            if t in self.typedefs:
                v = self.typedefs[t].strip().rstrip(";")
                if v.startswith("struct "):
                    return v[len("struct "):]
                t = v
                continue
            if t + "_" in self.enums or t in self.enums:
                return "int"
            return t
        return t

    def is_struct(self, t):
        return self.resolve(t) in self.struct_set

    def class_name(self, cname):
        if cname.startswith("ImGui"):
            return cname[len("ImGui"):]
        return cname

    def ctype_scalar(self, t):
        r = self.resolve(t)
        return SCALARS.get(r)

    def field_ctype(self, t):
        """The ctypes type for a struct field of C type t (no arrays or bitfields)."""
        t = t.strip()
        if t.startswith("union"):
            return None
        s = self.ctype_scalar(t)
        if s:
            return s
        r = self.resolve(t)
        if t == "const char*":
            return "c_char_p"
        if "(*)" in t or t.endswith("*") or "*" in r:
            return "c_void_p"
        if r in ("ImVec2", "ImVec4"):
            return r
        if r in self.struct_set:
            return self.class_name(r)
        if t.startswith("ImVector_"):
            return "ImVector"
        raise KeyError(t)

    # ---------------------------------------------------------------- structs

    def struct_order(self):
        """Structs ordered so that each one's by-value members are complete before it."""
        done, order = set(), []

        def visit(name):
            if name in done:
                return
            done.add(name)
            for f in self.structs[name]:
                t = f["type"]
                if "*" in t:
                    continue
                r = self.resolve(t)
                if r in self.structs and r in self.struct_set and r not in RUNTIME_STRUCTS:
                    visit(r)
            order.append(name)
        for name in self.public_structs:
            visit(name)
        return order

    def gen_structs(self):
        w = self.out.append
        w("# ------------------------------------------------------------------ structs\n")
        for name in self.public_structs:
            w(f"class {self.class_name(name)}(_Struct):\n    _cname = {name!r}\n\n")
            self.exported.append(self.class_name(name))
        w("\n")
        for name in self.struct_order():
            cls = self.class_name(name)
            fields, props = [], []
            for f in self.structs[name]:
                fname = f["name"]
                t = f["type"]
                base = fname.split("[")[0]
                if not base:  # the anonymous union in ImGuiStoragePair
                    fields.append(("_u", "_StorageValue", None))
                    continue
                py = snake(base) if not base.startswith("_") else "_" + snake(base.lstrip("_"))
                if "bitfield" in f:
                    ct = self.field_ctype(t)
                    fields.append((py, ct, int(f["bitfield"])))
                    continue
                ct = self.field_ctype(t)
                ptr_target = None
                if t.rstrip().endswith("*") and "(*)" not in t:
                    target = self.resolve(t.replace("const ", "").rstrip("*").strip())
                    if target in self.struct_set and t.count("*") == 1:
                        ptr_target = self.class_name(target)
                if "size" in f:
                    ct = f"{ct} * {f['size']}"
                if ptr_target:
                    fields.append(("_" + py + "_ptr", f"POINTER({ptr_target})", None))
                    props.append((py, "_" + py + "_ptr"))
                else:
                    fields.append((py, ct, None))
                if "bitfield" not in f:
                    self.layout.append((name, base, "_" + py + "_ptr" if ptr_target else py))
            w(f"{cls}._fields_ = [\n")
            for py, ct, bits in fields:
                w(f"    ({py!r}, {ct}, {bits}),\n" if bits else f"    ({py!r}, {ct}),\n")
            w("]\n")
            for py, raw in props:
                w(f"{cls}.{py} = _deref_property({raw!r})\n")
            w("\n")
        w("\ndef _texref(x):\n    return x if isinstance(x, ImTextureRef) else ImTextureRef(None, int(x or 0))\n\n\n")

    # ---------------------------------------------------------------- enums

    def gen_enums(self):
        w = self.out.append
        w("# ------------------------------------------------------------------ enums\n")
        for ename, items in self.enums.items():
            if not self.locations.get(ename, "").startswith("imgui:"):
                continue
            prefix = ename if ename.endswith("_") else ename + "_"
            for it in items:
                w(f"{it['name']} = {it['calc_value']}\n")
                self.exported.append(it["name"])
            cls = self.class_name(ename)
            w(f"\n\nclass {cls}:\n    \"\"\"{ename}\"\"\"\n")
            for it in items:
                if it["name"].startswith(prefix):
                    member = snake(it["name"][len(prefix):]) or "none"
                elif it["name"].startswith("ImGuiMod_"):
                    member = "mod_" + snake(it["name"][len("ImGuiMod_"):])
                else:
                    member = snake(it["name"])
                if member[0].isdigit():
                    member = "_" + member
                if keyword.iskeyword(member):
                    member += "_"
                w(f"    {member} = {it['calc_value']}\n")
            w("\n\n")
            self.exported.append(cls)

    # ---------------------------------------------------------------- functions

    def default_literal(self, text, arg_type):
        """A C default argument as a Python literal."""
        t = text.strip()
        if t in ("NULL", "nullptr"):
            return "None"
        if t == "true":
            return "True"
        if t == "false":
            return "False"
        if t.startswith('"'):
            return repr(json.loads(t))
        m = re.fullmatch(r"ImVec2\(([^,]*),([^)]*)\)", t)
        if m:
            return f"({self.num(m.group(1))}, {self.num(m.group(2))})"
        m = re.fullmatch(r"ImVec4\(([^,]*),([^,]*),([^,]*),([^)]*)\)", t)
        if m:
            return "(" + ", ".join(self.num(g) for g in m.groups()) + ")"
        if t in ("ImTextureID_Invalid",):
            return "0"
        if t in self.enum_values:
            return str(self.enum_values[t])
        if "|" in t and all(p.strip() in self.enum_values for p in t.split("|")):
            return str(eval("|".join(str(self.enum_values[p.strip()]) for p in t.split("|"))))
        return self.num(t)

    def num(self, t):
        t = t.strip()
        consts = {"FLT_MAX": "3.4028234663852886e+38", "-FLT_MAX": "-3.4028234663852886e+38",
                  "FLT_MIN": "1.1754943508222875e-38", "-FLT_MIN": "-1.1754943508222875e-38",
                  "IM_COL32_WHITE": "0xFFFFFFFF", "IM_COL32_BLACK": "0xFF000000",
                  "sizeof(float)": "4", "sizeof(int)": "4", "INT_MAX": "2147483647"}
        if t in consts:
            return consts[t]
        if t in self.enum_values:
            return str(self.enum_values[t])
        t2 = re.sub(r"(?<=[\d.])f$", "", t)
        t2 = re.sub(r"^\+", "", t2)
        try:
            float(t2)
            return t2 if not t2.endswith(".") else t2 + "0"
        except ValueError:
            pass
        if re.fullmatch(r"0x[0-9a-fA-F]+u?", t):
            return t.rstrip("u")
        raise ValueError("default " + t)

    def classify(self, args, defaults, fn):
        """How each C argument is handled: a list of dicts."""
        out = []
        i = 0
        while i < len(args):
            a = args[i]
            name, t = a["name"], a["type"]
            nxt = args[i + 1] if i + 1 < len(args) else None
            d = defaults.get(name)
            spec = {"c": name, "py": pyname(name), "type": t, "default": d}
            raw = t.replace("const ", "").strip()
            const = t.startswith("const ") or "const*" in t
            if t == "...":
                spec["kind"] = "varargs"
            elif t == "va_list":
                raise ValueError("va_list")
            elif name == "self":
                spec["kind"] = "self"
            elif t in ("const char*",):
                spec["kind"] = "str"
                spec["ctype"] = "c_char_p"
            elif t in ("const char* const[]", "const char*const[]", "const char* const*"):
                spec["kind"] = "strlist"
                spec["ctype"] = "c_void_p"
            elif re.fullmatch(r"(float|int|double|bool|unsigned int|ImU32|ImU8|ImS8|ImU16|ImS16|ImGuiID)\[(\d+)\]", t):
                m = re.fullmatch(r"(.+)\[(\d+)\]", t)
                spec["kind"] = "inout_array"
                spec["elem"] = self.ctype_scalar(m.group(1))
                spec["n"] = int(m.group(2))
                spec["ctype"] = "c_void_p"
            elif raw.endswith("*") and raw[:-1].strip() and self.ctype_scalar(raw[:-1].strip()) and raw.count("*") == 1:
                elem = self.ctype_scalar(raw[:-1].strip())
                spec["elem"] = elem
                spec["ctype"] = "c_void_p"
                if const:
                    spec["kind"] = "in_array"
                elif name.startswith("out_"):
                    spec["kind"] = "out"
                else:
                    spec["kind"] = "inout"
            elif raw in ("ImVec2", "ImVec4"):
                spec["kind"] = "vec"
                spec["ctype"] = raw
            elif raw == "ImTextureRef":
                spec["kind"] = "texref"
                spec["ctype"] = "ImTextureRef"
            elif raw == "ImColor":
                raise ValueError("ImColor by value")
            elif raw.endswith("*") and raw.count("*") == 1 and self.is_struct(raw[:-1].strip()):
                target = self.resolve(raw[:-1].strip())
                if target in ("ImVec2", "ImVec4") and const:
                    spec["kind"] = "vec_array"
                    spec["elem"] = target
                else:
                    spec["kind"] = "ref"
                spec["ctype"] = "c_void_p"
            elif "(*)" in t or self.resolve(raw).startswith(("int (*)", "void (*)")) or "Callback" in raw:
                if d not in ("NULL", "nullptr"):
                    raise ValueError("callback " + t)
                spec["kind"] = "null"
                spec["ctype"] = "c_void_p"
            elif raw in ("void*", "void *"):
                spec["kind"] = "voidp"
                spec["ctype"] = "c_void_p"
            elif raw.endswith("*"):
                spec["kind"] = "voidp"
                spec["ctype"] = "c_void_p"
            else:
                sc = self.ctype_scalar(t)
                if not sc:
                    raise ValueError("type " + t)
                spec["kind"] = "scalar"
                spec["ctype"] = sc
            out.append(spec)
            # a count right after an input array is filled in from it
            if spec["kind"] in ("in_array", "strlist", "vec_array") and nxt is not None and \
                    self.ctype_scalar(nxt["type"]) in ("c_int", "c_uint", "c_size_t") and \
                    re.search(r"count|num_|_size$|^n$", nxt["name"]) and "stride" not in nxt["name"]:
                out.append({"c": nxt["name"], "py": None, "type": nxt["type"], "kind": "count",
                            "of": spec["py"], "ctype": self.ctype_scalar(nxt["type"]), "default": None})
                i += 1
            i += 1
        return out

    def ret_info(self, ret):
        """(restype, wrapper expression template) for a C return type."""
        if ret in ("void", ""):
            return "None", "{}"
        if ret == "const char*":
            return "c_char_p", "_str({})"
        if ret in ("ImVec2_c", "ImVec4_c"):
            return ret[:-2], "{}"
        if ret == "ImTextureRef_c":
            return "ImTextureRef", "{}"
        if ret == "ImColor_c":
            raise ValueError("ImColor return")
        sc = self.ctype_scalar(ret)
        if sc:
            return sc, "{}"
        raw = ret.replace("const ", "").strip()
        if raw.endswith("*") and raw.count("*") == 1 and self.is_struct(raw[:-1].strip()):
            cls = self.class_name(self.resolve(raw[:-1].strip()))
            return f"POINTER({cls})", "_contents({})"
        if raw.endswith("*"):
            return "c_void_p", "{}"
        raise ValueError("return " + ret)

    def gen_function(self, o, pyfunc, method_of=None):
        args = o["argsT"]
        defaults = o.get("defaults", {})
        specs = self.classify(args, defaults, o)
        restype, rwrap = self.ret_info(o.get("ret", "void"))
        cname = o["ov_cimguiname"]
        argtypes = []
        for s in specs:
            if s["kind"] == "varargs":
                continue
            if s["kind"] == "self":
                argtypes.append("c_void_p")
            else:
                argtypes.append(s["ctype"])
        has_varargs = any(s["kind"] == "varargs" for s in specs)
        fmt_spec = None
        if has_varargs:
            # the format argument just before "..." becomes a plain text parameter
            idx = [k for k, s in enumerate(specs) if s["kind"] == "varargs"][0]
            fmt_spec = specs[idx - 1]
            fmt_spec["kind"] = "fmt"
            fmt_spec["py"] = TEXT_PARAM if fmt_spec["py"] == "fmt" else fmt_spec["py"]
            argtypes.append("c_char_p")  # the %s argument
        handle = "_" + cname
        w = self.out.append
        w(f"{handle} = _fn({cname!r}, {restype}, [{', '.join(argtypes)}])\n")

        params, pre, call, outs = [], [], [], []
        seen_default = False
        for s in specs:
            k = s["kind"]
            py = s["py"]
            if k == "self":
                params.append("self")
                call.append("_addr(self)")
                continue
            if k == "varargs":
                call.append("_s(" + fmt_spec["py"] + ")")
                continue
            if k == "null":
                call.append("None")
                continue
            if k == "count":
                call.append(f"_n_{s['of']}")
                continue
            if k == "out":
                pre.append(f"_o_{py} = {s['elem']}()")
                call.append(f"byref(_o_{py})")
                outs.append((f"_o_{py}.value", False, py))
                continue
            d = s["default"]
            if d is not None:
                lit = self.default_literal(d, s["type"])
                if k == "fmt":
                    lit = repr(json.loads(d)) if d.startswith('"') else "None"
                params.append(f"{py}={lit}")
                seen_default = True
            else:
                if seen_default:
                    raise ValueError("non-default after default")
                params.append(py)
            if k == "fmt":
                call.append('b"%s"')
            elif k == "str":
                call.append(f"_s({py})")
            elif k == "scalar":
                call.append(py)
            elif k == "vec":
                call.append(f"_{s['ctype'].lower()}({py})")
            elif k == "texref":
                call.append(f"_texref({py})")
            elif k == "ref":
                call.append(f"_addr({py})")
            elif k == "voidp":
                call.append(py)
            elif k == "strlist":
                pre.append(f"_a_{py}, _n_{py} = _strlist({py})")
                call.append(f"_a_{py}")
            elif k == "in_array":
                pre.append(f"_a_{py}, _n_{py} = _in_array({py}, {s['elem']})")
                call.append(f"_a_{py}")
            elif k == "vec_array":
                pre.append(f"_a_{py}, _n_{py} = _vec_array({py}, {s['elem']})")
                call.append(f"_a_{py}")
            elif k == "inout":
                optional = d in ("NULL", "nullptr")
                if optional:
                    pre.append(f"_v_{py} = None if {py} is None else {s['elem']}({py})")
                    call.append(f"None if _v_{py} is None else byref(_v_{py})")
                    outs.append((f"(None if _v_{py} is None else _v_{py}.value)", py, py))
                else:
                    pre.append(f"_v_{py} = {s['elem']}({py})")
                    call.append(f"byref(_v_{py})")
                    outs.append((f"_v_{py}.value", False, py))
            elif k == "inout_array":
                pre.append(f"_v_{py} = ({s['elem']} * {s['n']})(*{py})")
                call.append(f"_v_{py}")
                outs.append((f"list(_v_{py})", False, py))
            else:
                raise ValueError("kind " + k)
        sig = ", ".join(params)
        w(f"def {pyfunc}({sig}):\n")
        doc = self.doc(o, specs)
        if doc:
            w(f"    {doc!r}\n")
        for p in pre:
            w(f"    {p}\n")
        w(f"    _r = {handle}({', '.join(call)})\n")
        result = rwrap.format("_r")
        if not outs:
            w(f"    return {result}\n" if restype != "None" else "")
            if restype == "None":
                w("    return None\n")
        else:
            optional = [o_ for o_ in outs if o_[1]]
            required = [o_ for o_ in outs if not o_[1]]
            parts = ([result] if restype != "None" else []) + [e for e, _, _ in required]
            if optional:
                # returned only when the caller passed them
                opt = optional[0]
                w(f"    if {opt[1]} is None:\n")
                w(f"        return {self.tuple_expr(parts)}\n")
                w(f"    return {self.tuple_expr(parts + [opt[0]])}\n")
            else:
                w(f"    return {self.tuple_expr(parts)}\n")
        w("\n")
        return True

    @staticmethod
    def tuple_expr(parts):
        if not parts:
            return "None"
        if len(parts) == 1:
            return parts[0]
        return "(" + ", ".join(parts) + ")"

    def doc(self, o, specs):
        comment = (o.get("comment") or "").strip().lstrip("/").strip()
        sig = o.get("ret", "void") + " " + o["funcname"] + o.get("signature", o.get("args", ""))
        return (sig + ("\n" + comment if comment else "")).strip()

    def gen_functions(self):
        w = self.out.append
        w("# ------------------------------------------------------------------ functions\n")
        for key, overloads in self.defs.items():
            for idx, o in enumerate(overloads):
                loc = o.get("location", "")
                cname = o["ov_cimguiname"]
                public = loc.startswith("imgui:")
                internal_ok = loc.startswith("imgui_internal:") and cname.startswith(INTERNAL_PREFIXES)
                if not (public or internal_ok):
                    continue
                if o.get("constructor") or o.get("destructor") or o.get("templated"):
                    continue
                if cname in SKIP_FUNCS or any(p.search(cname) for p in SKIP_PATTERNS):
                    continue
                st = o.get("stname", "")
                if st:
                    if st not in self.struct_set or st in RUNTIME_STRUCTS or o["funcname"].startswith("_"):
                        continue
                base = snake(o["funcname"])
                suffix = snake(cname[len(key) + 1:]) if len(overloads) > 1 and cname.startswith(key + "_") else ""
                name = base if idx == 0 or not suffix else base + "_" + suffix
                pyfunc = f"_{self.class_name(st)}_{name}" if st else name
                start = len(self.out)
                try:
                    self.gen_function(o, pyfunc)
                except (ValueError, KeyError) as e:
                    del self.out[start:]
                    self.skipped.append(f"{cname}: {e}")
                    continue
                if st:
                    cls = self.class_name(st)
                    self.out.append(f"{cls}.{name} = {pyfunc}\n")
                    if idx == 0 and suffix:
                        self.out.append(f"{cls}.{base}_{suffix} = {pyfunc}\n")
                    self.out.append("\n")
                else:
                    self.exported.append(pyfunc)
                    if idx == 0 and suffix:
                        self.out.append(f"{base}_{suffix} = {pyfunc}\n\n")
                        self.exported.append(f"{base}_{suffix}")

    # ---------------------------------------------------------------- output

    def write(self):
        head = ['"""Generated by tools/gen_imgui.py from cimgui (Dear ImGui, docking branch). Do not edit."""\n',
                "# flake8: noqa\n",
                "from ctypes import *\n",
                "from ._runtime import (_fn, _s, _str, _addr, _contents, _imvec2, _imvec4, _strlist,\n",
                "                       _in_array, _vec_array, _deref_property, _Struct, _StorageValue,\n",
                "                       ImVec2, ImVec4, ImVector)\n\n"]
        self.gen_structs()
        self.gen_enums()
        self.gen_functions()
        names = sorted(set(self.exported))
        tail = ["\n__all__ = [\n"] + [f"    {n!r},\n" for n in names] + ["]\n"]
        with open(OUT_PY, "w", encoding="utf-8") as f:
            f.writelines(head + self.out + tail)
        with open(OUT_INC, "w", encoding="utf-8") as f:
            f.write("// Generated by tools/gen_imgui.py: sizes and field offsets of the structs Python mirrors.\n")
            f.write("static const AimStruct aim_structs[] = {\n")
            for name in self.public_structs:
                f.write(f'    {{"{name}", sizeof({name})}},\n')
            f.write("};\n")
            f.write("static const AimField aim_fields[] = {\n")
            for name, cfield, py in self.layout:
                f.write(f'    {{"{name}", "{py}", offsetof({name}, {cfield})}},\n')
            f.write("};\n")
        print(f"{len(names)} names, {len(self.layout)} fields; skipped {len(self.skipped)}:")
        for s in self.skipped:
            print("  ", s)


if __name__ == "__main__":
    Gen(sys.argv[1]).write()
