# Moving characters

`bleedner spec rig` has the words; this page has what is good to know beside them.

## Ready-made motions
`cycle(rig, NAME)` works on any `skeleton("biped")`, whatever its proportions: lengths go by the legs, and feet are put on the ground.

- They repeat: `walk run idle crouch climb swim sit fall dance`. `walk`, `run` and `crouch` go along with `path=` or `travel=true`, `swim` too, and `climb` goes up.
- They happen once, from standing to standing: `jump turn wave attack hit pickup`.
- They happen once and end elsewhere: `sitdown` ends as `sit` starts, `die` ends lying on its back.

To go from one to the next, mix them: `keys(t, [(1, cycle(rig,"walk")), (1.3, cycle(rig,"idle"))])`. A game engine does the same between two clips.

## Movement from files
`p = motion(rig, "run.bvh")` puts the movement in a `.bvh`, `.glb` or `.gltf` file on your skeleton. Files may have another size, another rest pose and
other names: those of Mixamo, Unreal, Unity, VRM and of the CMU recordings are known. If a joint is not found, a warning lists the names in the file,
and `map=[("arm_l", "its name")]` says which it is. `.fbx` is not read: convert it first, or take the `.glb` where there is one.

    clips("idle", run="run.bvh")
    p = motion(rig, "run.bvh", loop=true) if clip=="run" else cycle(rig, clip)

It stays on the spot unless you say `travel=true`. Fingers are one bone here, so movements of single fingers are left out.
Check the licence of a file before you put it in a game.

## A rigged character from another program
A `.glb` or `.gltf` with a skeleton, from Blender or Mixamo for example, keeps its own bones, weights and clips with these four lines:

    clips("hero.glb")
    rig = skeleton("hero.glb")
    p = motion(rig, "hero.glb", clip=clip)
    load("hero.glb", parts=true) | bind(p)

`--out new.glb` and `--roblox --out new.glb` then have the same bones, by the same names, and the same clips. `load()` alone gives the shape without bones.

`print(rig)` lists the bones. A bone called `Left Arm` is `Left_Arm` in `pose()`, and in quotes both work. If the bones have names that `motion()` knows
(Mixamo, Unreal, Unity, VRM), they also answer to `arm_l`, `head` and so on, and `cycle(rig, "walk")` and movements from other files work on them.

**Change it.** Lines after these four add to the character or replace parts of it:

    Body = load("hero.glb", part="Body") | mat("steel") | bind(p)
    hat = cylinder(0.12, 0.1, at=(0,0,1.9)) | bind(p, "head")

The first line gives the part `Body` another material: a part of the same name takes the place of the old one. Cuts, `bevel()` and the like go in the same
place, before `bind()`. New points get the weights of the nearest place on the old surface. Do not move, turn or scale the part before `bind()`, as the bones
stay where they are. A part with the name of one bone is stiff and goes with that bone. Your own soft part that lies close to the body, such as a shirt,
gets the weights of the body under it, and any other part gets weights from the bones near it.

**Add or replace clips.** `clips("hero.glb", nod=1)` has the clips of the file and one of yours. A name that the file has too replaces that clip:

    clips("hero.glb", "walk", nod=1)
    rig = skeleton("hero.glb")
    p = pose(rig, head=20*sin(6.2832*t)) if clip=="nod" else cycle(rig, "walk") if clip=="walk" else motion(rig, "hero.glb", clip=clip)
    load("hero.glb", parts=true) | bind(p)

A clip from the file repeats if it ends in the pose it starts in. `once=["Wave"]` says that it does not. To take only one clip, write
`clips(run="hero.glb")` and `clip="Run"` in `motion()`: this is as long as the first clip in the file.

**What is different from the file**

- Clips are taken apart into frames, 30 a second. `render(fps=24)` takes another number: use that of the file. A sudden change takes one frame.
- Bones turn and move but do not change their size, and a point hangs on 4 bones at most.
- A skeleton has 120 bones at most. If there are more, those that move the least go with the bone next to them.
- Shape keys are left out, and the part has its basic shape.
- Things in the file that hang on no bone stay where they are. Add `--scene` to write them too.
- Files that move whole parts and have no skeleton in them do not work here.

One warning names what was left out of your file.

## Faces and other shapes
`part | morph("happy", pulls, 0.5)` gives a part a named shape. The `.glb` has them as morph targets, at 0 to 1, so a game can set them by itself.
Name them as VRM does and its programs know them: `blink happy angry sad surprised aa ih ou ee oh`. See `examples/motion/talking_head.pipe`.
Parts whose points move in another way (a flag, something that swells) become morph targets by themselves, if the number of points stays the same.
Roblox takes no morph targets.
