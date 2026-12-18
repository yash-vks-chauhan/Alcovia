"""Gives a sculpted landscape rock, snow and light in Blender, then bakes it for the website.

    blender -b --factory-startup -P render.py -- <name> <build> <land> [size] [samples] [cpu]

Reads <build>/<name>.f32 and writes <name>.webp, <name>-small.webp and <name>-snow.jpg to <land>.
Second of three steps. Takes about eight minutes on a laptop GPU at the default 4096 pixels and
56 samples. Try 1024 and 8 while making changes. Add cpu if the graphics card runs out of memory:
slower, but it needs none.

The browser draws a 512 x 512 mesh. Cycles lights exactly that mesh, so nothing slides about when
the light is laid over it. Rock finer than the mesh can hold is carried by the normals, and by the
shade it casts on itself. Writes <build>/<name>.u16 as well: the heights of that mesh.

Website coordinates (x, height, z) become Blender (x, -z, height).
"""

import json
import math
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

name, raw, out, *rest = sys.argv[sys.argv.index("--") + 1 :]
sizes = [int(word) for word in rest if word.isdigit()]
PIXELS, SAMPLES = (sizes + [4096, 56][len(sizes) :])[:2]
SIZE, FULL, WEB, FINE, MESH = 24.0, 7.0, 512, 1024, 1792
SOFT = 7  # how far the ground is softened before distances are measured on it (see ease)
SUN = np.array([-0.9, 0.466, 0.22])  # towards the sun, in website coordinates
began = time.time()


def say(*words):
    print(f"[{time.time() - began:6.1f}s]", *words, flush=True)


# ---------------------------------------------------------------- grids


def resize(grid, n):
    """Smooth (cubic) resample of a square grid."""
    m = grid.shape[0]
    at = np.linspace(0, m - 1, n)
    i = np.clip(np.floor(at).astype(int), 0, m - 2)
    t = (at - i).astype(np.float32)
    near = [np.clip(i + k, 0, m - 1) for k in (-1, 0, 1, 2)]
    weight = [
        0.5 * (-t + 2 * t**2 - t**3),
        0.5 * (2 - 5 * t**2 + 3 * t**3),
        0.5 * (t + 4 * t**2 - 3 * t**3),
        0.5 * (-(t**2) + t**3),
    ]
    rows = sum(grid[k] * w[:, None] for k, w in zip(near, weight))
    return sum(rows[:, k] * w[None, :] for k, w in zip(near, weight)).astype(np.float32)


def linear(grid, n):
    """The interpolation a GPU does across the website's mesh."""
    m = grid.shape[0]
    at = np.linspace(0, m - 1, n)
    i = np.clip(np.floor(at).astype(int), 0, m - 2)
    t = (at - i).astype(np.float32)
    rows = grid[i] * (1 - t)[:, None] + grid[i + 1] * t[:, None]
    return (rows[:, i] * (1 - t) + rows[:, i + 1] * t).astype(np.float32)


def upto(total, at, axis):
    """Read a running total at any position. Sample i covers i - 0.5 to i + 0.5."""
    at = np.clip(at + 0.5, 0, total.shape[axis] - 1)
    low = np.minimum(np.floor(at).astype(int), total.shape[axis] - 2)
    part = (at - low).reshape((-1, 1) if axis == 0 else (1, -1))
    return np.take(total, low, axis) * (1 - part) + np.take(total, low + 1, axis) * part


def average(grid, low, high):
    """Area averages of a square grid between the given positions, along both axes."""
    for axis in (0, 1):
        total = np.insert(np.cumsum(grid, axis=axis, dtype=np.float64), 0, 0, axis=axis)
        span = (high - low).reshape((-1, 1) if axis == 0 else (1, -1))
        grid = (upto(total, high, axis) - upto(total, low, axis)) / span
    return grid.astype(np.float32)


def shrink(grid, m):
    """Fewer vertices. Averaging makes the coarse mesh pass through the middle of the detail."""
    n = grid.shape[0]
    at, half = np.linspace(0, n - 1, m), (n - 1) / (m - 1) / 2
    return average(grid, np.maximum(at - half, -0.5), np.minimum(at + half, n - 0.5))


