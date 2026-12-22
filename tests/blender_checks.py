"""Runs inside Blender (launched by test_blender.py). Writes {name: true or message} to --out."""
import argparse
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import bpy_helpers as bh  # noqa: E402
from bpy_cli import run  # noqa: E402

CHECKS = []


def check(function):
    CHECKS.append(function)
    return function


def fresh():
    return bh.reset_scene()


@check
def lazy_updates_and_parenting():
    fresh()
    parent, child = bh.new_object("p"), bh.new_object("c")
    parent.location, child.location = (5, 0, 0), (1, 0, 0)
    assert child.matrix_world.translation.x == 0, "matrix_world updated eagerly"
    bpy.context.view_layer.update()
    bh.set_parent(child, parent)
    bpy.context.view_layer.update()
    assert abs(child.matrix_world.translation.x - 1) < 1e-6, "keep_transform moved the child"
    bh.set_parent(child, parent, keep_transform=False)
    bpy.context.view_layer.update()
    assert abs(child.matrix_world.translation.x - 6) < 1e-6


@check
def apply_mirrored_transform_keeps_normals_outward():
    fresh()
    obj = bh.box("b", (2, 2, 2))
    obj.scale, obj.location = (-1, 2, 1), (3, 0, 0)
    bh.apply_transform(obj)
    assert tuple(obj.location) == (0, 0, 0) and tuple(obj.scale) == (1, 1, 1)
    centre = Vector((3, 0, 0))
    assert all((p.center - centre).dot(p.normal) > 0 for p in obj.data.polygons), "inward normals"


@check
def join_applies_modifiers_and_keeps_materials():
    fresh()
    red, blue = bh.material("red"), bh.material("blue")
    a = bh.box("a", (1, 1, 1), material=red)
    b = bh.box("b", (1, 1, 1), location=(3, 0, 0), material=blue, bevel=0.1)
    joined = bh.join_meshes([a, b], "ab")
    assert [m.name for m in joined.data.materials] == ["red", "blue"]
    assert len(joined.data.vertices) > 16, "modifier not applied"
    low, high = bh.world_bounds([joined])
    assert abs(low.x + 0.5) < 1e-4 and abs(high.x - 3.5) < 1e-4
    assert len(a.data.vertices) == 8


@check
def evaluated_mesh_after_subdivision():
    fresh()
    obj = bh.box("b", (1, 1, 1))
    obj.modifiers.new("s", "SUBSURF").levels = 2
    with bh.evaluated_mesh(obj) as mesh:
        assert len(mesh.vertices) == 98
    assert len(obj.data.vertices) == 8
    bh.remove_object(obj)
    assert "b" not in bpy.data.meshes


@check
def operator_overrides():
    scene = fresh()
    boxes = [bh.box(f"b{i}", (1, 1, 1), location=(2 * i, 0, 0)) for i in range(3)]
    with bh.with_selection(boxes):
        assert bpy.ops.object.join() == {"FINISHED"}
    assert len(scene.objects) == 1
    with bh.view3d_context():
        assert bpy.ops.view3d.view_selected.poll()


@check
def keyframes_slots_and_drivers():
    scene = fresh()
    obj, other = bh.new_object("o"), bh.new_object("other")
    bh.keyframe(obj, "location", [(1, 0.0), (11, 10.0)], index=0, interpolation="LINEAR")
    scene.frame_set(6)
    assert abs(obj.location.x - 5) < 1e-5
    assert [c.data_path for c in bh.fcurves(obj)] == ["location"]
    bh.assign_action(other, obj.animation_data.action)
    scene.frame_set(11)
    assert abs(other.location.x - 10) < 1e-5, "slot not bound"
    target = bh.new_object("t")
    curve = bh.add_driver(target, "location", "fps / 2", index=2,
                          variables={"fps": ("SCENE", scene, "render.fps")})
    scene.frame_set(2)
    assert curve.driver.is_simple_expression and target.location.z == scene.render.fps / 2


@check
def frame_change_handler_signature_and_guard():
    scene = fresh()
    seen = []
    bpy.app.handlers.frame_change_pre.append(lambda *a: seen.append(a[1] is None))
    bad = bh.guard(lambda s, d=None: {}["missing"])
    bpy.app.handlers.frame_change_post.append(bad)
    try:
        scene.frame_set(3)  # must not raise
    finally:
        bpy.app.handlers.frame_change_pre.clear()
        bpy.app.handlers.frame_change_post.clear()
    assert seen == [True]
    assert bh.HANDLER_ERRORS, "guard did not record the swallowed exception"
    bh.HANDLER_ERRORS.clear()


@check
def output_and_engine_helpers():
    scene = fresh()
    bh.set_output_format(scene, "FFMPEG")
    assert scene.render.image_settings.file_format == "FFMPEG"
    bh.set_output_format(scene, "OPEN_EXR_MULTILAYER")
    bh.set_output_format(scene, "PNG")
    assert bh.set_engine(scene, "EEVEE").startswith("BLENDER_EEVEE")
    try:
        bh.set_engine(scene, "NOPE")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown engine accepted")


@check
def still_render_writes_exact_path_and_camera_framing():
    scene = fresh()
    bh.set_engine(scene, "CYCLES")
    scene.cycles.samples, scene.render.resolution_x, scene.render.resolution_y = 1, 32, 18
    cube = bh.box("b", (1, 1, 1))
    bh.add_camera(scene, (0, -6, 0), (0, 0, 0), 50)
    report = bh.frame_coverage(scene, [cube])
    assert report["in_frame"] and abs((report["left"] + report["right"]) / 2 - 0.5) < 1e-4
    bh.set_output_format(scene, "PNG")
    path = bh.render_still(scene, Path(bpy.app.tempdir) / "one.png")
    assert path.stat().st_size > 0
    try:
        bh.render_still(scene, path.with_suffix(".jpg"))
    except ValueError:
        pass
    else:
        raise AssertionError("extension mismatch accepted")


