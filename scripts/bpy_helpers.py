#!/usr/bin/env python3
"""Context-free helpers for Blender 4.2 LTS to 5.3, built on the data API.

Nothing here reads bpy.context.active_object or needs a 3D viewport, so it behaves the same
with `-b`, with `--factory-startup` and inside handlers. The few places that must branch on
version do it by testing for the feature, not by comparing version numbers.

Run with `--help` for the list of helpers. Import inside Blender:

    sys.path.insert(0, "<folder holding this file>")
    import bpy_helpers as bh
"""
from __future__ import annotations

import argparse
import contextlib
import math
import sys
import traceback
from pathlib import Path

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
except ImportError:  # plain Python: only the pure functions work
    bpy = bmesh = Matrix = Vector = None

HANDLER_ERRORS: list[str] = []


# --- pure logic (testable without Blender) ---------------------------------------------------

def frame_path(pattern: str, frame: int, extension: str = "") -> str:
    """Fill the last run of '#' with the frame number, as Blender's animation render does.

    With no '#' Blender appends four digits. Still renders (write_still) do neither, which is
    why this exists.
    """
    end = pattern.rfind("#")
    if end < 0:
        out = f"{pattern}{frame:04d}"
    else:
        start = end
        while start > 0 and pattern[start - 1] == "#":
            start -= 1
        out = f"{pattern[:start]}{frame:0{end - start + 1}d}{pattern[end + 1:]}"
    return out if not extension or out.lower().endswith(extension.lower()) else out + extension


def srgb_to_linear(value: float) -> float:
    """IEC 61966-2-1 decoding. Blender colour sockets expect linear values."""
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def hex_to_linear(code: str) -> tuple[float, float, float, float]:
    code = code.strip().lstrip("#")
    if len(code) != 6 or any(c not in "0123456789abcdefABCDEF" for c in code):
        raise ValueError(f"expected #RRGGBB, got {code!r}")
    r, g, b = (srgb_to_linear(int(code[i:i + 2], 16) / 255) for i in (0, 2, 4))
    return (r, g, b, 1.0)


def box_geometry(size) -> tuple[list, list]:
    """Vertices and outward-facing quads of an axis-aligned box centred on the origin."""
    x, y, z = (s / 2 for s in size)
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return verts, faces


def cylinder_geometry(radius: float, depth: float, segments: int = 64) -> tuple[list, list]:
    if segments < 3:
        raise ValueError("a cylinder needs at least 3 segments")
    half = depth / 2
    ring = [(radius * math.cos(2 * math.pi * i / segments),
             radius * math.sin(2 * math.pi * i / segments)) for i in range(segments)]
    verts = [(x, y, -half) for x, y in ring] + [(x, y, half) for x, y in ring]
    faces = [(i, (i + 1) % segments, (i + 1) % segments + segments, i + segments)
             for i in range(segments)]
    faces.append(tuple(range(segments - 1, -1, -1)))
    faces.append(tuple(range(segments, 2 * segments)))
    return verts, faces


# --- scene, collections, objects -------------------------------------------------------------

