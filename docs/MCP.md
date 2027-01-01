# For AI agents: `bleedner mcp`

A server of the [Model Context Protocol](https://modelcontextprotocol.io), so that an AI program can make models by itself. It
talks over standard input and output, needs no network, and speaks the revision of 2026-07-28 and those from 2024-11-05 on.

## Add it

Claude Code, in the folder of your project:

```sh
claude mcp add bleedner -- /path/to/bleedner mcp
```

Most other programs take this in their settings:

```json
{
  "mcpServers": {
    "bleedner": { "command": "/path/to/bleedner", "args": ["mcp", "--dir", "/path/to/your/models"] }
  }
}
```

`--dir` is the folder it reads scripts from and writes files to; without it that is the folder it is started in.

## What it can do

| Tool | |
|---|---|
| `guide` | the language in short, and its topics: `kit` (walls, roofs, stairs), `characters` (with a skeleton and clips), `people`, `roblox`, `materials`, `scene`, ... |
| `check` | runs a script: each part with faces, whether it is closed, volume and box; all errors at once, by line. Writes nothing |
| `render` | a picture to look at, from the side you name: `iso`, `front`, `back`, `left`, `right`, `top`, or with `views` from several sides in one picture. `good` traces light |
| `export` | writes a model (GLB, OBJ, STL, 3MF, STEP and more); with `roblox` one for Studio, with its script beside it |
| `inspect` | measures a model file |

Then ask for what you want: "make a wooden market stall for Roblox, 12 studs wide, and show me pictures from two sides".

What the guide, warnings and errors say is put in terms of these tools: `guide with topic materials`, `raise collide`. What only
the command line has is left out of the guide, but for the topic `cli`.

## What it cannot do

- It writes only into its folder, also by way of links, and only model files, pictures and `.pipe` scripts. Baked
  textures of Roblox exports also go to Bleedner's own cache, as from the command line (`BLEEDNER_CACHE=off` turns that off). Scripts can load models
  and pictures from elsewhere, if you can read them.
- Each call is a run of its own with a limit: 60 seconds for a check, 300 for a traced picture or an export.
- It does not put anything into Roblox Studio: you import the file, and run the `.luau` in the command bar ([ROBLOX.md](ROBLOX.md)).
