"""The scene viewer: what it shows, and pictures of it."""
import os
from contextlib import contextmanager

import hou

from . import panel_place


def list_panes():
    """List all pane tabs in the desktop."""
    panes = []
    for tab in hou.ui.paneTabs():
        panes.append({
            "name": tab.name(),
            "type": str(tab.type()),
            "is_current": tab.isCurrentTab(),
        })
    return {"count": len(panes), "panes": panes}


def _shown_set(viewer):
    """The display set of what the viewer shows. Inside a SOP network that is the
    displayed SOP. In a LOP network (the stage) and at object level it is the
    scene geometry; there the DisplayModel set changes nothing on screen."""
    in_sops = viewer.pwd().childTypeCategory() == hou.sopNodeTypeCategory()
    settype = hou.displaySetType.DisplayModel if in_sops else hou.displaySetType.SceneObject
    return viewer.curViewport().settings().displaySet(settype)


def user_viewer():
    """The scene viewer of the user."""
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    if not viewer:
        raise RuntimeError("No scene viewer found")
    return viewer


def get_viewport_info():
    """What the viewer of the user shows. window_offset and window_size are
    the 2D pan and zoom of the view. view_transform is the OCIO display and
    view of the viewer, to compare a render with: None when it uses gamma."""
    viewer = user_viewer()
    viewport = viewer.curViewport()
    in_lops = viewer.pwd().childTypeCategory() == hou.lopNodeTypeCategory()
    view = viewport.defaultCamera()
    return {
        "name": viewport.name(),
        "type": str(viewport.type()),
        "network": viewer.pwd().path(),
        "camera": linked_camera(viewport),
        "shading": _shown_set(viewer).shadedMode().name(),
        "renderer": viewer.currentHydraRenderer() if in_lops else None,
        "window_offset": list(view.windowOffset()),
        "window_size": list(view.windowSize()),
        "view_transform": {"display": viewer.getOCIODisplay(), "view": viewer.getOCIOView()}
        if viewer.usingOCIO() else None,
    }


def linked_camera(port):
    """The camera that the viewport looks through: a camera node, or on a LOP
    network a USD camera prim, which port.camera() does not give. None for the
    free view."""
    return port.camera().path() if port.camera() else (port.cameraPath() or None)


def look_through(viewer, port, camera_path):
    """Look through a camera node, or in a viewer on a LOP network, through
    the USD camera prim at that path. A generator: see server._step."""
    cam = hou.node(camera_path)
    if cam:
        port.setCamera(cam)
        return
    if viewer.pwd().childTypeCategory() != hou.lopNodeTypeCategory():
        raise ValueError(f"Camera not found: {camera_path}")
    # setCamera takes any path, also one with no camera prim, and the picture
    # then shows the free view.
    shown = viewer.pwd().displayNode()
    prim = shown.stage().GetPrimAtPath(camera_path) if shown else None
    if not prim or prim.GetTypeName() != "Camera":
        raise ValueError(f"The stage of {shown.path() if shown else viewer.pwd().path()} has "
                         f"no camera prim at {camera_path}.")

    # A viewer that has just moved to the network loads the stage in the event
    # loop, and until then it knows no camera prim.
    def looking():
        port.setCamera(camera_path)
        return port.cameraPath() == camera_path

    yield 10.0, looking
    if not looking():
        raise ValueError(f"The stage has no camera prim at {camera_path}.")


def camera_shape(camera_path):
    """(resx, resy) of a camera node, or None. A picture through the camera
    must keep the shape of its frame, not the shape of the viewport."""
    cam = hou.node(camera_path)
    if cam is None or cam.parm("resx") is None or cam.parm("resy") is None:
        return None
    return cam.evalParm("resx"), cam.evalParm("resy")


def set_current_network(path):
    """Set the current network path in the network editor."""
    editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
    if not editor:
        raise RuntimeError("No network editor found")
    node = hou.node(path)
    if not node:
        raise ValueError(f"Node not found: {path}")
    editor.setCurrentNode(node)
    return {"path": path}


# ---------------------------------------------------------------- capture


DIRECTIONS = {
    "front": hou.geometryViewportType.Front,
    "back": hou.geometryViewportType.Back,
    "left": hou.geometryViewportType.Left,
    "right": hou.geometryViewportType.Right,
    "top": hou.geometryViewportType.Top,
    "bottom": hou.geometryViewportType.Bottom,
    "persp": hou.geometryViewportType.Perspective,
}