def reset_scene():
    """Empty file from factory defaults: no cube, camera, light or world. Returns the scene.

    This is a file load: it drops non-persistent handlers and empties driver_namespace, so
    register those after calling it.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def ensure_collection(name: str, parent=None):
    parent = parent or bpy.context.scene.collection
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if coll.name not in parent.children:
        parent.children.link(coll)
    return coll


def new_object(name: str, data=None, collection=None, location=(0, 0, 0)):
    """Create and link. The returned reference stays valid even if Blender renames it."""
    obj = bpy.data.objects.new(name, data)
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj.location = location
    return obj


def mesh_object(name, verts, faces, *, collection=None, location=(0, 0, 0), material=None,
                smooth=False, bevel=0.0, bevel_segments=3):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    if mesh.validate(verbose=True):
        raise ValueError(f"{name}: invalid geometry (Blender had to repair it)")
    if smooth or bevel > 0:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(35))  # keep caps and box faces flat
    mesh.update()
    obj = new_object(name, mesh, collection, location)
    if material:
        mesh.materials.append(material)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, bevel_segments, "ANGLE"
        mod.harden_normals = True  # flat faces stay flat next to the rounded edge
    return obj


def box(name, size, **kw):
    return mesh_object(name, *box_geometry(size), **kw)


def cylinder(name, radius, depth, segments=64, **kw):
    kw.setdefault("smooth", True)
    return mesh_object(name, *cylinder_geometry(radius, depth, segments), **kw)


def sphere(name, radius, *, collection=None, location=(0, 0, 0), material=None, segments=48):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    try:
        bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.shade_smooth()
    if material:
        mesh.materials.append(material)
    return new_object(name, mesh, collection, location)


def remove_object(obj) -> None:
    """Delete an object and its data if nothing else uses the data. Do not touch obj afterwards."""
    data = obj.data
    bpy.data.objects.remove(obj)
    if data is not None and data.users == 0:
        bpy.data.batch_remove([data])


def set_parent(child, parent, *, keep_transform=True) -> None:
    """child.parent alone re-reads the child's transform in the parent's space and moves it."""
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted() if keep_transform else Matrix()


def apply_transform(obj) -> None:
    """Bake location, rotation and scale into a mesh without bpy.ops.object.transform_apply.

    Children are not compensated; apply before parenting.
    """
    if obj.type != "MESH":
        raise TypeError(f"{obj.name}: apply_transform handles meshes, not {obj.type}")
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    matrix = obj.matrix_basis.copy()
    obj.data.transform(matrix)
    if matrix.determinant() < 0:  # mirrored: keep the normals pointing out
        obj.data.flip_normals()
    obj.matrix_basis = Matrix()
    obj.data.update()


def join_meshes(objects, name: str, collection=None):
    """Merge the evaluated meshes of several objects into one new object, keeping materials.

    Modifiers are applied, world positions are preserved, and the sources are left untouched.
    """
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    materials: list = []
    bm = bmesh.new()
    try:
        for obj in objects:
            with evaluated_mesh(obj, depsgraph) as source:
                part = source.copy()
            part.transform(obj.matrix_world)
            if obj.matrix_world.determinant() < 0:
                part.flip_normals()
            slots = [s.material for s in obj.material_slots] or [None]
            for poly in part.polygons:
                mat = slots[min(poly.material_index, len(slots) - 1)]
                if mat not in materials:
                    materials.append(mat)
                poly.material_index = materials.index(mat)
            bm.from_mesh(part)
            bpy.data.meshes.remove(part)
        mesh = bpy.data.meshes.new(name)
        for mat in materials:
            mesh.materials.append(mat)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return new_object(name, mesh, collection)


# --- dependency graph ------------------------------------------------------------------------

@contextlib.contextmanager
def evaluated_mesh(obj, depsgraph=None):
    """Mesh after modifiers, shape keys and geometry nodes. Valid only inside the block."""
    depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        yield mesh
    finally:
        evaluated.to_mesh_clear()


def world_bounds(objects):
    """(min, max) corners in world space of the evaluated bounding boxes."""
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = []
    for obj in objects:
        ev = obj.evaluated_get(depsgraph)
        corners += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    if not corners:
        raise ValueError("no objects to measure")
    return (Vector([min(c[i] for c in corners) for i in range(3)]),
            Vector([max(c[i] for c in corners) for i in range(3)]))


def frame_coverage(scene, objects) -> dict:
    """Where the objects' bounding boxes land in the camera frame, 0..1 on both axes.

    The headless replacement for looking at the viewport.
    """
    from bpy_extras.object_utils import world_to_camera_view

    if scene.camera is None:
        raise ValueError("scene has no camera")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        ev = obj.evaluated_get(depsgraph)
        points += [world_to_camera_view(scene, scene.camera, ev.matrix_world @ Vector(c))
                   for c in ev.bound_box]
    xs, ys = [p.x for p in points], [p.y for p in points]
    return {"left": min(xs), "right": max(xs), "bottom": min(ys), "top": max(ys),
            "height": max(ys) - min(ys), "width": max(xs) - min(xs),
            "in_frame": min(xs) >= 0 and max(xs) <= 1 and min(ys) >= 0 and max(ys) <= 1
            and min(p.z for p in points) > 0}


# --- operators, when there is no data-API way ------------------------------------------------

@contextlib.contextmanager
def view3d_context():
    """temp_override onto a 3D viewport region. Factory files have one even with -b.

    Files saved without a 3D viewport, or some templates, do not: then this raises.
    """
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if region:
                with bpy.context.temp_override(window=window, area=area, region=region):
                    yield
                return
    raise RuntimeError("no 3D viewport in this file; use the data API for this step")


def with_selection(objects):
    """temp_override that makes `objects` the selection an operator reads from context, first active.

    Enough for object.join and similar. Exporters look at the selection stored in the view layer
    instead and silently write an empty file: use stored_selection for those.
    """
    objects = list(objects)
    return bpy.context.temp_override(
        active_object=objects[0], object=objects[0],
        selected_objects=objects, selected_editable_objects=objects)


@contextlib.contextmanager
def stored_selection(objects):
    """Select exactly `objects` in the view layer, then restore. For export with use_selection."""
    objects = list(objects)
    layer = bpy.context.view_layer
    layer.update()
    before, active = [o for o in layer.objects if o.select_get()], layer.objects.active
    try:
        for obj in before:
            obj.select_set(False)
        for obj in objects:
            obj.select_set(True)
            if not obj.select_get():
                raise RuntimeError(f"{obj.name} cannot be selected (hidden or excluded from the view layer)")
        layer.objects.active = objects[0]
        yield
    finally:
        for obj in objects:
            obj.select_set(False)
        for obj in before:
            obj.select_set(True)
        layer.objects.active = active


# --- materials, camera, lights, world --------------------------------------------------------

def material(name, color=(0.8, 0.8, 0.8, 1.0), *, metallic=0.0, roughness=0.5,
             emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:  # before 5.0 a new material has no nodes until asked
        mat.use_nodes = True
    inputs = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
    inputs["Base Color"].default_value = color
    inputs["Metallic"].default_value = metallic
    inputs["Roughness"].default_value = roughness
    if emission:
        inputs["Emission Color"].default_value = emission
        inputs["Emission Strength"].default_value = emission_strength
    return mat


def look_at(obj, target) -> None:
    """Aim a camera or light (-Z forward, +Y up) at a world point."""
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera(scene, location, target, lens=50.0, name="Camera"):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    cam = new_object(name, data, scene.collection, location)
    look_at(cam, target)
    scene.camera = cam
    return cam


def add_area_light(scene, location, target, *, power=100.0, size=1.0, color=(1, 1, 1),
                   name="Area"):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size, data.color = power, size, color
    light = new_object(name, data, scene.collection, location)
    look_at(light, target)
    return light


def set_world(scene, color=(0.05, 0.05, 0.05, 1.0), strength=1.0):
    world = bpy.data.worlds.new("World")
    if world.node_tree is None:
        world.use_nodes = True
    node = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    node.inputs["Color"].default_value = color
    node.inputs["Strength"].default_value = strength
    scene.world = world
    return world


# --- render settings and output --------------------------------------------------------------

def set_engine(scene, engine: str) -> str:
    """Accepts CYCLES, BLENDER_WORKBENCH or EEVEE under either of its identifiers."""
    names = [engine]
    if engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "EEVEE"):
        names = ["BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"]  # 5.0+ first, then 4.2 to 4.5
    for name in names:
        try:
            scene.render.engine = name
            return name
        except TypeError:
            continue
    raise ValueError(f"render engine {engine!r} is not available in Blender {bpy.app.version_string}")


def set_output_format(scene, file_format: str) -> None:
    """5.0+ filters file_format by media_type, so the media type has to be set first."""
    settings = scene.render.image_settings
    if hasattr(settings, "media_type"):
        settings.media_type = {"FFMPEG": "VIDEO",
                               "OPEN_EXR_MULTILAYER": "MULTI_LAYER_IMAGE"}.get(file_format, "IMAGE")
    settings.file_format = file_format


def render_still(scene, path, frame: int | None = None) -> Path:
    """Render one frame to exactly `path` and prove the file was written by this call."""
    path = Path(path).resolve()
    if frame is not None:
        scene.frame_set(frame)
    extension = scene.render.file_extension
    if path.suffix.lower() != extension.lower():
        raise ValueError(f"{path.name} does not end in {extension} for the current output format")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"render finished but {path} was not written")
    check_handlers()
    return path


# --- animation, drivers, handlers ------------------------------------------------------------

def fcurves(id_block):
    """F-Curves animating one data-block, for slotted (4.4+) and legacy actions."""
    anim = id_block.animation_data
    if not anim or not anim.action:
        return []
    slot = getattr(anim, "action_slot", None)
    if hasattr(anim, "action_slot"):
        if slot is None:
            return []  # action assigned but no slot: nothing is animated
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(anim.action, slot)
        return list(bag.fcurves) if bag else []
    return list(anim.action.fcurves)


def keyframe(id_block, data_path: str, keys, *, index=-1, interpolation="BEZIER") -> None:
    """keys is [(frame, value), ...]. Uses keyframe_insert, which works from 4.2 to 5.3."""
    for frame, value in keys:
        if index < 0:
            setattr(id_block, data_path, value)
        else:
            getattr(id_block, data_path)[index] = value
        if not id_block.keyframe_insert(data_path, index=index, frame=frame):
            raise RuntimeError(f"no keyframe inserted on {id_block.name}.{data_path}")
    frames = {float(f) for f, _ in keys}
    for curve in fcurves(id_block):
        if curve.data_path == data_path and (index < 0 or curve.array_index == index):
            for point in curve.keyframe_points:
                if point.co.x in frames:
                    point.interpolation = interpolation
            curve.update()


def assign_action(id_block, action) -> None:
    """Assign an action and make sure a slot is bound; without one nothing moves."""
    anim = id_block.animation_data or id_block.animation_data_create()
    anim.action = action
    if hasattr(anim, "action_slot") and anim.action_slot is None:
        suitable = list(anim.action_suitable_slots)
        if not suitable:
            raise ValueError(f"{action.name} has no slot usable by {id_block.name}")
        anim.action_slot = suitable[0]


def add_driver(owner, data_path: str, expression: str, *, index=-1, variables=None):
    """variables maps name -> (id_type, id_block, rna_path)."""
    curve = owner.driver_add(data_path, index) if index >= 0 else owner.driver_add(data_path)
    driver = curve.driver
    driver.type = "SCRIPTED"
    for name, (id_type, id_block, path) in (variables or {}).items():
        var = driver.variables.new()
        var.name, var.type = name, "SINGLE_PROP"
        target = var.targets[0]
        target.id_type = id_type  # must be set before id
        target.id, target.data_path = id_block, path
    driver.expression = expression
    return curve


def guard(function):
    """Wrap a handler or driver function so its failures can stop the job.

    Blender prints exceptions raised in handlers and carries on; the exit code stays 0.
    Call check_handlers() after rendering.
    """
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as problem:
            HANDLER_ERRORS.append(f"{function.__name__}: {type(problem).__name__}: {problem}")
            traceback.print_exc()
            raise
    wrapper.__name__ = function.__name__
    return wrapper


def check_handlers() -> None:
    if HANDLER_ERRORS:
        raise RuntimeError("handler errors: " + "; ".join(HANDLER_ERRORS[:5]))


def set_nodes_input(modifier, socket_name: str, value) -> None:
    """Set a Geometry Nodes modifier input by its visible name (5.2+ and earlier storage)."""
    for item in modifier.node_group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == socket_name:
            if hasattr(modifier, "properties"):  # 5.2 and later
                getattr(modifier.properties.inputs, item.identifier).value = value
            else:
                modifier[item.identifier] = value
            modifier.id_data.update_tag()
            return
    raise KeyError(f"no input socket named {socket_name!r} in {modifier.node_group.name}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bpy_helpers.py",
        description="Library of context-free Blender helpers. Import it; this lists its contents.")
    parser.parse_args(sys.argv[1:] if argv is None else argv)
    for name, value in sorted(globals().items()):
        if callable(value) and not name.startswith("_") and getattr(value, "__module__", "") == __name__:
            print(f"{name:22} {(value.__doc__ or '').strip().splitlines()[0] if value.__doc__ else ''}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from bpy_cli import run

    run(main)