def downscale(grid, m):
    """Fewer pixels. Averaging keeps fine rock from shimmering or blurring."""
    edge = np.linspace(0, grid.shape[0], m + 1) - 0.5
    return average(grid, edge[:-1], edge[1:])


def blur(grid, r):
    for _ in range(3):
        for axis in (0, 1):
            pad = [(r + 1, r) if k == axis else (0, 0) for k in (0, 1)]
            total = np.cumsum(np.pad(grid, pad, mode="edge"), axis=axis, dtype=np.float64)
            span, end = 2 * r + 1, total.shape[axis]
            grid = (
                (np.take(total, range(span, end), axis) - np.take(total, range(end - span), axis))
                / span
            ).astype(np.float32)
    return grid


def step(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- solid noise, so rock never smears down a cliff


def dice(x, y, z, salt):
    """A repeatable random number per lattice cell."""
    h = (x * 374761393 + y * 668265263 + z * 1274126177 + salt * 362437) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1103515245) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF).astype(np.float32) / 0xFFFFFF


def solid(points, size, salt, octaves=4, gain=0.5, sharp=False):
    """Value noise through space. sharp=True gives creases, like cracked rock."""
    total, amp, norm = 0, 1.0, 0.0
    for o in range(octaves):
        p = [c / size for c in points]
        cell = [np.floor(c).astype(np.int64) for c in p]
        f = [(c - i).astype(np.float32) for c, i in zip(p, cell)]
        f = [t * t * (3 - 2 * t) for t in f]
        value = 0
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    w = (
                        (f[0] if a else 1 - f[0])
                        * (f[1] if b else 1 - f[1])
                        * (f[2] if c else 1 - f[2])
                    )
                    value = value + w * dice(cell[0] + a, cell[1] + b, cell[2] + c, salt + o * 17)
        if sharp:
            value = (1 - np.abs(value * 2 - 1)) ** 2
        total = total + amp * value
        norm += amp
        amp *= gain
        size *= 0.49
    return (total / norm).astype(np.float32)


def facets(points, size, salt):
    """Broken blocks: every cell is a flat face tilted its own way, with a crack where two meet."""
    p = [(c / size).astype(np.float32) for c in points]
    cell = [np.floor(c).astype(np.int64) for c in p]
    best = np.full(points[0].shape, 1e9, np.float32)
    second = best.copy()
    face = np.zeros_like(best)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for c in (-1, 0, 1):
                at = (cell[0] + a, cell[1] + b, cell[2] + c)
                d = [
                    (i + dice(*at, salt + k) - q).astype(np.float32)
                    for k, (i, q) in enumerate(zip(at, p))
                ]
                far = d[0] ** 2 + d[1] ** 2 + d[2] ** 2
                tilt = sum((dice(*at, salt + 5 + k) - 0.5) * e for k, e in enumerate(d)) * 2.2
                tilt = (tilt + dice(*at, salt + 9) - 0.5).astype(np.float32)
                closer = far < best
                second = np.where(closer, best, np.minimum(second, far))
                face = np.where(closer, tilt, face)
                best = np.where(closer, far, best)
    return face, np.clip((np.sqrt(second) - np.sqrt(best)) * 3.2, 0, 1)


# ---------------------------------------------------------------- ground


