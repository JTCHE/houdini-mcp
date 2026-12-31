"""Keep the floating viewer of a capture off the screen of the user.

Houdini ignores a position outside the screens, and it shows the panel later,
from its event loop. So the caller waits for the window and moves it. An event
filter would act before the window shows, but a filter in Python hangs Houdini.
"""
# Left of any row of screens. Windows gives no window a position below -32768.
OFF_SCREEN = -20000


def moved(panel):
    """Move the window of `panel` off the screen. False while it does not show yet."""
    from hutil.Qt import QtWidgets
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.isVisible() and widget.windowTitle().split(" - ")[-1] == panel.name():
            widget.move(OFF_SCREEN, 0)
            return True
    return False