@contextmanager
def kept_display(node_path):
    """Show one node for the capture, and show the old one again after.

    Both flags move, not only the display flag: a viewport draws the display
    node, and a ROP draws the render node, so a picture of a node needs both.
    Looking at a node in the middle of a chain is a common question, and moving
    a flag by hand leaves the network of the user changed.
    """
    if not node_path:
        yield None
        return
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    before = {}
    for name, read in (("display", "displayNode"), ("render", "renderNode")):
        try:
            before[name] = getattr(node.parent(), read)()
        except AttributeError:
            before[name] = None
    try:
        node.setDisplayFlag(True)
        if hasattr(node, "setRenderFlag"):
            node.setRenderFlag(True)
    except (AttributeError, hou.PermissionError) as error:
        raise ValueError(f"{node_path} has no display flag to set: {error}")
    try:
        yield node
    finally:
        for name, old_node in before.items():
            if old_node is None or old_node == node:
                continue
            try:
                if name == "display":
                    old_node.setDisplayFlag(True)
                else:
                    old_node.setRenderFlag(True)
            except (hou.ObjectWasDeleted, hou.PermissionError, AttributeError):
                pass


def orbit(port, azimuth=None, elevation=None):
    """Turn the view around its pivot: azimuth around the up axis, elevation
    above the ground, both in degrees. 0 and 0 look along -Z, from the front.

    The camera of a viewport holds the transpose of the matrix that
    `hou.hmath` builds, so every rotation that goes in is transposed."""
    camera = port.defaultCamera()
    rotate = hou.hmath.buildRotate(hou.Vector3(-float(elevation or 0.0),
                                               float(azimuth or 0.0), 0.0))
    camera.setRotation(rotate.extractRotationMatrix3().transposed())
    port.setDefaultCamera(camera)
    port.useDefaultCamera()


def _view(port):
    """Where the view is now: pivot, the position of the eye and the distance."""
    pivot = hou.Vector3(port.defaultCamera().pivot())
    eye = hou.Vector3(0.0, 0.0, 0.0) * port.viewTransform()
    return {"target": [round(value, 4) for value in pivot],
            "look_from": [round(value, 4) for value in eye],
            "radius": round((eye - pivot).length(), 4)}


def aim(port, target=None, look_from=None, radius=None):
    """Point the view at a place in the scene.

    target is what the view turns around. look_from is a position that says
    from where. radius is the distance between the two. Any of them alone is
    useful: target alone moves the pivot, radius alone comes closer.

    The eye of a viewport camera is pivot + (translation - pivot) * rotation,
    so the eye at `radius` from the pivot needs translation = pivot +
    (0, 0, radius). The view is read back and compared with the request: a
    picture from another place than the one asked for is an error, not a
    picture.
    """
    before = _view(port)
    camera = port.defaultCamera()
    if target is not None:
        camera.setPivot(hou.Vector3(target))
    pivot = hou.Vector3(camera.pivot())
    if look_from is not None:
        rotate = hou.hmath.buildRotateLookAt(hou.Vector3(look_from), pivot,
                                             hou.Vector3(0, 1, 0))
        camera.setRotation(rotate.extractRotationMatrix3().transposed())
        if radius is None:
            radius = (hou.Vector3(look_from) - pivot).length()
    if radius is None:
        radius = before["radius"]  # keep the distance, around the new pivot
    camera.setTranslation(pivot + hou.Vector3(0, 0, float(radius)))
    if camera.isOrthographic():
        camera.setOrthoWidth(float(radius))
    port.setDefaultCamera(camera)
    port.useDefaultCamera()
    view = _view(port)
    if abs(view["radius"] - float(radius)) > 1e-3 * max(1.0, float(radius)) or (
            look_from is not None and (hou.Vector3(view["look_from"])
                                       - hou.Vector3(look_from)).length() > 1e-3 * float(radius)):
        raise RuntimeError(f"The view did not take: asked look_from {look_from} at radius "
                           f"{radius} around {list(pivot)}, got {view}.")
    return view


