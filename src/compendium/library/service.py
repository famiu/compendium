"""The Library as a service of the user's own account, started without them: systemd's
socket on Linux (units.py), a launch agent on macOS (launchd.py) and a program started at
login on Windows (startup.py). Each compendium folder has a service of its own, named
after its port: compendium-<port>.

Each module has unavailable(), why this machine cannot run a service, or None; installed(),
the compendium folder each installed service serves, by port; apply(exe, data, port), which
installs or updates a service and starts it with the package as it is now, or raises Failed;
stop(port); remove(port); log(port), where a service's messages are; and show(folder), which
opens a folder in the file manager.
"""

import sys


class Failed(Exception):
    """The service could not be installed, with why."""


if sys.platform == "win32":
    from compendium.library.startup import apply, installed, log, remove, show, stop, unavailable
elif sys.platform == "darwin":
    from compendium.library.launchd import apply, installed, log, remove, show, stop, unavailable
else:
    from compendium.library.units import apply, installed, log, remove, show, stop, unavailable

__all__ = ["Failed", "apply", "installed", "log", "remove", "show", "stop", "unavailable"]
