"""Render nodes: make one, read or start it, and follow its progress."""
from . import unknown_mode
from ..handlers import playblast, rendering

MUTATES = True

MODES = ("start", "playblast", "progress", "settings", "create", "stats", "compare")


def run(path=None, mode="start", frame_range=None, render_type="opengl", name=None,
        parent_path="/out", output_path=None, res_scale=None, wait=False, reference=None,
        background=False, movie=None, fps=None, backdrop=None, camera=None, rop=None,
        resolution=None, review_png=False):
    options = {"frame_range": frame_range, "output_path": output_path, "movie": movie,
               "fps": fps, "backdrop": backdrop, "camera": camera}
    if mode == "start" and background:
        return rendering.start_background(path, res_scale=res_scale, wait=wait,
                                          review_png=review_png, **options)
    if mode == "start":
        return rendering.start_render(path, res_scale=res_scale, wait=wait,
                                      review_png=review_png, **options)
    if mode == "playblast":
        return playblast.start(path, rop=rop, resolution=resolution, background=background,
                               **options)
    if mode == "progress":
        return rendering.get_render_progress(path)
    if mode == "settings":
        return rendering.get_render_settings(path)
    if mode == "create":
        return rendering.create_render_node(render_type, name, parent_path)
    if mode == "stats":
        return rendering.render_stats(output_path) or {
            "path": output_path, "note": "This image has no husk:render_stats."}
    if mode == "compare":
        return rendering.compare_images(output_path, reference)
    raise unknown_mode(mode, MODES)
