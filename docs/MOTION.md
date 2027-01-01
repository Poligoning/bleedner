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

## Faces and other shapes
`part | morph("happy", pulls, 0.5)` gives a part a named shape. The `.glb` has them as morph targets, at 0 to 1, so a game can set them by itself.
Name them as VRM does and its programs know them: `blink happy angry sad surprised aa ih ou ee oh`. See `examples/motion/talking_head.pipe`.
Parts whose points move in another way (a flag, something that swells) become morph targets by themselves, if the number of points stays the same.
Roblox takes no morph targets.
