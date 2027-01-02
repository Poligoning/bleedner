# Bleedner models in Roblox Studio

For an AI agent that writes the scripts, and for the person who has Studio open. `bleedner spec roblox` and `bleedner spec kit` have the short version.

> Not yet proven: no file from here has been through a real import into Studio. The sizes, limits and steps come from Roblox's documentation of December 2026. Check the first import against [After the import](#after-the-import), and trust the picture in Studio over this page.

## From script to Studio

1. **Write the script.** Work in studs: put `units("stud")` first. A script in metres is fine too, and becomes 3.57 times larger in numbers, as a stud is 0.28 m.
2. **Look at it.** `bleedner eval --render look.png prop.pipe`, then open the picture.
3. **Write the files.**
   ```
   bleedner eval --roblox --out prop.glb prop.pipe
   ```
   This makes `prop.glb` and `prop.luau`. Every part that shows is written. Read the lines that start with `roblox:`; they give each part's size in studs and what needs fixing.
4. **Import** (person, in Studio): File > Import, choose `prop.glb`. Leave Scale Unit at Studs and Merge Meshes off. Click Import.
5. **Fix up** (person): with the import in the place, paste all of `prop.luau` into the command bar and press Enter. It sets colours, materials, size and pivots, anchors the parts, puts lights in what glows, and adds the collision boxes in a folder `BleednerCollision`. It is one undo step, and running it twice does no harm. If the place holds two copies, select the right model first. If the command bar does not take all of it, see [Long scripts](#long-scripts).

After a change to the script, do steps 3 to 5 again. To look at changes in Studio while you work, without an import, use [`bleedner sync`](SYNC.md).

## Options

| Option | What it does |
|---|---|
| `--roblox` | writes for Studio: `.glb`, or `.obj` without pictures |
| `--studs` | the numbers in the script are studs, whatever `units()` says |
| `--collide N` | at most N collision boxes per part (default 16). 0: none, and nothing collides |
| `--gaps` | says whether a player gets through where the boxes leave a part open, and where. Takes up to half a second in large scenes |
| `--collide-ramps` | stairs get a slope in place of steps |
| `--texture N` | pixels a side of each picture, 16 to 4096 |
| `--no-lights` | no lights in the parts that glow |
| `--share-meshes` | `prop.luau` gives copies the mesh of the first of them; see [Sharing meshes](#sharing-meshes) |
| `--no-rig` | a script with clips gives still parts, as they are at the start; see [Characters](#characters) |
| `--r15` | writes only a `.luau`, with clips for the characters of players; see [Animations for players](#animations-for-players) |
| `--budget N` | the whole file gets at most about N triangles; see [Fewer triangles](#fewer-triangles) |
| `--no-cache` | makes every picture anew; see [Exporting again](#exporting-again). This one does not turn `--roblox` on |
| `--check` | also says which parts float, flicker, are hidden or too thin to see, and where skin tears or parts come off in a clip, with what to write. Takes up to as long as the export. Nor does this one turn it on |
| `--roblox-decimate` | simplifies parts over 20,000 triangles, in place of splitting them |

Each of the others turns `--roblox` on.

### Fewer triangles

Small round things can have more triangles than all the rest: the nine thin rings round the grip of a sword came to 9,216, its blade to 206. Bleedner names such a part in a line that starts with `roblox:`. With `--budget N` it simplifies the parts until the whole file has at most N triangles:

```
bleedner eval --roblox --budget 2000 --out katana.glb katana.pipe
```

- **Where it takes them:** where the surface moves least, measured the same for all parts. So small curved parts give first and large ones later.
- **What stays:** anything with no more triangles than a box, every separate piece of a part, closed shapes, sharp edges, UVs, and the weights of a character. Pictures are baked on the simpler shape. Collision boxes come from the shape before. Copies stay copies.
- **If N is too low:** it stops before shapes are lost, and says how many triangles are left and which part has the most.
- **Parts with photos on their own UVs** give less, because the edges of their UV pieces stay as they are.
- A part over 20,000 triangles after this is still split, and the cuts add some triangles.

If the file has at most N triangles already, nothing changes.

### Exporting again

The pictures of patterns take most of the time of an export, so they are kept on disk. When you export again, only parts that changed are baked; the files are the same to the byte as without.

- **Where:** `$XDG_CACHE_HOME/bleedner`, or `~/.cache/bleedner`; on a Mac `~/Library/Caches/bleedner`, on Windows `%LOCALAPPDATA%\bleedner`. `bleedner cache` says where, how many and how large; `bleedner cache --clear` removes them, and nothing else that lies there.
- **How much:** 512 MiB at most. What was not used for longest goes first.
- **When a part is baked again:** if its shape, place, UVs, material, units or size of picture changed, or a photo on it, or if Bleedner itself is another build. Parts bent by a skeleton are always baked.
- **Off or elsewhere:** `--no-cache` for one export. `BLEEDNER_CACHE=off` for all; `BLEEDNER_CACHE=/some/folder` keeps them there. That folder may not be a link itself.
- **What is in them:** pictures, UVs and numbers; no names of parts, scripts or folders.

On a Mac and on Windows nothing is kept in the first ten seconds after the program was put in its place, nor by a program that is replaced while it runs.

If the folder cannot be used, or the disk is full, the export bakes everything and says nothing.

## Sizes that suit a character

| | Studs | From |
|---|---|---|
| Height of a character | 5 to 5.5 | Roblox: pathfinding agent 5, fixed avatar height 5.5; a body may be up to 10 |
| Jump | 7.2 | Roblox: default of `CharacterJumpHeight` |
| Walls | 10 or higher | Roblox's level guide: nobody jumps over them |
| Doorways | 6 by 8 for one player, 10 wide for two | the kit's default; Roblox's level guide |
| Steps | 1 or lower | our choice. The docs give no greatest step height, so test higher ones |

## Building pieces

Walls, slabs, stairs, ramp, roof, pillar, fence, door frame, window and pane; `bleedner spec kit` lists their parameters. Without any they fit each other: a storey is 11 studs, a wall of 10 and a slab of 1.

```
units("stud")
floor_1 = slab(20, 20) | mat("concrete")
front = wall(20, miter=both, door=0, at=(0, -9.5, 0)) | mat("brick")
right = wall(20, miter=both, window=[-4, 4], rot=(0, 0, 90), at=(9.5, 0, 0)) | mat("brick")
back = wall(20, miter=both, rot=(0, 0, 180), at=(0, 9.5, 0)) | mat("brick")
left = wall(20, miter=both, rot=(0, 0, 270), at=(-9.5, 0, 0)) | mat("brick")
top = roof(20, 20, at=(0, 0, 10)) | mat("clay")
```

- They are ordinary parts: `cut`, `add`, `bevel` and `mat` work on them.
- `miter=both` cuts the ends of a wall at 45 degrees, so that four walls close a room without overlapping.
- A slab has its top at 0, everything else its foot. Put the next floor at `at=(0, 0, 11)`, with a `hole=` where the stairs come up.
- A part has one material, so a window is two parts: `window()` and `pane() | mat("glass")`.
- `floor()` is the maths function; the floor is `slab()`.
- A variable or `def` of yours with one of these names still means yours.

Examples: [crate](../examples/roblox/crate.pipe), [lamp post](../examples/roblox/lamp_post.pipe), [house](../examples/roblox/house.pipe), [stair tower](../examples/roblox/stair_tower.pipe).

## Collision

Studio's default collision for meshes is, in Roblox's words, not highly accurate for holes and doorways. So the meshes do not collide, and invisible boxes do.

- A box gets one box, exactly. Walls get the pieces round their openings, and doors, windows and the space under tables stay free.
- Ramps and roofs get turned boxes, so players walk on a smooth slope.
- Stairs get one box a step. With `--collide-ramps`, or if they need more boxes than allowed, they get a slope from the foot to the edge of the last step; feet then sink into the steps a little.
- Gaps under 0.9 studs, as between pickets, may be filled when that saves many boxes.
- Round shapes are approximate: a pole or barrel loses a little at its edge.
- Parts under half a stud in every direction get none.
- A part can say it itself: `leaves | collide("none")` lets players walk through, `sign | collide("box")` gets one box, `trunk | collide(8)` up to 8. That goes before `--collide`.

To see the boxes, add `check = collision(NAME, 16)` to a copy of the script and render it. A wall with a row of windows needs three boxes more than it has windows, and several walls in one part add up: past 16, make it two parts or raise `--collide`. Bleedner warns when boxes run out.

## Lights

A glowing part becomes Neon, which shines but lights nothing round it. So `prop.luau` puts a light named `BleednerLight` into it.

| What glows | Light |
|---|---|
| a bulb, flame, tube or lantern | `PointLight` in its middle |
| a flat panel with something close behind it: a screen, a sign on a wall, a lamp under a ceiling | `SurfaceLight` on the open side; a `SpotLight` if it is one of several in a part |
| a part with a `light("point")` in it or at it | `PointLight` where that is, in its colour |
| a part with a `light("spot")` in it or at it | `SpotLight` with its direction and angle |

- It starts at a glow of 0.5 (`emissive=` times `emission=`). Tiny dots, as on a dial, get none.
- Range comes from the glow and the area, 8 to 60 studs, and Brightness from the glow, 1 to 5. These limits are ours: Roblox's docs give none, but for the angle of a spot, at most 180. Shadows are off.
- A `light()` also counts in a part that does not glow, if that is no longer than 10 studs, as a lamp shade. Other `light()`s, for the picture only, stay out, and Bleedner says how many.
- A model gets at most 16, the brightest. Bleedner says how many places were left out.
- Lit windows of `mat("windows")` and other patterns that glow in places get none.
- Running `prop.luau` again puts back the lights as they were: rename one that you changed, or it is replaced.

## Characters

A script with `skeleton()`, parts that `bind()` bent, and `clips()` gives one skinned character. [imp.pipe](../examples/roblox/imp.pipe) is one, with idle, walk and attack.

> Tried against a stand-in for Studio only (`tests/roblox/rigged.lua`), and the file with Blender's importer. Nobody has seen one in Studio yet.

1. **Write the files:** `bleedner eval --roblox --out imp.glb imp.pipe`. Its lines name each clip, how long it is, and how many studs a second it walks.
2. **Import** (person, in Studio): File > Import, choose `imp.glb`. Check that Rig Type is Custom. Leave Merge Meshes off. Click Import.
3. **Set it up** (person): paste all of `imp.luau` into the command bar and press Enter. Output says how many bones and which clips it has.
4. **See it move** (person): press Play (not Run, which has no player to show it to). The imp stands and plays `idle`.

What the model then has:

| In the model | What it is |
|---|---|
| `HumanoidRootPart` | an invisible box, the only part that collides; its front is the front of the figure. Move the model by it |
| `AnimationController`, or a `Humanoid` | plays the clips. For a Humanoid, so that `Humanoid:MoveTo()` works, set `HUMANOID = true` near the top of the `.luau` before you paste it. Without it the root part is anchored and stands where it is |
| `Clips` | a KeyframeSequence for each clip, with its loop and priority |
| `Animations` | a module: `require(model.Animations).play("attack")`, `.stop("attack")` |
| `Animate`, `PlayOnce` | scripts: idle, walk or run by how fast the root part moves, and any clip whose name is written into the model's attribute `Play` |

```lua
model:SetAttribute("Play", "attack")  -- from a server script; each player's machine plays it
```

**For a published game** each clip has to be published once; a clip that was not plays only in Studio. This is Roblox's rule, not ours.

1. Right-click the clip in the folder `Clips` > Save to Roblox. Or select the model, open Avatar > Clip Editor, load the clip there, then **...** > Publish to Roblox.
2. Copy the number that it gets, and write it into the clip's attribute `AnimationId`.

Running the `.luau` again keeps those numbers. It replaces all else that it made, so rename a script that you changed. After a change to a clip in the `.pipe`, publish the clip anew.

- **Size:** a player is 5 to 5.5 studs high.
- **On the spot:** clips do not travel; a script moves the model. `Animate` plays a walk up to twice as fast, or half as fast, to fit the speed; past that the feet slide. The export tells the studs a second that each clip covers: the imp's walk 1.3, for its legs are short, while Roblox lets characters walk at 16. For a fast one add the clip `run`, or a longer step with `stride=` in `cycle()`.
- **Priority** comes from the name: `idle` and `sit` Idle; `walk run crouch climb swim fall jump turn flap glide fly`, and whatever repeats and covers ground, Movement; all else Action, which plays over those. A longer name counts by its first word, as `walk_slow`.
- **At the end:** a clip that ends in another pose than it began with, such as `die`, stays there until the next.
- **To hold things:** end a hand with a bone of its own, `add=[("grip",head,tail,"hand_r","socket")]`. It comes as a Bone by that name, and a Bone is an Attachment.
- **More than 20,000 triangles** are split between triangles, so that the seam bends without a gap. Fewer is better for a character: a lower `remesh()`, or `decimate()` before `bind()`.
- **Not written:** collision boxes, lights, parts that are not bound, a second skeleton, scaled bones, and parts whose shape changes, but for [faces](#faces).
- A part with the name of a bone gets `_part` after it.

## Faces

A character or a head whose shapes have the names of Roblox's face poses is written with a *dynamic head*: one mesh `Head_Geo` with bones of its own, and the poses from which Studio makes a `FaceControls`. It then talks, blinks and shows feelings. [guide.pipe](../examples/roblox/guide.pipe) is one.

> Not tried in Studio. The file follows Roblox's documentation and has the same structure as Roblox's own example head, and its numbers and the script were checked without Studio (`tests/roblox/test_facs.py`). See [what is not known](#what-is-not-known).

**People** have it by themselves: a `person()` with `clips()` gets 35 poses, all 17 that the Marketplace asks for among them.

**A head of your own** needs shapes. Write them before `bind()`, with 0 at the end so that the face rests:

```
lids = lids_at(0) | morph("EyeClosed", lids_at(1), 0) | bind(p, "head")
mouth = m | morph("JawDrop", [((0,-0.5,3), (0,0,-0.1), 0.2)], 0) | bind(p, "head")
```

- **Names:** those of [Roblox's list](https://create.roblox.com/docs/avatar/dynamic-heads/facs-poses-reference), such as `JawDrop`, `Pucker`, `LeftEyeClosed`. Without `Left` or `Right`, as `EyeClosed` or `LipCornerPuller`, a shape becomes both, cut at the bone that the face hangs on, or for a head alone in the middle of its widest part with a shape. `blink happy sad angry aa ou oh ee` and `lookup lookdown lookleft lookright` are known too.
- **The least:** `JawDrop` to talk and `EyeClosed` to blink. Bleedner says if one is missing.
- **Bones** named `jaw`, `lid_l`, `lid_r`, `eye_l` and `eye_r` give `JawDrop`, `EyeClosed` and `EyesLook...`, if the skeleton is a person, has a lid that moves something, or the script has one of the shapes above. A shape of that name goes first.
- **A head alone** needs no skeleton and no clips. All parts of the script then become one character.
- **Parts:** all that the face moves become `Head_Geo`, in one picture with a field for each part. What is clear or glows comes solid there. The rest, such as hair, stays as it is.
- **Most:** 20,000 triangles for `Head_Geo`, else the face stays still and Bleedner says so. Use `detail=1` or a coarser `remesh()`. With `--budget` or `--roblox-decimate` its parts are simplified until they fit, also where the budget is larger; `--tally` does not know of that.
- **Parts called `Face`, `FaceMover`, `Clips`, `Animations`, `Animate`, `PlayOnce` or `AnimSaves`** get `_part` after it, as the scripts have these names.

Import it as any [character](#characters). The `.luau` adds a module `Face` and a script `FaceMover`:

```lua
model:SetAttribute("Talk", "Hello there")  -- from a server script; the mouth follows the letters
model:SetAttribute("Look", "happy")        -- neutral happy sad angry surprised scared sleepy wink
```

In a script on the player's machine, `require(model.Face)` has `talk(text)`, `look(name, seconds)`, `blink()` and `set("JawDrop", 0.5)`. It blinks by itself, and waits for a head that is streamed in later. Where a clip of the script moves the shapes or the face bones, the face moves along when that clip plays. The mouth goes by the letters of the text, not by sound.

If Studio makes no `FaceControls`, `Face` moves the bones of the head instead, and Output says so. All of the above works the same, but the Animation Editor then has no sliders for the face.

### What Roblox asks for

Read in January 2027:

| Question | Answer | From |
|---|---|---|
| Does the importer take face poses from a GLB? | Yes, since 2023: "Dynamic heads in glTF work identically with their FBX counterparts", with the custom properties in the file | [Roblox staff](https://devforum.roblox.com/t/3d-import-recap-aug-oct-2023-avatar-workflow-improvements-and-more/2701407), [dynamic heads](https://create.roblox.com/docs/avatar/dynamic-heads) |
| What maps frames to poses? | Custom properties of `Head_Geo`: `RootFaceJoint` with the name of the bone over all face bones, `Frame0` = `Neutral`, and `Frame1`, `Frame2` ... each with a pose. Each pose once, none empty. In a GLB these are the `extras` of the node | [tutorial](https://create.roblox.com/docs/art/characters/facial-animation/create-basic-heads), [errors](https://create.roblox.com/docs/avatar/dynamic-heads/test) |
| Which bones? | Any names and order, all under the root face joint, which is under the head; fewer than 50; each name once | the tutorial |
| Weights | At most 4 bones a vertex, none for the root | [bodies](https://create.roblox.com/docs/avatar/character-bodies/specifications#skinning) |
| Which poses must be there? | For your own game only `Neutral`. For the Marketplace 17, and a cage, which Bleedner does not write | [specifications](https://create.roblox.com/docs/avatar/dynamic-heads/specifications) |
| What does FaceControls offer? | A property from 0 to 1 for each of 50 poses, for scripts and the Animation Editor. The bones are hidden then | [FaceControls](https://create.roblox.com/docs/reference/engine/classes/FaceControls) |

### What is not known

The docs do not answer these. After the first import, look at them in this order:

1. **Is there a `FaceControls` in `Head_Geo`?** All heads in Roblox's docs are on R15 bodies. Ours are imported as Custom.
2. **Does `JawDrop` = 1 open the mouth, and `LeftEyeClosed` = 1 shut the left eye?** A GLB has seconds and no frame rate. Bleedner writes 24 frames a second, as Roblox's example head has and Blender does. If each control shows the pose of another, this is why.
3. **Does Output name an error about the head?** Tell its text to whoever made the file.

Not written: a cage, poses for two controls at once (correctives), and the tongue. So it is for your own games, not for sale on the Marketplace.

## Animations for players

`--r15` turns the clips of a `skeleton("biped")` into ones for the R15 characters of players: emotes, attacks, dances. [emote.pipe](../examples/roblox/emote.pipe) has one of each.

1. **Write the file:** `bleedner eval --r15 --out moves.luau emote.pipe`. The script needs one part that is bound to the skeleton; it is for you to look at and does not go along.
2. **Paste** all of `moves.luau` into Studio's command bar. Nothing is imported or uploaded.
3. **Try it:** press Play, then 1, 2, 3 ... for the clips in the order of their names, 0 to stop.
4. **Use it** in a LocalScript, for the player's own character:
   ```lua
   local Emotes = require(game:GetService("ReplicatedStorage").BleednerEmotes.Emotes)
   Emotes.play(character, "cheer")
   ```
   Delete `BleednerEmoteKeys` in StarterPlayerScripts when you have keys or buttons of your own. For a published game publish each clip, as [above](#characters).

- A name that ends in `_upper`, such as `slash_upper`, moves only what is above the waist, so that the legs go on walking.
- R15 has 15 parts and our biped some bones more. The chest carries what spine and chest do, the head what neck and head do. What the shoulders add, a shrug, gets lost; the arms still point where ours do. Fingers and toes stay still.
- Bodies differ. Arms and legs point as ours do on all of them, but hands that touch on our figure may miss on one with short arms.
- To sell an emote, Roblox wants under 10 seconds and a CurveAnimation: open the clip in the Clip Editor and press its Curve Editor button.

### How the turns are worked out

For those who change this. `tests/roblox/test_rig.py` checks it: the joints are where the plain `.glb` has them to 0.01 studs.

A bone of ours rests with the axes of the world and has in each frame a turn `q` about its joint `h` and a shift `v`, both as its parent sees them. What moves the points round bone `i` is then

    M(i) = M(parent) * T(h + v) * q * T(-h)

*A bone in Studio* stands at rest at `B(i)`, its WorldCFrame, which may be turned in any way, and the next bone above it that is there is `j`. Roblox puts it at `parent now * CFrame * Transform`, and at rest `CFrame = B(j)^-1 B(i)`. It is to be at `M(i) B(i)` and its parent is at `M(j) B(j)`, so

    Transform = B(i)^-1 * M(j)^-1 * M(i) * B(i)

with `M(j) = 1` right under a part. That needs neither our parent to be there nor our axes, so bones that the importer drops or turns do no harm. `M` is in the space of the file, and `B` is taken there first, by where the meshes are.

*R15* rests with its arms and legs straight down and no joint turned. So a part `s` that follows our bone `b` has the turn `G(s) = W(b) * C(b)` from its rest. `W(b)` is the turn of our bone in the world. `C(b)` is the shortest turn from straight down to the way our limb lies at rest; for torso, head and feet it is none. A joint holds the part as its parent sees it:

    Transform(s) = G(parent)^-1 * G(s)

Our left is +x, front -y, up +z, and a Roblox character's right is +x, up +y, front -z: (x, y, z) becomes (-x, z, y), a turn without a mirror, so the axis of a quaternion goes the same way. The shift of the hips is scaled by the length of the legs. Its height is then set so that the lower foot is as high over its rest as ours, for thigh and shin are not divided alike.

## Limits

- 20,000 triangles a mesh. Larger parts are split into `NAME_1`, `NAME_2` and so on, which look the same.
- One material a part. Patterns such as brick or wood become pictures.
- Parts must be closed solids, at least 0.05 and at most 2048 studs long.
- The camera, the sun and motion without a skeleton are not written; of the lights, only [those of lamps](#lights). Skeletons and their clips: [Characters](#characters).
- `group("House", [...])` makes a Model. Its `pivot=` is where Studio moves and turns it. Without `pivot()` or a group, a part's pivot is the middle of its base.

### Many parts

Roblox gives no greatest number of parts. Its importer does not notice that parts are copies: the guide on [performance](https://create.roblox.com/docs/performance-optimization/improve)
says "The Importer doesn't do any de-duplication of meshes", and that copies are drawn together only if they have the same mesh and pictures. A town of 2,000 parts so becomes 2,000 meshes to
load and up to as many draw calls. Its example of a budget is [1,000 draw calls](https://create.roblox.com/docs/performance-optimization/design) for the weakest device.

So Bleedner warns from 1,000 MeshParts on, or from 200 that are copies of others; these two numbers are our choice. For a map, export each kind once, as one house, one tree and one lamp, and place the copies in Studio: copies made there keep their mesh.

A file over 20 MB gets a warning too. That is the most that Roblox takes in one upload by [Open Cloud](https://create.roblox.com/docs/cloud/guides/usage-assets). For Studio's own importer the docs name no limit.

### Sharing meshes

With `--share-meshes`, `prop.luau` calls `MeshPart:ApplyMesh` for each copy, with the first of its kind. They then have the same mesh and pictures, which is what Roblox needs to draw them together and to load them once.
Copies are parts of the same shape and pictures that were moved but not turned or scaled. Each keeps its size, place, colour and collision boxes. If Roblox refuses, a copy keeps its own mesh and Output says how many.

It is off because it has only been tried against a stand-in for Studio, `tests/roblox/studio.lua`. To try in a real one, with a file of some 20 copies, half of them with a pattern such as `mat("wood")`:

1. Does `ApplyMesh` work from the command bar, outside a playtest? Output must say `N copies have the mesh of another part now`, and nothing of copies that keep their own.
2. Is `MeshId` the same for all copies after it, and for those with pictures also the `ColorMap` of their SurfaceAppearance, or their `TextureID`?
3. Does each copy have the size, place and turn that it had before? Compare `Size` and `Position` of one in Properties, before and after. The docs do not say what `ApplyMesh` does to them, so the script sets them again.
4. Does one Undo take all of it back, meshes too?
5. Are they the same after saving, closing and opening the place, and in a playtest?
6. Is it worth it? In a playtest, note Draw Calls in the render statistics (Shift+F2), with the option and without, from the same spot.

### Distant detail

Bleedner writes no low-detail copies, because Studio makes its own. A MeshPart's `RenderFidelity` is Automatic by default, and lowers the detail at 250 and 500 studs. For whole buildings, set the Model's `LevelOfDetail` to SLIM: it also joins the parts into fewer draw calls. SLIM needs `StreamingEnabled`, a place saved to Roblox, and Team Create.

## Long scripts

Copies cost some 15 characters each in `prop.luau`: a shape with its collision boxes is written once, in digits of its own, and each part has a place. Shapes that differ, also only in turn or size, cost some 12 characters a box. A town of 2,000 parts has 160,000 to 190,000. The boxes in Studio are within 0.01 studs of those that `collision()` shows. Roblox's docs name no limit for the command bar. Without the beta feature Multi-line Command Bar (File > Beta Features) it is one line; `prop.luau` still works if its lines are joined. Bleedner says so when the file has over 50,000 characters. If the command bar does not take it, or cuts it short:

1. In Explorer, add a ModuleScript to ServerStorage and name it as the file, here `prop`.
2. Paste all of `prop.luau` into it, in place of what is there.
3. Run this line in the command bar. It is at the top of `prop.luau` too, with the right name:
   ```
   local s = game:GetService("ServerStorage")["prop"]; local ok, f = pcall(loadstring, s.Source); if ok and f then f() else require(s:Clone()) end
   ```
4. Delete the ModuleScript.

`loadstring` with the text itself in the command bar would be just as long, so it does not help; here it reads the text from the ModuleScript. A plugin would work as well, but is more to set up. Over 190,000 characters, lower `--collide` or export the scene in several files.

## Warnings

| `roblox: NAME ...` | What to do |
|---|---|
| has no thickness | `\| solidify(0.1)`, or build it as a box |
| is not closed | `\| repair()`; if that fails, overlap the solids that only touch, and let cutters pass right through |
| N boxes leave P% of it without collision | raise `--collide`, or split it into parts, if players walk there. `--gaps`, a picture with `--collision` and the export of the agent server say whether a player gets through, and where; where that takes too long, in very large scenes, they leave it out |
| is only T studs thick | make it 0.05 or more, or `add` it to a larger part |
| is N studs long, over Roblox's 2048 | an error, and nothing is written: check `units()` and `--studs` first; else make several parts. `--no-strict` writes it all the same |
| FILE is in studs and the script in m | `units("stud")` at the top |
| has more than one material | make a part for each material |
| has UVs outside 0 to 1 | `\| unwrap()` after the cuts and bevels, or put the repeats in the picture |
| faces of one part on top of each other (with `--check`) | `add()` in place of `join()`, or move one piece a little further out |
| has a photo without UVs | `\| unwrap()` after the cuts and bevels |
| still has N triangles | an error as well: `--roblox-decimate`, or lower `segs=` and bevel `segs=` |
| N triangles are left, over --budget | build the part that it names simpler, leave parts out, or raise `--budget` |
| lost its shape when simplified | leave out `--roblox-decimate` |
| the name of X clashes | rename one of the parts |
| a cut through NAME could not be closed | `\| repair()`, or fewer triangles, so that it need not be split |
| the .luau has N characters | lower `--collide`, or export the scene in several files |
| N MeshParts, M of them copies of others | see [Many parts](#many-parts) |
| N MeshParts are many for one import | the same |
| the file has N MB | `--texture 256`, fewer copies, or several files; see [Many parts](#many-parts) |
| skeletons and motion are left out | nothing, if the first frame is what you want. For a character: `clips()`, and parts that `bind()` bent |
| the skeleton is left out, for it has no clips | nothing for a statue; `clips("idle")` for a character |
| left out, for they do not move with the skeleton | `bind()` them, or export them in a file of their own |
| left out, for they move with another skeleton | one file for each character; `bind()` after every change of shape |
| clip X does not end as it starts | end it on its first pose, or `clips(once=["X"])` |
| clip X walks N studs away | leave out `path=` and `travel=`: in a game a script moves the model |

## After the import

Check these once. If one is wrong, tell the agent what you see.

- **Size**: the part's `Size` in Properties matches the size that Bleedner printed.
- **Colour**: nothing is plain grey. If it is, `prop.luau` has not run, or did not find the part; its message in Output names those.
- **Direction**: select the folder `BleednerCollision`; the outlines of its invisible boxes lie on the mesh. For a model of one part they can face the wrong way: set `TURN` near the top of `prop.luau` to 90, 180 or 270 and run it again.
- **Walking**: play, go through each door, up the stairs, and along the walls.