def fit(port, what, fill=0.9):
    """Frame the view on something, with room around it.

    `what` is "selection", "all", or the path of a node: the box of what that
    node cooked. fill is how much of the picture the thing takes; below 1 it
    leaves air around the subject, which is what makes a picture readable.
    """
    if not what:
        return None
    if what == "selection":
        port.frameSelected()
        return "selection"
    if what == "all":
        port.frameAll()
        return "all"
    node = hou.node(what)
    if not node:
        raise ValueError(f"frame: no node at {what}. Use 'selection', 'all', "
                         f"or the path of a node.")
    if isinstance(node, hou.LopNode):
        # The viewer shows the stage of the node, and a stage has no box here.
        port.frameAll()
        return what
    box = node.geometry().boundingBox() if hasattr(node, "geometry") else None
    if box is None or not box.isValid():
        raise ValueError(f"frame: {what} cooked no geometry to frame.")
    if fill and float(fill) != 1.0:
        # hou.BoundingBox cannot scale itself, so grow it around its centre.
        grow = (box.sizevec() * (1.0 / float(fill) - 1.0)) * 0.5
        box.setTo((*(box.minvec() - grow), *(box.maxvec() + grow)))
    port.frameBoundingBox(box)
    return what


@contextmanager
def private_viewer(viewer, network=None):
    """A floating scene viewer of our own that starts from the view of the user.

    A capture that changes the view, the network, the camera or the renderer
    draws here, so the viewer of the user never changes: in Houdini 22 a
    renderer switch drops a USD camera, setCamera resets the 2D window, and a
    progressive render starts again from zero. A floating panel also draws
    while the main window is minimized. It closes when the picture is written.
    """
    source = viewer.curViewport()
    width, height = source.resolutionInPixels()
    # A setPwd in any pane moves every pane that is not pinned, the viewer of
    # the user too. Pin them while the private viewer changes its network.
    followers = [tab for tab in hou.ui.paneTabs()
                 if isinstance(tab, hou.PathBasedPaneTab) and not tab.isPin()]
    home = followers[0].pwd() if followers else None
    for tab in followers:
        tab.setPin(True)
    panel = hou.ui.curDesktop().createFloatingPanel(hou.paneTabType.SceneViewer,
                                                    position=(0, 0), size=(width, height))
    drawer = panel.paneTabOfType(hou.paneTabType.SceneViewer)
    try:
        # The panel holds a toolbar and borders: grow it so that its viewport
        # has the shape of the viewport of the user. The panel has no size
        # until a first setSize.
        panel.setSize((width, height))
        inner_width, inner_height = drawer.curViewport().resolutionInPixels()
        panel.setSize((2 * width - inner_width, 2 * height - inner_height))
        drawer.setPwd(network or viewer.pwd())
        # Each network has its own viewport object: read it after the switch,
        # or the flipbook draws nothing.
        port = drawer.curViewport()
        if drawer.pwd().childTypeCategory() == hou.lopNodeTypeCategory() and \
                viewer.pwd().childTypeCategory() == hou.lopNodeTypeCategory():
            drawer.setHydraRenderer(viewer.currentHydraRenderer())
        port.changeType(source.type())
        port.setDefaultCamera(source.defaultCamera().stash())
        _shown_set(drawer).setShadedMode(_shown_set(viewer).shadedMode())
        drawer.setUsingOCIO(viewer.usingOCIO())
        drawer.setOCIODisplayView(viewer.getOCIODisplay(), viewer.getOCIOView())
        yield drawer, port, panel
    finally:
        # The panes that follow go back to their network before they unpin.
        if home is not None:
            drawer.setPwd(home)
        panel.close()
        for tab in followers:
            tab.setPin(False)


def set_renderer(viewer, renderer):
    """Set the Hydra renderer of a viewer on a LOP network, for example
    "Karma CPU" or "Houdini VK"."""
    available = viewer.hydraRenderers()
    match = next((name for name in available if name.lower() == renderer.lower()), None)
    if match is None:
        raise ValueError(f"Unknown viewport renderer: {renderer}. Use one of: {list(available)}")
    viewer.setHydraRenderer(match)


SHADINGS = {
    "wireframe": hou.glShadingType.Wire,
    "flat": hou.glShadingType.Flat,
    "smooth": hou.glShadingType.Smooth,
    "smooth_wire": hou.glShadingType.SmoothWire,
}