def build():
    """Heights with rock and snow on them, the snow cover, and the bedding for the rock's colour."""
    n, cell = MESH, SIZE / (MESH - 1)
    h = resize(np.fromfile(f"{raw}/{name}.f32", np.float32).reshape(FINE, FINE), n)
    line = np.linspace(-SIZE / 2, SIZE / 2, n, dtype=np.float32)
    x, z = np.meshgrid(line, line)
    ground = h.copy()
    gz, gx = np.gradient(blur(h, 4), cell)
    slope = np.hypot(gx, gz)
    cliff = step(0.8, 1.7, slope)
    out_ = np.sqrt(1 + np.minimum(slope, 1.3) ** 2)  # outward push, expressed as height
    at = (x, h, z)

    # Bedding: thin tilted layers, some hard, some soft.
    bend = x * 0.16 - z * 0.09 + 0.5 * (solid(at, 2.4, 3) - 0.5)
    bed = (h + bend) / 0.115
    k = np.floor(bed)
    hard = dice(k.astype(np.int64), k.astype(np.int64) * 0, k.astype(np.int64) * 0, 91)
    shelf = step(0.25, 0.8, bed - k) - (bed - k)
    h = h + cliff * shelf * 0.115 * (0.35 + 1.5 * hard) * (
        1 - 0.65 * step(1.5, 2.8, slope)
    )  # thin beds blur on sheer walls
    say("bedding")

    # Some walls are clean and some are shattered.
    broken = 0.25 + 1.25 * step(0.36, 0.68, solid(at, 1.9, 61, 3))
    for size, amp, salt in ((0.62, 0.040, 11), (0.27, 0.034, 23), (0.12, 0.019, 37)):
        face, crack = facets(at, size, salt)
        h = h + cliff * broken * out_ * amp * (face * 1.5 - (1 - crack) ** 2 * 0.5)
        say("broken rock", size)
    h = h + cliff * 0.05 * (solid(at, 0.5, 51, 5, 0.55, True) - 0.5) * out_

    # Boulders and gravel on the open ground.
    face, _ = facets(at, 0.16, 71)
    rubble = step(0.62, 0.8, solid(at, 1.1, 77, 4)) * (1 - cliff)
    h = h + rubble * 0.05 * np.maximum(0, face)

    # Snow stays where it is flat, sheltered or high, and is scoured off ridges.
    gz, gx = np.gradient(blur(h, 1), cell)
    fine = np.hypot(gx, gz)
    hollow = blur(ground, 10) - ground
    bowl = blur(ground, 46) - ground
    nook = blur(h, 3) - h
    lee = (gx * 0.9 + gz * 0.2) / (fine + 0.4)
    regional = blur(fine, 7)
    ledge = (
        np.clip((regional - fine) / (regional + 0.35) - 0.09, 0, 0.5) * cliff
    )  # where a cliff steps back
    mottle = solid(at, 1.6, 101, 5, 0.55)
    flute = solid((x * 2.6, h * 0.5, z * 2.6), 0.55, 113, 3)  # runnels that follow the fall line
    snow = (
        1.28
        - 0.26 * np.minimum(fine, 3.2)
        - 0.21 * np.minimum(slope, 3.0)
        + 4.5 * hollow
        + 1.1 * bowl
        + 6 * np.clip(nook, -0.03, 0.05)
        + 3.6 * ledge * step(0.28, 0.56, solid(at, 1.4, 171, 3))
        + 0.16 * lee
        + 0.62 * (mottle - 0.5)
        + 0.34 * (flute - 0.5) * cliff
        + 0.15 * (ground - 2.6)
    )
    snow = step(0.40, 0.66, snow)
    snow *= step(
        0.9, 2.1, ground + 3.0 * (solid(at, 2.4, 131, 5) - 0.5) + 5 * np.clip(hollow, 0, 0.2)
    )
    snow = blur(snow.astype(np.float32), 1)
    say("snow")

    # Deep snow buries the rock and lies in soft drifts; thin snow only whitens it.
    depth = blur(snow.astype(np.float32), 2)
    cover = step(0.35, 0.9, depth)
    drift = blur(ground, 4) + 0.026 + 0.012 * (solid(at, 0.7, 151, 3) - 0.5)
    h = h * (1 - cover * 0.86) + np.maximum(drift, h) * cover * 0.86
    return (
        x,
        z,
        h.astype(np.float32),
        snow.astype(np.float32),
        (0.65 * hard + 0.35 * shelf).astype(np.float32),
    )


def shade(h):
    """What small rock does to its own light: crevices are darker, and each block shades the next."""
    cell = SIZE / (MESH - 1)
    crevice = np.clip((blur(h, 4) - h) / 0.045, -1, 1)
    tone = 1 - 0.34 * np.maximum(crevice, 0) + 0.16 * np.maximum(-crevice, 0)
    flat = math.hypot(SUN[0], SUN[2])
    lit = np.ones_like(h)
    for far in np.geomspace(1.5 * cell, 0.42, 11):
        i, j = round(SUN[0] / flat * far / cell), round(SUN[2] / flat * far / cell)
        over = np.roll(h, (-j, -i), (0, 1)) - h - far * SUN[1] / flat
        lit = np.minimum(lit, 1 - np.clip(over / 0.02, 0, 1) * (1 - far / 0.6))
    return (tone * (0.42 + 0.58 * blur(lit.astype(np.float32), 1))).astype(np.float32)


