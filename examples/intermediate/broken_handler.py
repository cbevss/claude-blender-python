#!/usr/bin/env python3
"""Deliberately faulty: a render handler raises, Blender still writes a frame and exits 0.

batch_render.py must report the job as failed because the traceback is in the log.
"""
import sys

import bpy

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x, scene.render.resolution_y = 64, 36


def stamp(scene, *_):
    scene.objects["Missing Label"].hide_render = False  # KeyError on every frame


bpy.app.handlers.render_pre.append(stamp)
scene.render.filepath = sys.argv[sys.argv.index("--") + 1]
bpy.ops.render.render(write_still=True)