@check
def geometry_nodes_input_by_name():
    scene = fresh()
    group = bpy.data.node_groups.new("g", "GeometryNodeTree")
    for name, way, kind in (("Geometry", "INPUT", "NodeSocketGeometry"),
                            ("Size", "INPUT", "NodeSocketFloat"),
                            ("Geometry", "OUTPUT", "NodeSocketGeometry")):
        group.interface.new_socket(name=name, in_out=way, socket_type=kind)
    modifier = bh.box("b", (1, 1, 1)).modifiers.new("gn", "NODES")
    modifier.node_group = group
    bh.set_nodes_input(modifier, "Size", 2.5)
    identifier = next(i.identifier for i in group.interface.items_tree if i.name == "Size")
    if hasattr(modifier, "properties"):
        assert getattr(modifier.properties.inputs, identifier).value == 2.5
    else:
        assert modifier[identifier] == 2.5
    assert scene.collection.objects


@check
def frame_current_does_not_evaluate_and_update_handler_arguments():
    scene = fresh()
    obj = bh.new_object("o")
    bh.keyframe(obj, "location", [(1, 0.0), (11, 10.0)], index=0, interpolation="LINEAR")
    scene.frame_set(1)
    scene.frame_current = 6
    assert obj.location.x == 0, "frame_current evaluated animation"
    scene.frame_set(6)
    assert abs(obj.location.x - 5) < 1e-5
    seen = []
    bpy.app.handlers.depsgraph_update_post.append(lambda *a: seen.append([type(x).__name__ for x in a]))
    try:
        obj.location.y = 2
        bpy.context.view_layer.update()
    finally:
        bpy.app.handlers.depsgraph_update_post.clear()
    assert seen and seen[0] == ["Scene", "Depsgraph"], seen


@check
def save_copy_keeps_the_session_path():
    fresh()
    target = Path(bpy.app.tempdir) / "copy.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True)
    assert target.is_file() and bpy.data.filepath == ""


@check
def compositor_tree_can_be_attached():
    scene = fresh()
    group = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    if hasattr(scene, "compositor_effects"):
        effect = scene.compositor_effects.new("Comp")
        effect.node_group = group
        assert effect.node_group == group and len(scene.compositor_effects) == 1
        # Without a Group Output the render reports FINISHED and writes nothing.
        scene.cycles.samples, scene.render.resolution_x, scene.render.resolution_y = 1, 16, 16
        bh.set_engine(scene, "CYCLES")
        bh.add_camera(scene, (0, -5, 0), (0, 0, 0))
        path = Path(bpy.app.tempdir) / "comp.png"
        try:
            bh.render_still(scene, path)
        except RuntimeError:
            pass
        else:
            raise AssertionError("an empty compositor group rendered")
        for way in ("INPUT", "OUTPUT"):
            group.interface.new_socket(name="Image", in_out=way, socket_type="NodeSocketColor")
        source, sink = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
        group.links.new(source.outputs["Image"], sink.inputs["Image"])
        assert bh.render_still(scene, path).is_file()
    elif hasattr(scene, "compositing_node_group"):
        scene.compositing_node_group = group
    else:
        scene.use_nodes = True
        assert scene.node_tree is not None


def glb_nodes(path):
    data = Path(path).read_bytes()
    size = int.from_bytes(data[12:16], "little")
    return [n["name"] for n in json.loads(data[20:20 + size]).get("nodes", [])]


@check
def export_needs_the_stored_selection():
    scene = fresh()
    a, b = bh.box("a", (1, 1, 1)), bh.box("b", (1, 1, 1))
    bpy.context.view_layer.update()
    b.select_set(True)
    path = Path(bpy.app.tempdir) / "a.glb"
    with bh.stored_selection([a]):
        assert bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True) == {"FINISHED"}
    assert glb_nodes(path) == ["a"]
    assert [o.name for o in scene.objects if o.select_get()] == ["b"], "selection not restored"
    b.select_set(False)
    with bh.with_selection([a]):  # the trap: FINISHED, and an empty file
        assert bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True) == {"FINISHED"}
    assert glb_nodes(path) == []


@check
def bootstrap_applies_light_colour_and_eevee_samples():
    import bootstrap_scene as bs

    config = bs.merge(bs.DEFAULTS, {"engine": "BLENDER_EEVEE", "samples": 7, "lights": [
        {"name": "Warm", "location": [1, 1, 3], "power": 10.0, "color": "#ff0000"}]})
    scene = bs.bootstrap(config)
    assert scene.eevee.taa_render_samples == 7
    assert tuple(scene.objects["Warm"].data.color) == (1.0, 0.0, 0.0)


@check
def hasattr_is_useless_for_operators():
    assert not hasattr(bpy.types.Scene, "camera")  # RNA members are not class attributes
    assert "camera" in bpy.types.Scene.bl_rna.properties
    assert hasattr(bpy.ops.object, "no_such_operator")
    assert "no_such_operator" not in dir(bpy.ops.object)


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    ns = parser.parse_args(argv)
    results = {}
    for function in CHECKS:
        try:
            function()
            results[function.__name__] = True
        except Exception:
            results[function.__name__] = traceback.format_exc(limit=4)
    ns.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    run(main)
