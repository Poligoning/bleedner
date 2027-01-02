#!/usr/bin/env python3
import os, sys
from pathlib import Path
from xml.sax.saxutils import escape

SOURCES = Path(__file__).resolve().parent / "src"


def item(kind, name, text, number, inside=""):
    return (
        f'<Item class="{kind}" referent="B{number}"><Properties><string name="Name">{name}</string>'
        f'<ProtectedString name="Source">{escape(text)}</ProtectedString></Properties>{inside}</Item>'
    )


def plugin():
    modules = "".join(
        item("ModuleScript", name, (SOURCES / f"{name}.luau").read_text(encoding="utf-8"), number)
        for number, name in enumerate(("Apply", "Link", "Widget"), 1)
    )
    main = item("Script", "Bleedner", (SOURCES / "Main.server.luau").read_text(encoding="utf-8"), 0, modules)
    return f'<roblox version="4">{main}</roblox>\n'


def folder():
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "Roblox" / "Plugins"
    if sys.platform == "darwin":
        return Path.home() / "Documents" / "Roblox" / "Plugins"
    sys.exit("error: no Roblox Studio folder is known for this system: build.py FILE.rbxmx writes the plugin to a file")


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-") and sys.argv[1] != "--install":
        sys.exit("usage: build.py FILE.rbxmx    or    build.py --install")
    if sys.argv[1] == "--install":
        target = folder() / "Bleedner.rbxmx"
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        target = Path(sys.argv[1])
        if target.suffix != ".rbxmx":
            sys.exit("error: the plugin is a .rbxmx file, for example Bleedner.rbxmx")
    target.write_text(plugin(), encoding="utf-8", newline="\n")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