def set_shading(viewer, shading):
    mode = SHADINGS.get(shading)
    if mode is None:
        raise ValueError(f"Unknown shading: {shading}. Use: {list(SHADINGS)}")
    _shown_set(viewer).setShadedMode(mode)


def set_direction(port, direction):
    """Set the view to a standard direction: front, back, left, right, top,
    bottom, persp."""
    kind = DIRECTIONS.get(direction)
    if kind is None:
        raise ValueError(f"Unknown direction: {direction}. Use: {list(DIRECTIONS)}")
    port.changeType(kind)


def write_image(viewer, port, output=None, resolution=None, frames=None, settle=None,
                shape=None, camera=None):
    """Write the viewport to a file, and confirm that the file is new.

    hou.GeometryViewport has no image export in 21.0 or 22.0, so this is a
    flipbook of one frame. An image left by an earlier call must not pass for
    this one, so the time of the file is read before and after.

    `settle` is the seconds that a progressive renderer such as Karma draws
    before the grab. Karma draws only while the event loop of Houdini runs,
    and a call holds that loop, so this is a generator: each
    `yield (seconds, done)` gives the loop back until done() is true or the
    seconds pass. See server._step. The flipbook of such a renderer can
    write its file after it returns.

    `camera` is the camera that the picture must look through. A renderer
    switch can drop it a moment after it was set, and then the picture shows
    the free view, so the link is read again just before the grab.
    """
    import time
    started = time.monotonic()
    if settle:
        yield float(settle), None
    if camera and linked_camera(port) != camera:
        port.setCamera(hou.node(camera) or camera)
        if linked_camera(port) != camera:
            raise RuntimeError(f"The viewer dropped the camera {camera} before the picture: it "
                               f"looks through {linked_camera(port) or 'the free view'}. A "
                               f"renderer switch can drop a camera; capture again.")
    if not output:
        output = new_file("mcp_viewport", ".png")
    output = os.path.abspath(output)
    folder = os.path.dirname(output)
    if folder:
        os.makedirs(folder, exist_ok=True)

    start, end = frames if frames else (hou.frame(), hou.frame())
    settings = viewer.flipbookSettings().stash()
    settings.frameRange((start, end))
    settings.output(output)
    settings.outputToMPlay(False)
    # A size of another shape than the view stretches the picture. `shape` is
    # the (width, height) of what is drawn: a camera's resx and resy, or the
    # viewport. The width decides and the height keeps that shape. With no
    # size asked, the stashed settings can hold the user's flipbook size
    # (often 1280 x 720), so the size is set every time.
    width, height = shape or port.resolutionInPixels()
    if resolution or shape:
        wide = int(resolution[0]) if resolution else int(width)
        settings.useResolution(True)
        settings.resolution((wide, max(2, round(wide * height / width))))
    else:
        settings.useResolution(False)
    before = os.path.getmtime(output) if os.path.exists(output) else None

    def written():
        return os.path.exists(output) and os.path.getmtime(output) != before

    viewer.flipbook(port, settings)
    if frames:
        if camera and linked_camera(port) != camera:
            raise RuntimeError(f"The viewer dropped the camera {camera} during the flipbook, so "
                               f"the pictures at {output} do not look through it. Use mode "
                               f"'camera' with `frames`.")
        return {"filepath": output, "frame_range": [start, end]}
    if not written():
        # A Hydra renderer writes the file after the flipbook returns.
        yield 30.0, written
    if not written():
        raise RuntimeError(f"The flipbook wrote no image at {output}")
    return {"filepath": output, "resolution": image_size(output),
            "seconds": round(time.monotonic() - started, 2)}


def image_size(path):
    """[width, height] of the file on disk: the size a caller judges shapes in."""
    from PySide6.QtGui import QImage
    image = QImage(path)
    return [image.width(), image.height()]


def new_file(stem, suffix):
    """A file name that no other capture writes over.

    Several captures in one batch would otherwise all write the same temporary
    file, and the caller would read the last one four times.
    """
    import tempfile
    import time
    return os.path.join(tempfile.gettempdir(),
                        f"{stem}_{time.strftime('%H%M%S')}_{int(time.time() * 1000) % 1000}{suffix}")


