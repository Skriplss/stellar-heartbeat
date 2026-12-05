"""KOI-54 cinematic, rendered by Blender (EEVEE) from the same scene as the web prototypes.

    python -m notebooks.D.build_prototypes                                   # writes notebooks/D/scene.json
    blender -b -P notebooks/D/blender_render.py -- --look nasa --stills      # 3 preview frames -> renders/nasa_*.png
    blender -b -P notebooks/D/blender_render.py -- --look nasa --video       # one orbit -> renders/koi54_nasa_*.mp4
    looks: nasa | mid | hollywood | hero (website opening shot, loops).  --full: 1920x804 instead of 1280x536.  --nocomp: no lens effects.

Positions, sizes and timing come from scene.json (computed by core.orbit). Blender only draws.
Units: 1 Blender unit = 1 solar radius. The orbit lies in the x-y plane.

Artistic licence, say it out loud when showing the video:
  * tidal stretch and heating are exaggerated FX = 60 times (the real stretch is below 0.1 %);
  * granulation and prominences are decoration: A-type stars have almost no convection or magnetic loops;
  * the plasma bridge in the "hollywood" look does not exist: KOI-54's stars never exchange matter.
"""
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
S = json.loads((HERE / "scene.json").read_text(encoding="utf-8"))
P, F = S["period_d"], S["frames"]
N = len(F["t"])
FPS = 30
FX = 60.0                       # exaggeration of tidal stretch and heating (as in the web version)
RES = (1920, 804) if "--full" in ARGS else (1280, 536)
OUT = HERE / "renders"
LOOK_NAME = ARGS[ARGS.index("--look") + 1] if "--look" in ARGS else "mid"

LOOKS = {
    # Clean science visualisation: physical colour, fine granulation, thin glow, telescope spikes only.
    "nasa": dict(surface=0.6, sat=1.5, cells=14, contrast=0.4, limb=0.55, corona=0.04, proms=0, prom_gain=0.0, bridge=0.0,
                 bloom=0.2, spikes=0.35, anamorph=0.0, dispersion=0.0, vignette=0.0, grain=0.0,
                 milky_way=0.12, view_look=("AgX - Base Contrast", "None")),
    "mid": dict(surface=1.0, sat=1.7, cells=14, contrast=0.45, limb=0.65, corona=0.15, proms=6, prom_gain=1.0, bridge=0.0,
                bloom=0.45, spikes=0.25, anamorph=0.25, dispersion=0.006, vignette=0.25, grain=0.015,
                milky_way=0.2, view_look=("AgX - Punchy", "Punchy")),
    # Film look: saturated plasma, prominences, plasma bridge, anamorphic flare, vignette, grain.
    "hollywood": dict(surface=1.0, sat=2.4, cells=12, contrast=0.55, limb=0.75, corona=0.45, proms=12, prom_gain=2.2, bridge=1.6,
                      bloom=0.8, spikes=0.15, anamorph=0.6, dispersion=0.02, vignette=0.5, grain=0.035,
                      milky_way=0.25, view_look=("AgX - High Contrast", "AgX - Punchy", "Punchy")),
    # Hero video for the website: star A huge in the foreground, B behind it; calm light, no lines, seamless loop.
    "hero": dict(camera="hero", surface=1.0, sat=1.6, cells=22, contrast=0.22, cell_feature="SMOOTH_F1", mottle=(3.0, 8.0, 0.35),
                 limb=0.8, limb_pow=0.7, corona=0.03, corona_r=2.0, shutter=0.08,
                 proms=0, prom_gain=0.0, bridge=0.0, bloom=0.25, spikes=0.0, anamorph=0.0, dispersion=0.004,
                 vignette=0.35, grain=0.01, milky_way=0.03, lines=False, far_gain=8.0,
                 view_look=("AgX - Base Contrast", "None")),
}
L = LOOKS[LOOK_NAME]