def ease(grid, reach):
    """Three running averages along each axis, close to a Gaussian.

    Distances measured on this softened surface agree from one row to the next. Measured on the
    rock itself they do not, and the texture folds over itself beside every spire.
    """
    width = 2 * reach + 1
    for axis in (1, 0):
        for _ in range(3):
            pad = np.pad(
                grid, [(reach + 1, reach) if k == axis else (0, 0) for k in (0, 1)], mode="edge"
            )
            total, at = np.cumsum(pad, axis=axis), np.arange(grid.shape[axis])
            grid = (np.take(total, at + width, axis) - np.take(total, at, axis)) / width
    return grid


def unwrap(web):
    """Texture coordinates by distance walked over the ground, not by distance on the map.

    The website computes the same numbers from the same 16-bit heights and the same SOFT (see
    land.js). Middle distance matters most on screen, so it also gets extra room.
    """
    cell = SIZE / (WEB - 1)
    mid = (np.arange(WEB - 1) + 0.5) * cell - SIZE / 2
    across = 0.3 + 0.7 * (1 - np.clip((np.abs(mid) - 8) / 3.5, 0, 1))
    depth = 0.3 + 0.7 * (1 - np.clip((-4.5 - mid) / 4, 0, 1)) * (
        1 - np.clip((mid - 3.5) / 4.5, 0, 1)
    )
    web = ease(web, SOFT)

    def walk(along, weight):
        length = np.cumsum(np.sqrt(cell**2 + np.diff(along, axis=1) ** 2) * weight, axis=1)
        return np.concatenate([np.zeros((WEB, 1)), length], 1) / length[:, -1:]

    return linear(walk(web, across), MESH), linear(walk(web.T, depth).T, MESH)


# ---------------------------------------------------------------- scene

x, z, h, snow, bedding = build()
stored = np.clip(np.round(shrink(h, WEB) / FULL * 65535), 0, 65535).astype(np.uint16)
stored.tofile(f"{raw}/{name}.u16")
with open(f"{raw}/{name}-baked.json", "w") as note:
    json.dump({"soft": SOFT}, note)  # trails.js passes this on to the browser
web = stored.astype(np.float64) * FULL / 65535
u, v = unwrap(web)
gz, gx = np.gradient(h, SIZE / (MESH - 1))
facing = np.stack([-gx, gz, np.ones_like(gx)], -1) / np.sqrt(gx**2 + gz**2 + 1)[..., None]
cast = shade(h)
h = linear(web, MESH)  # from here on, the surface the browser draws
say("surface")
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
n = MESH
corner = (np.arange((n - 1) * n, dtype=np.int32).reshape(n - 1, n)[:, :-1]).ravel()
quads = np.stack([corner, corner + n, corner + n + 1, corner + 1], -1)
mesh = bpy.data.meshes.new("land")
mesh.vertices.add(n * n)
mesh.vertices.foreach_set("co", np.stack([x, -z, h], -1).astype(np.float32).ravel())
mesh.loops.add(quads.size)
mesh.loops.foreach_set("vertex_index", quads.ravel())
mesh.polygons.add(len(quads))
mesh.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
mesh.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
for label, data in (("snow", snow), ("bedding", bedding), ("cast", cast)):
    mesh.attributes.new(label, "FLOAT", "POINT").data.foreach_set("value", data.ravel())
mesh.attributes.new("facing", "FLOAT_VECTOR", "POINT").data.foreach_set(
    "vector", facing.astype(np.float32).ravel()
)
layer = mesh.uv_layers.new(name="walk")
walk = np.stack([u, 1 - v], -1).astype(np.float32).reshape(-1, 2)
layer.data.foreach_set("uv", walk[quads.ravel()].ravel())
mesh.update()
land = bpy.data.objects.new("land", mesh)
scene.collection.objects.link(land)
say(f"mesh, {len(quads) * 2 / 1e6:.1f}M triangles")

