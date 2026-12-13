"""A local web GUI for browsing kits, editing assets and recipes, and building packs.

    python -m procibattle gui            # then open http://127.0.0.1:8765/

It serves only on this computer (127.0.0.1). The page (static/, with three.js
bundled) talks to a small JSON API:

    GET  /api/kits                         kits, assets, variants and params
    GET  /api/atlas/<layout>.png?style=&tile=
    GET  /api/thumb?asset=&variant=&seed=&size=      a rendered PNG
    POST /api/build   {asset | recipe, variant, seed, params}
                      -> {glb (base64, with its clips), meta, clips}
    POST /api/render  the same spec plus size -> PNG
    GET  /api/recipes                      the recipes folder
    GET  /api/recipes/<name>               one recipe
    PUT  /api/recipes/<name>               save (and register) a recipe
    POST /api/pack    {items: [{spec, variants, seeds}], formats, style, tile, vpm, clips}
                      -> {job}; GET /api/jobs/<job> for progress,
                      GET /api/jobs/<job>/pack.zip when it is done

A spec names an asset ({"asset": "cyber/tower", "variant": "pagoda"}) or
carries a whole recipe ({"recipe": {...}}). Needs numpy (for atlases and
thumbnails).
"""

import base64
import io
import json
import mimetypes
import os
import tempfile
import threading
import traceback
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .. import assembly as asm
from .. import atlas, gltf, mesh, pngio, recipe, registry, render, texgen, voxel

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STYLES = ["textured", "flat", "clay"]
BUILD_LOCK = threading.Lock()  # recipe builds keep module state: one build at a time


# --------------------------------------------------------------------------- models

def catalogue():
    out = {}
    for a in registry.assets():
        params = {}
        for k, p in a.params.items():
            kind = "choice" if p.choices is not None else "bool" if isinstance(p.default, bool) else \
                "int" if isinstance(p.default, int) else "float"
            params[k] = {"default": p.default, "lo": p.lo, "hi": p.hi, "doc": p.doc, "choices": p.choices, "type": kind}
        out.setdefault(a.kit, []).append({
            "id": a.id, "name": a.name, "kit": a.kit, "variants": a.variants, "tags": sorted(a.tags),
            "layout": a.layout, "doc": a.doc or (a.builder.__doc__ or "").strip().split("\n\n")[0],
            "params": params, "recipe": getattr(a, "recipe", None)})
    layouts = {a.layout for a in registry.assets()}
    return {"kits": [{"kit": k, "assets": v} for k, v in sorted(out.items())], "styles": STYLES,
            "primitives": recipe.PRIMITIVES, "layouts": {n: atlas.layout(n).slots for n in sorted(layouts)}}


def build(spec):
    """(model, clips) for a spec (see the module docstring)."""
    seed = int(spec.get("seed", 0))
    params = dict(spec.get("params") or {})
    variant = spec.get("variant") or None
    with BUILD_LOCK:
        if "recipe" in spec:
            r = recipe.validate(spec["recipe"])
            model = recipe.build(r, seed, variant, **params)
            clips = recipe.clips(r, seed, variant, **params)
            return model, clips
        asset = registry.get(spec["asset"])
        model = asset.build(variant, seed, **params)
        defaults = {k: p.default for k, p in asset.params.items()}
        if asset.clips_take_params:
            clips = asset.clips(model.meta["variant"], seed, **params)
        elif all(model.meta.get("params", {}).get(k) == v for k, v in defaults.items()):
            clips = asset.clips(model.meta["variant"], seed)
        elif model.meta.get("joints"):  # other params: move the joints of this build, under the usual clip name
            name = next((k for k in asset.clips(model.meta["variant"], seed) if k != "idle"), "work")
            clips = asm.joint_clips(lambda: asset.build(variant, seed, **params), 8, 8, name)
        else:
            clips = None
        return model, clips


def glb_bytes(model, clips, style="textured", tile=64):
    layout = model.meta.get("atlas", "rts")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "model.glb")
        gltf.export(model, path, texture_uri=f"/api/atlas/{layout}.png?style={style}&tile={tile}", clips=clips)
        with open(path, "rb") as f:
            return f.read()


def summary(model):
    meta = model.meta
    return {"name": model.name, "triangles": model.triangle_count(), "parts": list(model.parts),
            "atlas": meta.get("atlas", "rts"), "sockets": meta.get("sockets", {}), "joints": meta.get("joints", []),
            "params": meta.get("params", {}), "variant": meta.get("variant"), "seed": meta.get("seed"),
            "materials": sorted({t[6] for p in model.parts.values() for t in p.mesh.tris})}