def smooth(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def position(j, t):
    f = ((t + P / 2) / P * N % N + N) % N
    k, w = int(f), f - int(f)
    a, b = F["xy"][j][k], F["xy"][j][(k + 1) % N]
    return Vector((a[0] * (1 - w) + b[0] * w, a[1] * (1 - w) + b[1] * w, 0.0))


def timeline():
    """Days from periastron for every video frame: one orbit, slow motion near periastron."""
    start, end = (-P / 2, P / 2) if L.get("camera") == "hero" else (-P / 2 + 3, P / 2 - 1)   # hero: whole orbit, loops
    ts, t = [], start
    while t < end:
        ts.append(t)
        sep = (position(0, t) - position(1, t)).length
        t += (P / 15) * min(1.0, max(0.035, (sep / S["a"]) ** 1.6)) / FPS
    return ts


def director(t):
    """Camera: wide shot far from periastron, dolly in at periastron.
    Close up, the camera looks across the line joining the stars (follows 60 % of its turn),
    so one star never hides the other and the camera never enters a corona."""
    ph = t / P
    close = 1 - smooth(0.012, 0.2, abs(ph))
    dist = lerp(380, 26, close ** 1.3)
    pitch = lerp(0.5, 0.12, close)
    d = position(1, t) - position(0, t)
    across = 0.6 * math.atan2(d.y, d.x) - math.pi / 2
    yaw = lerp(-2.1 + ph * 1.4, across, close)
    pos = Vector((dist * math.cos(pitch) * math.cos(yaw), dist * math.cos(pitch) * math.sin(yaw), dist * math.sin(pitch)))
    return pos, dist, 1 - close


def hero_camera(t):
    """Camera rides with star A and turns with the line A -> B: A fills the left of the frame, B sits
    behind it to the right. Over one orbit B comes from a far point to a big disc at periastron and back;
    the shot is the same at both ends, so the video loops without a seam."""
    a, b = position(0, t), position(1, t)
    u = (b - a).normalized()                     # towards B
    w = Vector((-u.y, u.x, 0.0))                 # in the orbit plane, to the left of u
    side = 6.0 + 0.4 * math.sin(2 * math.pi * t / P)   # slow drift, zero net change over the loop
    return a - 6.0 * u - side * w + Vector((0.0, 0.0, 1.5)), a + 20.0 * u


def srgb_to_linear(h):
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (1, 3, 5))


def saturate(rgb, k):
    """Push a colour away from grey by factor k (k = 1: unchanged), brightest channel kept at 1."""
    grey = sum(rgb) / 3
    c = [max(grey + (x - grey) * k, 0.0) for x in rgb]
    return tuple(x / max(c) for x in c) + (1.0,)


def set_menu(socket, *names):
    """Menu sockets take an identifier; try a few spellings across Blender versions."""
    for name in names:
        try:
            socket.default_value = name
            return
        except (TypeError, ValueError):
            pass
    raise ValueError(f"none of {names} accepted by {socket.name}")


def node_tree(owner):
    owner.use_nodes = True
    nt = owner.node_tree
    nt.nodes.clear()
    return nt.nodes, nt.links


def plug(links, socket, value):
    if isinstance(value, (int, float, tuple)):
        socket.default_value = value
    else:
        links.new(value, socket)


def M(nodes, links, op, *args):
    """Math node: M(n, l, 'MULTIPLY', a, b) -> output socket. Arguments are sockets or numbers."""
    m = nodes.new("ShaderNodeMath"); m.operation = op
    for i, v in enumerate(args):
        plug(links, m.inputs[i], v)
    return m.outputs[0]


def V(nodes, links, op, *args):
    m = nodes.new("ShaderNodeVectorMath"); m.operation = op
    sockets = [m.inputs[0], m.inputs["Scale"]] if op == "SCALE" else m.inputs
    for socket, v in zip(sockets, args):
        plug(links, socket, v)
    return m.outputs[1] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else m.outputs[0]


