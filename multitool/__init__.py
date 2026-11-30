# -*- coding: utf-8 -*-
"""MultiTool Ultimate - Maya 2022 -> 2026.

Mo tool:   import multitool; multitool.run()
"""
import sys


def run(check_update=True):
    from . import ui
    try:
        from . import shelf
        shelf.update_icon()          # nut cu tren shelf -> icon moi
    except Exception as e:
        print("[MultiTool] Shelf icon: %s" % e)
    return ui.launch(check_update=check_update)


def reload_and_run():
    """Xoa module cu khoi bo nho, import lai ban moi va mo lai tool."""
    try:
        from . import ui
        ui.close_all()
    except Exception:
        pass
    for name in list(sys.modules):
        if name == "multitool" or name.startswith("multitool."):
            del sys.modules[name]
    import multitool
    return multitool.run(check_update=False)


def version():
    from . import config
    return config.local_version()