class Atlases:
    """Atlas images and PNGs, made once per (layout, style, tile)."""

    def __init__(self):
        self.images, self.pngs = {}, {}
        self.lock = threading.Lock()

    def image(self, layout, style="textured", tile=64):
        key = (layout, style, tile)
        with self.lock:
            if key not in self.images:
                self.images[key] = texgen.atlas_image(layout=layout, tile=tile, style=style)
            return self.images[key]

    def png(self, layout, style="textured", tile=64):
        key = (layout, style, tile)
        if key not in self.pngs:
            self.pngs[key] = pngio.encode_png(self.image(layout, style, tile))
        return self.pngs[key]


def render_png(model, atlases, size=160, style="textured"):
    img = atlases.image(model.meta.get("atlas", "rts"), "flat" if style == "flat" else "textured", 64)
    return pngio.encode_png(render.render(model, img, size, 35, 28, shadow="under"))


# --------------------------------------------------------------------------- packs

def seeds_of(text):
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if "-" in part[1:]:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out or [0]


def pack_items(items):
    """[(file stem, spec)] for every variant and seed of every item."""
    out = []
    for item in items:
        spec = dict(item["spec"])
        if "recipe" in spec:
            name = spec["recipe"]["name"]
            variants = item.get("variants") or [spec.get("variant") or "default"]
        else:
            asset = registry.get(spec["asset"])
            name = asset.id.replace("/", "_")
            variants = asset.variants if item.get("variants") == "all" else \
                (item.get("variants") or [spec.get("variant") or asset.variants[0]])
        for v in variants:
            for s in seeds_of(item.get("seeds", spec.get("seed", 0))):
                out.append((f"{name}_{v}_{s}", dict(spec, variant=v, seed=s)))
    return out


class Job:
    def __init__(self, items, options, atlases):
        self.id = uuid.uuid4().hex[:12]
        self.items, self.options, self.atlases = items, options, atlases
        self.done, self.total, self.status, self.error, self.zip = 0, 0, "queued", None, None

    def state(self):
        return {"id": self.id, "done": self.done, "total": self.total, "status": self.status, "error": self.error}

    def run(self):
        try:
            self.status = "building"
            opts = self.options
            formats = set(opts.get("formats") or ["glb"])
            style, tile = opts.get("style", "textured"), int(opts.get("tile", 64))
            todo = pack_items(self.items)
            self.total = len(todo)
            buf = io.BytesIO()
            layouts, manifest = set(), []
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for stem, spec in todo:
                    model, clips = build(spec)
                    layout = model.meta.get("atlas", "rts")
                    layouts.add(layout)
                    tex = f"atlas_{layout}" + ("" if style == "textured" else f"_{style}") + ".png"
                    with tempfile.TemporaryDirectory() as d:
                        if "glb" in formats:
                            gltf.export(model, os.path.join(d, stem + ".glb"), texture_uri=f"../textures/{tex}",
                                        clips=clips if opts.get("clips", True) else None)
                        if "obj" in formats:
                            mesh.export_obj(model, os.path.join(d, stem + ".obj"), texture=f"../textures/{tex}")
                        if "vox" in formats:
                            vox = voxel.voxelize_frames([model], self.atlases.image(layout, style, tile),
                                                        int(opts.get("vpm", 16)), "thin")
                            voxel.write_vox(vox[0], os.path.join(d, stem + ".vox"))
                        mesh.export_meta(model, os.path.join(d, stem + ".json"))
                        for fn in sorted(os.listdir(d)):
                            z.write(os.path.join(d, fn), f"models/{fn}")
                    if "recipe" in spec:
                        z.writestr(f"recipes/{spec['recipe']['name']}.json", json.dumps(spec["recipe"], indent=2))
                    manifest.append({"file": stem, "spec": {k: v for k, v in spec.items() if k != "recipe"},
                                     "triangles": model.triangle_count()})
                    self.done += 1
                for layout in sorted(layouts):
                    tex = f"atlas_{layout}" + ("" if style == "textured" else f"_{style}") + ".png"
                    z.writestr(f"textures/{tex}", self.atlases.png(layout, style, tile))
                z.writestr("manifest.json", json.dumps({"options": opts, "models": manifest}, indent=1))
            self.zip = buf.getvalue()
            self.status = "done"
        except Exception as e:  # reported to the page
            self.status, self.error = "failed", f"{type(e).__name__}: {e}"
            traceback.print_exc()


# --------------------------------------------------------------------------- HTTP