def mix_color(nodes, links, blend, fac, a, b, clamp=False):
    m = nodes.new("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = blend; m.clamp_result = clamp
    plug(links, m.inputs["Factor"], fac); plug(links, m.inputs["A"], a); plug(links, m.inputs["B"], b)
    return m.outputs["Result"]


def time_driver(socket, scale):
    """socket.default_value = frame / scale (simple expression, no Python needed)."""
    d = socket.driver_add("default_value").driver
    d.type = "SCRIPTED"
    d.expression = f"frame / {scale}"


def noise4d(nodes, links, vector, scale, detail, speed, roughness=0.55):
    nz = nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
    nz.inputs["Roughness"].default_value = roughness
    time_driver(nz.inputs["W"], speed)
    links.new(vector, nz.inputs["Vector"])
    return nz


# ===== scene setup ==============================================================================
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.fps = FPS
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = L.get("shutter", 0.25)
scene.eevee.taa_render_samples = 48
scene.eevee.volumetric_start = 0.5
scene.eevee.volumetric_end = 500.0
scene.eevee.volumetric_tile_size = "2"
scene.eevee.volumetric_samples = 96
scene.view_settings.view_transform = "AgX"
for look in L["view_look"]:
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        pass
scene.view_settings.exposure = -0.2

# ----- sky: procedural star field and a faint Milky Way (decoration) ----------------------------
world = bpy.data.worlds.new("Sky")
scene.world = world
n, l = node_tree(world)
gen = n.new("ShaderNodeTexCoord").outputs["Generated"]
bg = n.new("ShaderNodeBackground")
sky = 0.0
for scale, power, gain in ((260, 4.0, 25.0), (650, 5.0, 12.0)):
    vor = n.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = scale
    l.new(gen, vor.inputs["Vector"])
    spot = M(n, l, "POWER", M(n, l, "MAXIMUM", M(n, l, "MULTIPLY_ADD", vor.outputs["Distance"], -1 / 0.14, 1.0), 0.0), 5.0)
    sep = n.new("ShaderNodeSeparateColor"); l.new(vor.outputs["Color"], sep.inputs["Color"])
    one = M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", spot, M(n, l, "POWER", sep.outputs["Red"], power)), gain)
    sky = one if sky == 0.0 else M(n, l, "ADD", sky, one)
direction = V(n, l, "NORMALIZE", V(n, l, "SUBTRACT", gen, (0.5, 0.5, 0.5)))
band = M(n, l, "EXPONENT", M(n, l, "MULTIPLY", M(n, l, "POWER", V(n, l, "DOT_PRODUCT", direction, (0.35, -0.5, 0.79)), 2.0), -1 / 0.022))
dust = n.new("ShaderNodeTexNoise"); dust.inputs["Scale"].default_value = 6.0; dust.inputs["Detail"].default_value = 8.0
l.new(direction, dust.inputs["Vector"])
sky = M(n, l, "ADD", sky, M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", band, dust.outputs["Fac"]), L["milky_way"]))
l.new(mix_color(n, l, "MULTIPLY", 1.0, sky, (0.85, 0.88, 1.0, 1.0)), bg.inputs["Color"])
l.new(bg.outputs[0], n.new("ShaderNodeOutputWorld").inputs["Surface"])


# ----- stars ----------------------------------------------------------------------------------
def link_object(name, data):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return obj


def sphere_object(name, radius, segments=128, rings=64):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    bm.to_mesh(mesh); bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return link_object(name, mesh)


def star_material(name, tint, R):
    """Emission surface:
    granulation cells (Voronoi distance to edge, domain-warped by noise) x slow large-scale mottling,
    limb darkening I = 1 - u (1 - mu) - 0.15 (1 - mu)^2 with a warmer limb,
    irradiation: the side facing the companion (+x in the star's frame) brightens by heat * max(x/R, 0)^2.5."""
    mat = bpy.data.materials.new(name)
    n, l = node_tree(mat)
    obj = n.new("ShaderNodeTexCoord").outputs["Object"]
    unit = V(n, l, "NORMALIZE", obj)
    warp = noise4d(n, l, unit, 2.5, 4.0, 300)
    warped = V(n, l, "ADD", unit, V(n, l, "SCALE", V(n, l, "SUBTRACT", warp.outputs["Color"], (0.5, 0.5, 0.5)), 0.25))
    gran = n.new("ShaderNodeTexVoronoi"); gran.voronoi_dimensions = "4D"; gran.feature = L.get("cell_feature", "DISTANCE_TO_EDGE")
    gran.inputs["Scale"].default_value = L["cells"]
    time_driver(gran.inputs["W"], 200)
    l.new(warped, gran.inputs["Vector"])
    lanes = n.new("ShaderNodeMapRange"); lanes.interpolation_type = "SMOOTHSTEP"
    if gran.feature == "DISTANCE_TO_EDGE":     # thin dark lanes between cells
        lanes.inputs["From Max"].default_value = 0.15; lanes.inputs["To Min"].default_value = 1 - L["contrast"]
    else:                                       # bright cell centres fading into soft dark lanes
        lanes.inputs["From Min"].default_value, lanes.inputs["From Max"].default_value = 0.2, 0.9
        lanes.inputs["To Min"].default_value, lanes.inputs["To Max"].default_value = 1.0, 1 - L["contrast"]
    l.new(gran.outputs["Distance"], lanes.inputs["Value"])
    m_scale, m_detail, m_amp = L.get("mottle", (1.2, 3.0, 0.25))     # large, slow brightness patches
    mott_nz = noise4d(n, l, unit, m_scale, m_detail, 600)
    mott = n.new("ShaderNodeMapRange")
    mott.inputs["From Min"].default_value, mott.inputs["From Max"].default_value = 0.3, 0.7
    mott.inputs["To Min"].default_value, mott.inputs["To Max"].default_value = 1 - m_amp, 1 + m_amp
    l.new(mott_nz.outputs["Fac"], mott.inputs["Value"])
    texture = M(n, l, "MULTIPLY", lanes.outputs["Result"], mott.outputs["Result"])
    facing = n.new("ShaderNodeLayerWeight").outputs["Facing"]                    # = 1 - mu
    limb = M(n, l, "SUBTRACT", M(n, l, "MULTIPLY_ADD", facing, -L["limb"], 1.0), M(n, l, "MULTIPLY", M(n, l, "POWER", facing, 2.0), 0.15))
    if L.get("limb_pow"):     # extra darkening, mu^p: makes the disc read as a ball
        limb = M(n, l, "MULTIPLY", limb, M(n, l, "POWER", M(n, l, "SUBTRACT", 1.0, facing), L["limb_pow"]))
    heat = n.new("ShaderNodeValue"); heat.name = "heat"
    sx = n.new("ShaderNodeSeparateXYZ"); l.new(obj, sx.inputs["Vector"])
    x_over_r = M(n, l, "DIVIDE", sx.outputs["X"], R)
    irr = M(n, l, "MULTIPLY_ADD", M(n, l, "POWER", M(n, l, "MAXIMUM", x_over_r, 0.0), 2.5), heat.outputs[0], 1.0)
    gain = n.new("ShaderNodeValue"); gain.name = "gain"
    strength = M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", texture, limb), irr), gain.outputs[0])
    warm = M(n, l, "ADD", M(n, l, "MULTIPLY", M(n, l, "POWER", facing, 1.5), 0.8), M(n, l, "MULTIPLY", M(n, l, "SUBTRACT", 1.0, lanes.outputs["Result"]), 0.4))
    color = mix_color(n, l, "MIX", M(n, l, "MINIMUM", warm, 1.0), tint, (1.0, 0.68, 0.45, 1.0))
    em = n.new("ShaderNodeEmission")
    l.new(color, em.inputs["Color"]); l.new(strength, em.inputs["Strength"])
    l.new(em.outputs[0], n.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat, heat, gain


def corona_material(name, tint, R):
    """Volume emission: falls off as exp(-2.6 (r/R - 1)), shaped into radial streamers by 4D noise."""
    mat = bpy.data.materials.new(name)
    mat.volume_intersection_method = "ACCURATE"
    n, l = node_tree(mat)
    obj = n.new("ShaderNodeTexCoord").outputs["Object"]
    fall = M(n, l, "EXPONENT", M(n, l, "MULTIPLY_ADD", M(n, l, "DIVIDE", V(n, l, "LENGTH", obj), R), -2.6, 2.6))
    streak = noise4d(n, l, V(n, l, "NORMALIZE", obj), 2.2, 6.0, 600)
    shape = M(n, l, "MULTIPLY_ADD", M(n, l, "POWER", streak.outputs["Fac"], 3.0), 6.0, 0.25)
    vol = n.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.0
    vol.inputs["Emission Color"].default_value = tint
    l.new(M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", fall, shape), L["corona"] / R), vol.inputs["Emission Strength"])
    l.new(vol.outputs[0], n.new("ShaderNodeOutputMaterial").inputs["Volume"])
    return mat


def glow_material(name, color, strength):
    """Additive, see-through emission for thin tubes: bright along the axis, fading at the edges."""
    mat = bpy.data.materials.new(name)
    mat.surface_render_method = "BLENDED"
    n, l = node_tree(mat)
    facing = n.new("ShaderNodeLayerWeight").outputs["Facing"]
    em = n.new("ShaderNodeEmission"); em.inputs["Color"].default_value = color
    l.new(M(n, l, "MULTIPLY", M(n, l, "POWER", M(n, l, "SUBTRACT", 1.0, facing), 3.0), strength), em.inputs["Strength"])
    add = n.new("ShaderNodeAddShader")
    l.new(n.new("ShaderNodeBsdfTransparent").outputs[0], add.inputs[0]); l.new(em.outputs[0], add.inputs[1])
    l.new(add.outputs[0], n.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat


def prominences(star, R, count, seed):
    """Magnetic loops: arcs between two nearby footpoints, a few fibres each, in the star's own frame."""
    rng = random.Random(seed)
    mat = glow_material(star.name + " prominence", (1.0, 0.32, 0.28, 1.0), L["prom_gain"])   # H-alpha red
    for k in range(count):
        a = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
        b = (a + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized() * rng.uniform(0.2, 0.5)).normalized()
        height = rng.uniform(0.3, 0.9)
        cu = bpy.data.curves.new(f"{star.name} loop {k}", "CURVE"); cu.dimensions = "3D"
        cu.bevel_depth = rng.uniform(0.03, 0.05) * R; cu.bevel_resolution = 4
        for fibre in range(3):
            off = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))) * 0.04
            sp = cu.splines.new("POLY"); sp.points.add(31)
            for i, pt in enumerate(sp.points):
                s = i / 31
                d = (a.lerp(b, s) + off * math.sin(math.pi * s)).normalized()
                pt.co = (*(d * R * (0.98 + height * math.sin(math.pi * s))), 1.0)
        cu.materials.append(mat)
        loop = link_object(cu.name, cu)
        loop.parent = star


def plasma_bridge():
    """Hollywood only, NOT physical: a glowing filament along the line joining the stars at periastron.
    A unit cube stretched between the stars; emission ~ exp(-(y^2 + z^2) / w(x)^2), w wider near the stars."""
    mesh = bpy.data.meshes.new("bridge")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2.0); bm.to_mesh(mesh); bm.free()
    obj = link_object("plasma bridge", mesh)
    mat = bpy.data.materials.new("plasma bridge")
    mat.volume_intersection_method = "ACCURATE"
    n, l = node_tree(mat)
    pos = n.new("ShaderNodeTexCoord").outputs["Object"]
    xyz = n.new("ShaderNodeSeparateXYZ"); l.new(pos, xyz.inputs["Vector"])
    r2 = M(n, l, "ADD", M(n, l, "POWER", xyz.outputs["Y"], 2.0), M(n, l, "POWER", xyz.outputs["Z"], 2.0))
    w2 = M(n, l, "POWER", M(n, l, "MULTIPLY_ADD", M(n, l, "POWER", xyz.outputs["X"], 4.0), 0.5, 0.12), 2.0)
    core = M(n, l, "EXPONENT", M(n, l, "MULTIPLY", M(n, l, "DIVIDE", r2, w2), -1.0))
    nz = noise4d(n, l, V(n, l, "MULTIPLY", pos, (1.0, 3.0, 3.0)), 2.5, 6.0, 120)
    fil = M(n, l, "MULTIPLY", M(n, l, "POWER", nz.outputs["Fac"], 3.0), 5.0)
    power = n.new("ShaderNodeValue"); power.name = "power"
    vol = n.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.0
    vol.inputs["Emission Color"].default_value = (0.55, 0.7, 1.0, 1.0)
    l.new(M(n, l, "MULTIPLY", M(n, l, "MULTIPLY", core, fil), power.outputs[0]), vol.inputs["Emission Strength"])
    l.new(vol.outputs[0], n.new("ShaderNodeOutputMaterial").inputs["Volume"])
    obj.data.materials.append(mat)
    return obj, power


stars = []
for j, b in enumerate(S["bodies"]):
    tint = saturate(srgb_to_linear(b["color"]), L["sat"])
    body = sphere_object(b["name"], b["R"])
    mat, heat, gain = star_material(b["name"] + " surface", tint, b["R"])
    body.data.materials.append(mat)
    corona = sphere_object(b["name"] + " corona", L.get("corona_r", 4.0) * b["R"], 64, 32)
    corona.data.materials.append(corona_material(b["name"] + " corona", tint, b["R"]))
    if L["proms"]:
        prominences(body, b["R"], L["proms"], seed=7 + j)
    stars.append((body, corona, heat, gain, b))
bridge = plasma_bridge() if L["bridge"] else None


# ----- orbit lines: the two KOI-54 orbits (solid) and Mercury / Earth for scale (dashed) --------
def line_material(name, color, strength):
    mat = bpy.data.materials.new(name)
    n, l = node_tree(mat)
    em = n.new("ShaderNodeEmission"); em.inputs["Color"].default_value = color
    val = n.new("ShaderNodeValue"); val.name = "strength"; val.outputs[0].default_value = strength
    l.new(val.outputs[0], em.inputs["Strength"])
    l.new(em.outputs[0], n.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat, val


def ellipse_curve(name, a, b, cx, mat, dashes=0, n_pts=720):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.2
    pts = [(cx + a * math.cos(2 * math.pi * k / n_pts), b * math.sin(2 * math.pi * k / n_pts), 0.0) for k in range(n_pts + 1)]
    chunks = [pts] if not dashes else [pts[i:i + n_pts // dashes // 2 + 1] for i in range(0, n_pts, n_pts // dashes)]
    for ch in chunks:
        sp = cu.splines.new("POLY"); sp.points.add(len(ch) - 1)
        for p, c in zip(sp.points, ch):
            p.co = (*c, 1.0)
    cu.materials.append(mat)
    link_object(name, cu)
    return cu


m1, m2 = S["bodies"][0]["mass"], S["bodies"][1]["mass"]
k1, k2 = m2 / (m1 + m2), m1 / (m1 + m2)
a, e = S["a"], S["e"]
b_rel = a * math.sqrt(1 - e * e)
koi_mat, koi_val = line_material("KOI orbit", (0.32, 0.38, 0.6, 1.0), 0.6)
sol_mat, sol_val = line_material("Solar orbit", (1.0, 0.55, 0.18, 1.0), 0.6)
curves = [ellipse_curve("orbit A", k1 * a, k1 * b_rel, k1 * a * e, koi_mat),
          ellipse_curve("orbit B", k2 * a, k2 * b_rel, -k2 * a * e, koi_mat)]
for ref, nd in zip(S["refs"], (90, 160)):
    curves.append(ellipse_curve(ref["name"], ref["a"], ref["a"] * math.sqrt(1 - ref["e"] ** 2), -ref["a"] * ref["e"], sol_mat, dashes=nd))

# ----- camera with a real lens ------------------------------------------------------------------
target = bpy.data.objects.new("look at", None); scene.collection.objects.link(target)
cam_data = bpy.data.cameras.new("Camera")
cam_data.sensor_fit = "VERTICAL"; cam_data.angle = math.radians(38)
cam_data.clip_start, cam_data.clip_end = 0.05, 20000
cam_data.dof.use_dof = L.get("camera") != "hero"; cam_data.dof.focus_object = target
cam = link_object("Camera", cam_data); scene.camera = cam
track = cam.constraints.new("TRACK_TO"); track.target = target; track.track_axis = "TRACK_NEGATIVE_Z"; track.up_axis = "UP_Y"

# ----- compositor: bloom, diffraction spikes, anamorphic flare, dispersion, vignette, grain ------
comp = bpy.data.node_groups.new("KOI-54 lens", "CompositorNodeTree")
comp.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
cn, cl = comp.nodes, comp.links


def glare(image, kind, threshold, strength, **inputs):
    g = cn.new("CompositorNodeGlare"); set_menu(g.inputs["Type"], *kind)
    g.inputs["Threshold"].default_value = threshold; g.inputs["Strength"].default_value = strength
    for k, v in inputs.items():
        g.inputs[k.replace("_", " ")].default_value = v
    cl.new(image, g.inputs["Image"])
    return g.outputs["Image"]


def blur(image, size):
    bl = cn.new("CompositorNodeBlur"); bl.inputs["Size"].default_value = size
    cl.new(image, bl.inputs["Image"])
    return bl.outputs["Image"]


img = cn.new("CompositorNodeRLayers").outputs["Image"]
img = glare(img, ("Bloom", "BLOOM", "Fog Glow", "FOG_GLOW"), 1.0, L["bloom"])
img = glare(img, ("Streaks", "STREAKS"), 5.0, L["spikes"], Streaks=6, Streaks_Angle=math.radians(30), Fade=0.93)  # far, point-like stars only
if L["anamorph"]:   # bright parts smeared sideways by a gaussian: no hard ends, unlike the Streaks glare
    bright = mix_color(cn, cl, "SUBTRACT", 1.0, img, (1.5, 1.5, 1.5, 1.0), clamp=True)
    flare = mix_color(cn, cl, "MULTIPLY", 1.0, blur(bright, (RES[0] * 0.3, 0.0)), (0.45, 0.65, 1.0, 1.0))
    img = mix_color(cn, cl, "ADD", L["anamorph"], img, flare)
if L["dispersion"]:
    lens = cn.new("CompositorNodeLensdist"); lens.inputs["Dispersion"].default_value = L["dispersion"]
    cl.new(img, lens.inputs["Image"]); img = lens.outputs["Image"]
if L["vignette"]:
    ell = cn.new("CompositorNodeEllipseMask")
    ell.inputs["Position"].default_value = (0.5, 0.5); ell.inputs["Size"].default_value = (1.0, 0.9)
    soft = blur(ell.outputs["Mask"], (RES[0] * 0.15, RES[0] * 0.15))
    img = mix_color(cn, cl, "MULTIPLY", 1.0, img, M(cn, cl, "MULTIPLY_ADD", soft, L["vignette"], 1 - L["vignette"]))
if L["grain"]:
    gr = cn.new("ShaderNodeTexNoise"); gr.noise_dimensions = "4D"
    gr.inputs["Scale"].default_value = 900.0; gr.inputs["Detail"].default_value = 0.0
    time_driver(gr.inputs["W"], 1)
    img = mix_color(cn, cl, "ADD", 1.0, img, M(cn, cl, "MULTIPLY", M(cn, cl, "SUBTRACT", gr.outputs[0], 0.5), L["grain"]))
cl.new(img, cn.new("NodeGroupOutput").inputs[0])
scene.compositing_node_group = comp
scene.render.use_compositing = "--nocomp" not in ARGS

# ===== animation: one keyframe per video frame ==================================================
TS = timeline()
VOL_END = {}


def follow_camera(scn, *_):
    """Volume froxels cover only camera..star distance, so the corona keeps its detail (not animatable, set per frame)."""
    scn.eevee.volumetric_end = VOL_END.get(scn.frame_current, 500.0)


bpy.app.handlers.frame_change_pre.append(follow_camera)
scene.frame_start, scene.frame_end = 1, len(TS)
B = S["bodies"]
for f, t in enumerate(TS, start=1):
    p = [position(0, t), position(1, t)]
    sep = (p[0] - p[1]).length
    if L.get("camera") == "hero":
        pos, look_at = hero_camera(t)
        dist, wide = (pos - look_at).length, 0.0
        target.location = look_at; target.keyframe_insert("location", frame=f)
    else:
        pos, dist, wide = director(t)
    for j, (body, corona, heat, gain, b) in enumerate(stars):
        other = B[1 - j]
        d = p[1 - j] - p[j]
        eps = other["mass"] / b["mass"] * (b["R"] / sep) ** 3 * FX
        body.location = p[j]; body.rotation_euler = (0.0, 0.0, math.atan2(d.y, d.x))
        body.scale = (1 + eps, 1 - eps / 2, 1 - eps / 2)
        corona.location = p[j]
        heat.outputs[0].default_value = min(1.5, (other["R"] / sep) ** 2 * FX * 1.2)
        if L.get("camera") == "hero":   # each star by its own distance: far B reads as a bright point
            gain.outputs[0].default_value = lerp(2.2 * L["surface"], L["far_gain"], smooth(25, 120, (pos - p[j]).length))
        else:                           # far: brighter point -> lens spikes
            gain.outputs[0].default_value = lerp(2.2 * L["surface"], 14.0, smooth(30, 250, dist))
        for obj, props in ((body, ("location", "rotation_euler", "scale")), (corona, ("location",))):
            for prop in props:
                obj.keyframe_insert(prop, frame=f)
        heat.outputs[0].keyframe_insert("default_value", frame=f)
        gain.outputs[0].keyframe_insert("default_value", frame=f)
    if bridge:
        obj, power = bridge
        d = p[1] - p[0]
        obj.location = (p[0] + p[1]) / 2; obj.rotation_euler = (0.0, 0.0, math.atan2(d.y, d.x))
        obj.scale = (sep / 2, 2.5, 2.5)
        power.outputs[0].default_value = L["bridge"] * smooth(30.0, 15.5, sep)
        for prop in ("location", "rotation_euler", "scale"):
            obj.keyframe_insert(prop, frame=f)
        power.outputs[0].keyframe_insert("default_value", frame=f)
    cam.location = pos; cam.keyframe_insert("location", frame=f)
    VOL_END[f] = 200.0 if L.get("camera") == "hero" else dist + 40
    for cu in curves:                                  # lines about one pixel wide at any distance
        cu.bevel_depth = 0.0012 * dist if wide > 0.12 and L.get("lines", True) else 0.0     # hidden in close shots
        cu.keyframe_insert("bevel_depth", frame=f)
    koi_val.outputs[0].default_value = 0.15 + 0.6 * wide; koi_val.outputs[0].keyframe_insert("default_value", frame=f)
    sol_val.outputs[0].default_value = 0.9 * wide; sol_val.outputs[0].keyframe_insert("default_value", frame=f)
    cam_data.dof.aperture_fstop = lerp(5.6, 22.0, wide); cam_data.dof.keyframe_insert("aperture_fstop", frame=f)

# ===== render ===================================================================================
OUT.mkdir(exist_ok=True)
print(f"look {LOOK_NAME}: {len(TS)} frames ({len(TS) / FPS:.1f} s at {FPS} fps), resolution {RES}")
if "--stills" in ARGS:
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    for name, t_want in (("1_wide", -17.0), ("2_approach", -2.5), ("3_periastron", 0.2)):
        scene.frame_set(1 + min(range(len(TS)), key=lambda i: abs(TS[i] - t_want)))
        scene.render.filepath = str(OUT / f"{LOOK_NAME}_{name}.png")
        bpy.ops.render.render(write_still=True)
        print("wrote", scene.render.filepath)
if "--video" in ARGS:
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(OUT / f"koi54_{LOOK_NAME}_")
    bpy.ops.render.render(animation=True)
    print("wrote video to", OUT)