material = bpy.data.materials.new("mountain")
material.use_nodes = True
tree = material.node_tree
tree.nodes.clear()


def node(kind, inputs=None, **settings):
    made = tree.nodes.new(kind)
    for key, value in settings.items():
        setattr(made, key, value)
    for key, value in (inputs or {}).items():
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, made.inputs[key])
        else:
            made.inputs[key].default_value = value
    return made


def math_(op, a, b, clamp=False):
    return node("ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=clamp).outputs[0]


def ramp(value, lo, hi, a=0.0, b=1.0):
    return node("ShaderNodeMapRange", {0: value, 1: lo, 2: hi, 3: a, 4: b}, clamp=True).outputs[0]


place = node("ShaderNodeNewGeometry").outputs["Position"]
attribute = {
    k: node("ShaderNodeAttribute", attribute_name=k).outputs["Fac"]
    for k in ("snow", "bedding", "cast")
}
rough = node("ShaderNodeAttribute", attribute_name="facing").outputs["Vector"]
grain = node(
    "ShaderNodeTexNoise", {"Vector": place, "Scale": 5.5, "Detail": 10, "Roughness": 0.66}
).outputs[0]
grit = node(
    "ShaderNodeTexNoise", {"Vector": place, "Scale": 30, "Detail": 6, "Roughness": 0.6}
).outputs[0]
chips = node(
    "ShaderNodeTexVoronoi", {"Vector": place, "Scale": 17, "Randomness": 1.0}, feature="F1"
).outputs["Distance"]
streak = node(
    "ShaderNodeVectorMath", {0: place, 1: (3.2, 3.2, 0.55)}, operation="MULTIPLY"
).outputs[0]
stain = node(
    "ShaderNodeTexNoise", {"Vector": streak, "Scale": 2.2, "Detail": 6, "Roughness": 0.6}
).outputs[0]
height = node("ShaderNodeSeparateXYZ", {0: place}).outputs[2]

rock = math_(
    "ADD",
    math_("MULTIPLY", math_("POWER", grain, 2.4), 0.36),
    math_("MULTIPLY", attribute["bedding"], 0.05),
)
rock = math_("MULTIPLY", rock, ramp(stain, 0.30, 0.70, 0.55, 1.25))
rock = math_("MULTIPLY", rock, ramp(chips, 0.0, 0.55, 1.12, 0.82))
rock = math_("MULTIPLY", math_("ADD", rock, 0.008), ramp(height, 0.3, 3.2, 0.40, 1.2))
relief = math_(
    "SUBTRACT", math_("ADD", grain, math_("MULTIPLY", grit, 0.45)), math_("MULTIPLY", chips, 0.55)
)
bump_rock = node(
    "ShaderNodeBump", {"Strength": 0.85, "Distance": 0.05, "Height": relief, "Normal": rough}
).outputs[0]
bump_snow = node(
    "ShaderNodeBump", {"Strength": 0.10, "Distance": 0.02, "Height": grit, "Normal": rough}
).outputs[0]

# Besides the deep snow, every small ledge that faces up carries a dusting.
facing = node("ShaderNodeSeparateXYZ", {0: bump_rock}).outputs[2]
patch = node(
    "ShaderNodeTexNoise", {"Vector": place, "Scale": 0.75, "Detail": 4, "Roughness": 0.55}
).outputs[0]
dust = math_(
    "MULTIPLY",
    ramp(facing, 0.46, 0.74),
    ramp(math_("ADD", height, math_("MULTIPLY", patch, 6.0)), 5.2, 7.4),
)
edge = math_("ADD", attribute["snow"], math_("MULTIPLY", math_("SUBTRACT", grit, 0.5), 0.75))
deep = ramp(edge, 0.38, 0.62)
white = math_("MAXIMUM", deep, math_("MULTIPLY", dust, 0.42))
ice = math_("ADD", 0.80, math_("MULTIPLY", math_("SUBTRACT", grain, 0.5), 0.10))
colour = math_(
    "MULTIPLY",
    node("ShaderNodeMix", {0: white, 2: rock, 3: ice}, data_type="FLOAT").outputs[0],
    attribute["cast"],
)
normal = node("ShaderNodeMix", {0: deep, 4: bump_rock, 5: bump_snow}, data_type="VECTOR").outputs[1]
grey = node("ShaderNodeCombineColor", {0: colour, 1: colour, 2: colour}).outputs[0]
surface = node(
    "ShaderNodeBsdfDiffuse", {"Color": grey, "Roughness": 0.5, "Normal": normal}
).outputs[0]
node("ShaderNodeOutputMaterial", {"Surface": surface})
mesh.materials.append(material)

lamp = bpy.data.lights.new("sun", "SUN")
lamp.energy, lamp.angle = 7.2, math.radians(1.1)
sun = bpy.data.objects.new("sun", lamp)
sun.rotation_euler = Vector((-SUN[0], SUN[2], -SUN[1])).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(sun)
world = scene.world = bpy.data.worlds.new("sky")
world.use_nodes = True
sky = world.node_tree
back = sky.nodes.get("Background") or sky.nodes.new("ShaderNodeBackground")
back.inputs[0].default_value = (0.5, 0.5, 0.5, 1)
back.inputs[1].default_value = 0.27
if not back.outputs[0].links:
    end = sky.nodes.get("World Output") or sky.nodes.new("ShaderNodeOutputWorld")
    sky.links.new(back.outputs[0], end.inputs[0])

scene.render.engine = "CYCLES"
cycles = scene.cycles
choice = bpy.context.preferences.addons["cycles"].preferences
for kind in () if "cpu" in rest else ("METAL", "OPTIX", "CUDA", "HIP"):
    try:
        choice.compute_device_type = kind
    except TypeError:  # not offered on this machine
        continue
    choice.get_devices()
    for device in choice.devices:
        device.use = device.type == kind
        cycles.device = "GPU" if device.use else cycles.device
cycles.samples = SAMPLES
cycles.max_bounces = cycles.diffuse_bounces = 4
scene.view_settings.view_transform = "Raw"


def develop(light):
    """Scene light to 8-bit tone, with a shoulder so sunlit snow keeps its detail."""
    tone = light * (1 + light / 6.0) / (1 + light * 0.90)
    return np.clip((np.clip(tone, 0, 1) ** (1 / 2.2) - 0.03) / 0.955, 0, 1)


def save(tone, file, quality):
    n = tone.shape[0]
    pixels = np.ones((n, n, 4), np.float32)
    pixels[..., :3] = tone[..., None]
    picture = bpy.data.images.new("out", n, n)
    picture.colorspace_settings.name = "Non-Color"
    picture.pixels.foreach_set(pixels.ravel())
    picture.filepath_raw = f"{out}/{file}"
    picture.file_format = "WEBP" if file.endswith("webp") else "JPEG"
    picture.save(quality=quality)
    bpy.data.images.remove(picture)
    say("saved", file)


target = bpy.data.images.new("light", PIXELS, PIXELS, alpha=False, float_buffer=True)
target.colorspace_settings.name = "Non-Color"
texture = tree.nodes.new("ShaderNodeTexImage")
texture.image = target
tree.nodes.active = texture
bpy.context.view_layer.objects.active = land
land.select_set(True)
bake = scene.render.bake
bake.use_pass_direct = bake.use_pass_indirect = bake.use_pass_color = True
bake.margin = 8
bpy.ops.object.bake(type="DIFFUSE")
say("baked")
pixels = np.empty(PIXELS * PIXELS * 4, np.float32)
target.pixels.foreach_get(pixels)
tone = develop(pixels.reshape(PIXELS, PIXELS, 4)[..., 1])
if tone.mean() < 0.08:
    sys.exit("The picture is black: the graphics card ran out of memory. Run again, or add cpu.")
save(downscale(tone, min(PIXELS, 3584)), f"{name}.webp", 70)
save(downscale(tone, min(PIXELS, 2048)), f"{name}-small.webp", 72)
# Where the snow lies, so the website can add close-up grain to rock and leave snow smooth.
save(np.clip(resize(blur(snow, 1), 512), 0, 1)[::-1], f"{name}-snow.jpg", 88)