def _numbered(output, name):
    """A file name of its own for each view of a quad capture."""
    if not output:
        return new_file(f"mcp_viewport_{name}", ".png")
    root, ext = os.path.splitext(output)
    return f"{root}_{name}{ext or '.png'}"


WARM_UP_SECONDS = 0.5


def capture(mode="viewport", node=None, output=None, camera=None, direction=None,
            shading=None, renderer=None, frame=None, target=None, look_from=None,
            radius=None, fill=0.9, frame_range=None, frames=None, resolution=None,
            azimuth=None, elevation=None, settle=None, fps=24, force_update=False):
    """One picture of the viewport, or four. A generator, like write_image.

    A capture that only grabs the view draws in the viewer of the user, which
    it does not change. Every other capture draws in a private viewer.
    """
    viewer = user_viewer()
    if force_update:
        # In Manual update mode the viewer shows what cooked before.
        hou.ui.triggerUpdate()
    film = mode == "flipbook" and is_movie(output)
    if film:
        shading = shading or "smooth"
    aimed = target is not None or look_from is not None or radius is not None
    orbited = azimuth is not None or elevation is not None
    changes = mode == "quad" or aimed or orbited or any(
        (node, camera, direction, shading, renderer, frame))
    minimized = hou.qt.mainWindow().isMinimized()
    look = dict(mode=mode, node=node, output=output, camera=camera, direction=direction,
                shading=shading, renderer=renderer, frame=frame, target=target,
                look_from=look_from, radius=radius, fill=fill, frame_range=frame_range,
                frames=frames, resolution=resolution, azimuth=azimuth,
                elevation=elevation, settle=settle, aimed=aimed, orbited=orbited, fps=fps)
    with kept_display(node):
        if not (changes or minimized):
            return (yield from _draw(viewer, viewer.curViewport(), **look))
        network = hou.node(node).parent() if node else None
        if film and not node and isinstance(hou.node(camera or ""), hou.ObjNode):
            # A viewer inside one object hides or ghosts the other ones.
            network = hou.node("/obj")
        if not (camera or direction or aimed or orbited or node or frame):
            # Only the look changes: keep the camera that the user looks through.
            look["camera"] = linked_camera(viewer.curViewport())
        with private_viewer(viewer, network) as (drawer, port, panel):
            # A new panel gets its size and its first drawing from the event
            # loop. A picture before that has the wrong shape and view.
            yield WARM_UP_SECONDS, lambda: panel_place.moved(panel)
            yield WARM_UP_SECONDS, None
            report = yield from _draw(drawer, port, private=True, **look)
    report["viewer"] = ("A private floating viewer drew the picture and closed. The viewer "
                        "of the user did not change.")
    if minimized:
        report["minimized"] = ("The Houdini window is minimized, and a minimized viewer draws "
                               "nothing, so a private viewer drew the picture.")
    return report


def is_movie(output):
    return str(output or "").lower().endswith(".mp4")


# The guides that draw geometry of the scene.
GEOMETRY_GUIDES = ("CurrentGeometry", "DisplayNodes", "TemplateGeometry")


def _hide_overlays(port):
    """Hide the guides, the selection and the menus of a private viewport. Not
    with beautyPassOnly of the flipbook: it gives another colour to each pixel
    that a volume covers, and shows the overlays there."""
    settings = port.settings()
    for name, guide in vars(hou.viewportGuide).items():
        if isinstance(guide, hou.EnumValue) and name not in GEOMETRY_GUIDES:
            settings.enableGuide(guide, False)
    settings.showsName(False)
    settings.showsCameraName(False)
    settings.showsBadges(False)
    settings.showsStateStatus(False)


# The frames of a movie that its contact sheet shows.
SHEET_TILES = 9


