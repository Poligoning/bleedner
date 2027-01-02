# A model in Roblox Studio that follows the script

```sh
bleedner sync chair.pipe
bleedner sync --port 34900 chair.pipe
```

A plugin in Roblox Studio shows the model in the open place. Save the script, or a mesh or picture that it uses, and the model
changes there. You do not export, import or paste anything meanwhile.

It has been tried in Roblox Studio.

It is a live preview: **the meshes are not saved with the place**. To keep a model, export it with `bleedner eval --roblox` and
import that file, as in [ROBLOX.md](ROBLOX.md).

## Set up the plugin once

The plugin is in the folder `studio`. Python 3 makes one file of it:

```sh
python3 studio/build.py --install        # Windows and macOS: writes it into Studio's folder for plugins
python3 studio/build.py Bleedner.rbxmx   # writes it to a file
```

To put the file there by hand, open the tab Plugins in Studio and press Plugins Folder. It is
`%LOCALAPPDATA%\Roblox\Plugins` on Windows and `~/Documents/Roblox/Plugins` on a Mac. Start Studio again if the plugin does not
show up.

## Use it

1. Run `bleedner sync chair.pipe`. It says the address it is at.
2. Open a place in Studio, and press Bleedner in the tab Plugins.
3. Press Connect. The first time Studio may ask whether the plugin may speak to `127.0.0.1`: allow it.

The model appears where the camera looks. Move and turn it as you like: it stays there when the script changes. Ctrl+C ends
`bleedner sync`, and the model stays in the open place.

If the script has an error, the last model that worked stays, and the error is in the widget and on the terminal. It goes with the
next good save. The same holds for a script that is deleted or makes no part.

| Option | What it does |
|---|---|
| `--port N` | the port, 34873 if there is none. Write the same number in the widget. Two scripts at a time need two ports, and the widget follows one of them |
| `--studs`, `--collide N`, `--collide-ramps`, `--no-lights`, `--roblox-decimate`, `--scene` | as in `bleedner eval --roblox` |
| `--set NAME=VALUE` | sets a `param()` of the script |

## What a refresh changes

Only the model that the plugin made changes. Copies, and everything else in the place, stay as they are.

| From the script, at each refresh | Yours, and stays |
|---|---|
| shape, size and place of each part in the model | place, turn and scale of the whole model |
| colour, pattern, material, transparency, reflectance | children, attributes and tags that you add to a part |
| groups, pivots, collision boxes and lights | a part's other properties, such as `Anchored`, `CanCollide`, `CanTouch`, and a texture asset in `TextureContent` |
| | names that you give to the model or its parts |

- A part that you move by itself goes back to its place at the next refresh, and one that you delete comes back.
- A part that gets another name in the script but keeps its place and size is still the same part, with all you put in it.
- A part that is gone from the script is removed. It stays if you put something into it, renamed it, or gave it a tag or an
  attribute, and the widget says so. The same goes for its boxes and lights. Delete it yourself if you do not need it.
- A part that you drag out of the model is yours. The next refresh adds a new one in the model.
- A part to which you give a mesh asset of your own stays as it is.
- Each refresh is one step for Undo. A refresh that changes nothing makes none.
- A model that arrives damaged is refused as a whole, and the place stays as it was.
- Nothing changes while a playtest runs.

### Copies

Copy parts or the whole model as you like. A copy is yours: it does not follow the script, and is never changed or removed.

The plugin tells its own from copies by the folder `BleednerSync` in ServerStorage, which refers to each thing it made. The folder
is saved with the place, so this still works after you open it again. You can delete it when you no longer use the plugin. If the
folder or the model that it made is gone, the plugin cannot tell what is a copy. Then it leaves all there is, adds a new model
and says so in the widget. This is also so if you cut the model and paste it, because what you paste is a copy.

### Which script a model belongs to

A model belongs to one script file and to one person. Two scripts never share a model, even if they have the same name.

- If you move or rename the script, or its folder, it counts as another script. The old model stays, and a new one is added.
- In Team Create each person's plugin makes and changes its own model, even if both have the same script. The same goes for one
  person with two computers.
- The place holds no path: only the name of the script, a short hash of its path, and a random number that the plugin gave itself.

To go on with the old model after you moved the script, connect once, so that the new model is there. In ServerStorage, in
`BleednerSync`, there is one entry for each model. Copy the attribute `BleednerScript` from the new entry, then delete the new
entry and the new model, and paste it into the attribute of the old entry. The old model changes at the next refresh: save a
change to the script, or press Disconnect and Connect.

## Where it differs from the export

Names, groups, shapes, sizes, places, pivots, colours, materials, collision boxes and lights are those of
`bleedner eval --roblox --no-rig`.

- Patterns and pictures show their colours, in pictures of at most 512 pixels a side. Relief, shine and glow in places are in the
  export only. Studio takes up one new picture per frame, so after a large change they come one after the other.
- Skeletons, skins and motion are left out: the parts stand as in the first frame.
- A part over 20,000 triangles, the most that Roblox takes, is shown as several parts, as in the export. The widget and the
  terminal say which. `--roblox-decimate` makes it simpler in place of that.

## Why it is not saved

The plugin makes the shapes with Roblox's `EditableMesh`. Such a mesh lives in the memory of the open place and has no asset ID.
The same goes for its pictures, which are `EditableImage`s. In a playtest, or for others in Team Create, the parts may have no shape
or show a cyan and magenta chequerboard, because neither is sent from one to the other. After you open a saved place again, press
Connect: the shapes come back into the same parts.

Roblox also has calls that upload such a mesh as a new asset to your account. The plugin does not use them. Every save would
make another asset, and they need a setting in Studio that is off by default.

## What the server lets in

It listens at `127.0.0.1` only, so other machines cannot reach it. It answers `GET`, writes nothing and opens no file by a name
from a request. It refuses requests whose `Host` is not `127.0.0.1` or `localhost` with its port, and what a web page
in your browser asks for (`Origin`, `Sec-Fetch-Site`), and sends no CORS headers, so a page cannot read the model. It can find out that something
listens at the port. Other programs on your machine can.

| Request | Answer, as JSON |
|---|---|
| `GET /v1/state` | `name`, `rev`, `busy`, `error` (empty if there is none), and `session`, another one each time the program starts |
| `GET /v1/model?rev=N` | the model at revision N: `parts`, `meshes`, `pictures`, `groups`, `lights`, `pivot`, `notes`, and `id`, which stays the same for a script as long as its path does. 409 if there is a newer one |

`rev` starts at 1 and goes up when the model changes, not with every save. Lengths are in studs, in Roblox's axes, with Y up. A
part names its mesh by its place in `meshes`, counted from 0; equal parts share one. Positions of a mesh count from the middle of
its box, and that middle is the part's `position`. Colours are sRGB, as `rrggbb`. A part with a pattern names its `picture` in the same
way: `width`, `height` and `rgba`, which is four bytes a pixel from the top left, in Base64.

The plugin asks for the state about three times a second, and for the model when `rev` is new. Roblox allows a plugin 500 requests a minute.

## If it does not work

| The widget says | What to do |
|---|---|
| No answer at ... | Run `bleedner sync`, and compare the port. In Studio, look in Plugins, Manage Plugins whether Bleedner may make HTTP requests |
| What answers at ... is not bleedner sync | Another program has that port: give `--port` another number |
| Studio takes no changes now | Stop the playtest |

`port 34873 is taken` on the terminal: another `bleedner sync` runs, or another program has the port.
