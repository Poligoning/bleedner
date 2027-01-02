# For AI agents: `bleedner mcp`

A server of the [Model Context Protocol](https://modelcontextprotocol.io), so that an AI program can make models by itself. It
talks over standard input and output, needs no network, and speaks the revision of 2026-07-28 and those from 2024-11-05 on.

## Add it

Claude Code, in the folder of your project:

```sh
claude mcp add bleedner -- /path/to/bleedner mcp --dir /path/to/your/models
```

With `--scope user` after `add` it is there in all of your projects. `claude mcp list` shows whether it runs.

Programs with a settings file in JSON, such as Claude Desktop (`claude_desktop_config.json`) and Cursor (`.cursor/mcp.json`), take this:

```json
{
  "mcpServers": {
    "bleedner": { "command": "/path/to/bleedner", "args": ["mcp", "--dir", "/path/to/your/models"] }
  }
}
```

Codex takes this in `~/.codex/config.toml`:

```toml
[mcp_servers.bleedner]
command = "/path/to/bleedner"
args = ["mcp", "--dir", "/path/to/your/models"]
tool_timeout_sec = 320
```

Any other client needs the same two things: the program, and the arguments `mcp --dir FOLDER`. If it has a time limit for a call, set it to more than 300 seconds, for an export
or a traced picture may take that long.

`--dir` is the folder it reads scripts from and writes files to; without it that is the folder it is started in.

## The tools

| Tool | |
|---|---|
| `guide` | the language, and its topics. `topic` takes several at once: `language, roblox, materials` |
| `edit` | writes a script and checks it in one call. `script` is the whole text of a new file, `edits` are changes to one that is there. With `views` or `focus` the answer has a picture too |
| `check` | runs a script: all errors at once, or each part with triangles, whether it is closed, volume and box. Writes nothing. `budget` tells how far over or under it is |
| `render` | a picture: from one or more sides (`views`), close to some parts (`focus`), of some parts alone (`only`), without some (`hide`), from a point of your choice such as inside a room (`camera`), of a clip at several times (`clip`, `times`), with the collision boxes of a Roblox export (`collision`), beside a drawing to match (`reference`). `good` traces light |
| `motion` | what a clip does to its skeleton, in words: where hands, feet and the tip of a weapon are at the moments that matter, what looks wrong, which of the goals in the script hold, and what is different since the last call. Without a picture, and fast |
| `export` | writes a model (GLB, OBJ, STL, 3MF, STEP and more); with `roblox` one for Studio, with its script beside it. `views` adds a picture of the written file |
| `inspect` | measures a model file, or gives the text of a `.pipe` script |

`check` and `render` also take `script` in place of `file`, for a text to try that is not kept. What older versions took still works: `view` in `render`, `script` and `save_script` in `export`, which does not save over a script that the AI program has not seen.

## The loop

1. `guide` once, with all topics of the job: `language, roblox, materials` for a prop, also `kit` for buildings, `characters, rig` for what walks.
2. `edit` with `script` and `views`: the file is written and checked, and there is a picture of it.
3. `edit` with `edits` for each change, so that only the changed lines are sent:

```json
{ "file": "crate.pipe", "edits": [{ "old": "box(4,4,4)", "new": "box(4,4,5)" }], "focus": ["lid"] }
```

4. A pass for the surface: gradients, painted marks and wear on every large part. The guide shows how under Finish.
5. `render` from several sides and up close, and with `collision` for what players walk on or through.
6. `export` with `roblox`, `budget` and `views`.

Each `old` has to be in the file exactly once. If one does not fit, none of the edits is made, and the answer shows the lines that come close. A script with errors is saved all the same, so that the next edit can mend it.

For a clip, call `motion` after each change, and `render` with `clip` once it says what you want:

```json
{ "file": "fighter.pipe", "clip": "slash" }
```

The first answer has all moments. From then on it begins with what your last edit did ("hand_r: up to 0.31 away from before, at 0.38 s; same to the number: foot_l, foot_r"). `how` tells which joint moves a point which way. `since` takes an older script of the folder to compare with instead.
Notes such as `# goal slash: tip fastest at 0.38; legs unchanged` in the script are judged each time. More in [MOTION.md](MOTION.md#see-what-a-clip-does-in-words).

To match concept art, put the picture in the folder and give it to `render` with the side it is drawn from:

```json
{ "file": "axe.pipe", "views": ["front"], "reference": "axe.png", "crop": [0, 0, 0.5, 1] }
```

The answer has the drawing, the model and both laid over each other: red is where the model sticks out, blue is what it lacks. In words it says how much the outlines overlap, at which height the model is too wide or
narrow and by how much, and the main colours of the drawing. `crop` takes one figure of a sheet, here the left half. Numbers need a plain or clear background; with another one you get the pictures side by side. The outline
says nothing of depth, so look from the other sides too.

`export` says which large parts are still one flat colour, and if nobody has looked at the model from two or more sides since the last change. Both are fine if you meant it.

Answers are short. After the first time, `edit` and `render` tell only of parts that changed; `check` always tells of all. Warnings that may be meant, such as a part in separate pieces, are
one line for all parts. A warning that you had before and that still holds is only counted ("2 warnings as before").

Give `budget` with the first `edit`. Each answer then says how many triangles the file would have against it, and when it is over, what to cut:

```
OK, 16 parts, 18940 triangles, 3940 OVER the budget of 15000
to fit, about: body 4400 to 2900, head 2600 to 1700, club 2460 to 1600, mane 2184 to 1400. Left to the export these lose most: eyes 616 to 210, claws 748 to 276, fangs 334 to 162
```

It holds for the script from then on, but parts are only simplified if `export` itself gets a `budget`, and small ones with much detail lose the most by that.

For a script with `units("stud")`, with a budget, or that was exported with `roblox` before, `edit` and `check` also give what the export would warn of: parts that are too thin or too large, gaps in the collision boxes that a player
gets through, lights at no lamp, parts that come off in a clip. Only what the pictures show when they are made, and faces with expressions, come with the export alone.

You can change a script by hand between two edits. The next answer says which lines are different, and a whole new text is not written over lines that the AI program has not seen.

Then ask for what you want: "make a wooden market stall for Roblox, 12 studs wide, and show me pictures from two sides".

## What it cannot do

- It writes only into its folder, also by way of links, and only model files, pictures and `.pipe` scripts. Scripts are files that end in `.pipe`, and hidden ones are
  neither read nor written, also by `use()`: errors quote the text of a script, and so never that of another file. Baked
  textures of Roblox exports also go to Bleedner's own cache, as from the command line (`BLEEDNER_CACHE=off` turns that off). Scripts can load models
  and pictures from elsewhere, if you can read them.
- Each call is a run of its own with a limit: 60 seconds for a check, an edit or a drawn picture, 300 for a traced picture or an export. The answer then says what to make simpler. There is no
  sign of progress before that.
- An export is written whole or not at all. If it fails, the files of an older one stay as they were.
- It does not put anything into Roblox Studio. You import the file and run the `.luau` in the command bar ([ROBLOX.md](ROBLOX.md)), or watch the script
  there with [`bleedner sync`](SYNC.md).