def _movie(movie_path, pattern, span, fps):
    """Encode the frames of a flipbook. The movie is for the user, and
    `filepath` is a contact sheet of it for the agent."""
    from . import movie, sheets, timing
    numbers = timing.frame_list({"start": span[0], "end": span[-1]})
    files = [hou.text.expandStringAtFrame(pattern, number) for number in numbers]

    def missing():
        return [path for path in files if not os.path.isfile(path)]

    if missing():
        # A Hydra renderer writes the files after the flipbook returns.
        yield 30.0, lambda: not missing()
    if missing():
        raise RuntimeError(f"The flipbook wrote {len(files) - len(missing())} of {len(files)} "
                           f"frames, so there is no movie. The first one missing is "
                           f"{missing()[0]}.")
    chosen = sorted({round(index * (len(files) - 1) / (SHEET_TILES - 1))
                     for index in range(SHEET_TILES)})
    sheet = sheets.of_files([files[index] for index in chosen],
                            [f"{numbers[index]:g}" for index in chosen])
    encoded = movie.encode(files, movie_path, fps)
    return {"movie": encoded, "fps": fps,
            "for_the_user": f"Link the movie in your reply, the user wants to watch each "
                            f"version: {encoded}",
            "frame_range": [numbers[0], numbers[-1]], "frames": pattern,
            "filepath": sheet, "sheet_frames": [numbers[index] for index in chosen]}


def _draw(viewer, port, mode, node, output, camera, direction, shading, renderer, frame,
          target, look_from, radius, fill, frame_range, frames, resolution, azimuth,
          elevation, settle, aimed, orbited, fps, private=False):
    """Aim `port` of `viewer` as asked and write the pictures."""
    from . import timing
    if renderer:
        set_renderer(viewer, renderer)
    if private and settle and viewer.pwd().childTypeCategory() == hou.lopNodeTypeCategory():
        # Camera guides draw over the render.
        viewer.setShowCameras(False)
    shape = None
    if camera and camera != linked_camera(port):
        yield from look_through(viewer, port, camera)
    if camera:
        shape = camera_shape(camera)
    if direction:
        set_direction(port, direction)
    if shading:
        set_shading(viewer, shading)
    # A node to look at is a node to frame, unless the caller aims by hand
    # or looks through a camera.
    framed = fit(port, frame or (None if aimed or camera or not node else node), fill)
    if orbited:
        orbit(port, azimuth, elevation)
    if aimed:
        aim(port, target, look_from, radius)

    if mode == "flipbook":
        span = frame_range or (frames if isinstance(frames, (list, tuple))
                               else list(hou.playbar.frameRange()))
        film = output if is_movie(output) else None
        if film:
            _hide_overlays(port)
            output = os.path.join(new_file("mcp_flipbook", ""), "frame.$F4.jpg")
        if not output:
            output = new_file("mcp_flipbook", ".$F4.jpg")
        if settle:
            # A flipbook of a range draws every frame with GL and does
            # not wait for Karma. One flipbook for each frame does.
            images = []
            with timing.keep_frame():
                for number in timing.frame_list({"start": span[0], "end": span[-1]}):
                    hou.setFrame(number)
                    shot = yield from write_image(
                        viewer, port, hou.text.expandStringAtFrame(output, number),
                        resolution, settle=settle, shape=shape, camera=camera)
                    images.append({"frame": number, **shot})
            report = {"images": images, "filepath": output}
        else:
            report = yield from write_image(viewer, port, output, resolution,
                                            frames=(float(span[0]), float(span[-1])),
                                            shape=shape, camera=camera)
        if film:
            report = yield from _movie(film, output, span, fps)
    elif mode == "quad":
        images = []
        for name in ("top", "front", "right", "persp"):
            set_direction(port, name)
            fit(port, frame or (node or "all"), fill)
            shot = yield from write_image(viewer, port, _numbered(output, name),
                                          resolution, settle=settle, shape=shape)
            images.append({"view": name, **shot})
        report = {"images": images, "filepath": images[-1]["filepath"]}
    elif frames is not None or frame_range:
        images = []
        with timing.keep_frame():
            for number in timing.frame_list(frames if frames is not None else
                                            {"start": frame_range[0], "end": frame_range[-1]}):
                hou.setFrame(number)
                shot = yield from write_image(viewer, port, _numbered(output, f"{number:g}"),
                                              resolution, settle=settle, shape=shape,
                                              camera=camera)
                images.append({"frame": number, **shot})
        report = {"images": images, "filepath": images[0]["filepath"]}
    else:
        report = yield from write_image(viewer, port, output, resolution,
                                        settle=settle, shape=shape, camera=camera)
    if aimed or orbited:
        report["view"] = _view(port)
    report["framed"] = framed
    report["displayed"] = node
    report["camera"] = linked_camera(port)
    return report