class App:
    def __init__(self, recipes_dir="recipes"):
        self.recipes_dir = recipes_dir
        self.atlases = Atlases()
        self.thumbs = {}
        self.jobs = {}


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "procibattle"

        def log_message(self, fmt, *args):  # quiet: only errors are printed
            pass

        # replies
        def send(self, body, ctype="application/json", status=200, cache=False):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def fail(self, status, message):
            self.send({"error": message}, status=status)

        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def guard(self, fn, *args):
            try:
                fn(*args)
            except (ValueError, KeyError, TypeError) as e:  # bad specs, unknown assets, bad recipes
                self.fail(400, f"{type(e).__name__}: {e}")
            except Exception as e:
                traceback.print_exc()
                self.fail(500, f"{type(e).__name__}: {e}")

        # routes
        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[-1] for k, v in parse_qs(url.query).items()}
            p = url.path
            if p == "/":
                p = "/index.html"
            if p == "/api/kits":
                self.guard(lambda: self.send(catalogue()))
            elif p.startswith("/api/atlas/") and p.endswith(".png"):
                layout = p[len("/api/atlas/"):-4]
                self.guard(lambda: self.send(app.atlases.png(layout, q.get("style", "textured"),
                                                             int(q.get("tile", 64))), "image/png", cache=True))
            elif p == "/api/thumb":
                self.guard(self.thumb, q)
            elif p == "/api/recipes":
                self.guard(self.list_recipes)
            elif p.startswith("/api/recipes/"):
                self.guard(self.get_recipe, p[len("/api/recipes/"):])
            elif p.startswith("/api/jobs/"):
                self.guard(self.job, p[len("/api/jobs/"):])
            else:
                self.static(p)

        def do_POST(self):
            p = urlparse(self.path).path
            if p == "/api/build":
                self.guard(self.build)
            elif p == "/api/render":
                self.guard(self.render)
            elif p == "/api/pack":
                self.guard(self.pack)
            else:
                self.fail(404, "no such endpoint")

        def do_PUT(self):
            p = urlparse(self.path).path
            if p.startswith("/api/recipes/"):
                self.guard(self.put_recipe, p[len("/api/recipes/"):])
            else:
                self.fail(404, "no such endpoint")

        def static(self, p):
            path = os.path.realpath(os.path.join(STATIC, p.lstrip("/")))
            if not path.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(path):
                self.fail(404, "not found")
                return
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            if path.endswith(".js"):
                ctype = "text/javascript"
            with open(path, "rb") as f:
                self.send(f.read(), ctype, cache="/vendor/" in path)

        # API
        def build(self):
            spec = self.body()
            model, clips = build(spec)
            style, tile = spec.get("style", "textured"), int(spec.get("tile", 64))
            glb = glb_bytes(model, clips, "flat" if style == "flat" else "textured", tile)
            self.send({"glb": base64.b64encode(glb).decode(), "meta": summary(model),
                       "clips": sorted(clips) if clips else []})

        def render(self):
            spec = self.body()
            model, _ = build(spec)
            self.send(render_png(model, app.atlases, int(spec.get("size", 160)), spec.get("style", "textured")),
                      "image/png")

        def thumb(self, q):
            key = (q["asset"], q.get("variant"), int(q.get("seed", 0)), int(q.get("size", 128)))
            if key not in app.thumbs:
                with BUILD_LOCK:
                    model = registry.get(key[0]).build(key[1] or None, key[2])
                app.thumbs[key] = render_png(model, app.atlases, key[3])
            self.send(app.thumbs[key], "image/png", cache=True)

        def list_recipes(self):
            out = []
            for a in registry.assets(kit=recipe.KIT):
                r = a.recipe
                out.append({"name": r["name"], "doc": r.get("doc", ""), "base": r["base"], "id": a.id,
                            "steps": len(r.get("steps", []))})
            self.send(out)

        def get_recipe(self, name):
            self.send(registry.get(f"{recipe.KIT}/{name}").recipe)

        def put_recipe(self, name):
            r = recipe.validate(self.body())
            if r["name"] != name:
                raise ValueError(f"the recipe is called {r['name']!r}, not {name!r}")
            with BUILD_LOCK:
                recipe.build(r)  # it must build before it is saved
            path = recipe.save(r, os.path.join(app.recipes_dir, name + ".json"))
            asset = recipe.register(r, path)
            app.thumbs = {k: v for k, v in app.thumbs.items() if k[0] != asset.id}
            self.send({"saved": path, "id": asset.id})

        def pack(self):
            body = self.body()
            if not body.get("items"):
                raise ValueError("the pack is empty")
            job = Job(body["items"], body.get("options", {}), app.atlases)
            app.jobs[job.id] = job
            threading.Thread(target=job.run, daemon=True).start()
            self.send(job.state())

        def job(self, rest):
            jid, _, tail = rest.partition("/")
            job = app.jobs[jid]
            if tail == "pack.zip":
                if job.zip is None:
                    raise ValueError("the pack is not ready")
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="procibattle_pack.zip"')
                self.send_header("Content-Length", str(len(job.zip)))
                self.end_headers()
                self.wfile.write(job.zip)
            else:
                self.send(job.state())

    return Handler


def make_server(port=8765, recipes_dir="recipes"):
    """The GUI's HTTP server on 127.0.0.1:port (0 picks a free port)."""
    registry.kits()  # load every kit (and recipes/) before the first request
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(App(recipes_dir)))


def serve(port=8765, open_browser=False, recipes_dir="recipes"):
    """Serve the GUI until interrupted."""
    httpd = make_server(port, recipes_dir)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"procibattle GUI on {url} (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
