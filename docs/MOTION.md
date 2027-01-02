# Moving characters

`bleedner spec rig` has the words; this page has what is good to know beside them.

## Ready-made motions
`cycle(rig, NAME)` works on any `skeleton("biped")`, whatever its proportions: lengths go by the legs, and feet are put on the ground.

- They repeat: `walk run idle crouch climb swim sit fall dance`. `walk`, `run` and `crouch` go along with `path=` or `travel=true`, `swim` too, and `climb` goes up.
- They happen once, from standing to standing: `jump turn wave attack hit pickup`.
- They happen once and end elsewhere: `sitdown` ends as `sit` starts, `die` ends lying on its back.

To go from one to the next, mix them: `keys(t, [(1, cycle(rig,"walk")), (1.3, cycle(rig,"idle"))])`. A game engine does the same between two clips.

## See what a clip does, in words
`bleedner motion` tells what your numbers did, without a picture and in a few hundredths of a second. It is made for AI agents that write motions, and as useful by hand:

    bleedner motion fighter.pipe --clip slash
    bleedner motion fighter.pipe --clip slash --since before.pipe

It works for any skeleton: people, animals, monsters, and those from files.

- **Moments.** It finds the times that matter from the motion itself: where a hand, a foot, a tail or the tip of a weapon is fastest, turns round or stands still, and where feet land and leave.
  For each it says where those ends are, by the body ("above the head, 0.37 behind") and as `(x,y,z)`, how fast they go and which way, which feet carry the weight, and where chest and head face.
  "Ahead" and "left" go by the hips at that moment. `--times 0,0.3` takes your own times. Ends that hardly move are only named.
- **What changed.** With `--since`, an older version of the script, it starts with the differences: which ends moved, how far and when, which joints turn otherwise, what is the same to the number, which troubles are new and which are mended.
- **Troubles**, the worst first: feet that slide or go under the ground, a loop that jumps, a weapon or a hand in the body, knees and elbows bent the wrong way, joints that flip or twitch within a frame, `reach()` that falls short, standing out of balance.
  They are hints. A fight breaks such rules on purpose.
- **Goals.** Write down what you want as a note in the script. It changes nothing in what the script makes, and each run says what holds and what broke:

      # goal slash: tip fastest at 0.38; foot_r planted 0 to 0.8; hand_r above head at 0.2
      # goal slash: legs unchanged; loop closes; the cut has weight

  | Goal | |
  |---|---|
  | `hand_r fastest at 0.3` | within a frame, or `within 0.05` seconds |
  | `foot_l planted 0 to 0.4` | on the ground, and does not slide |
  | `hand_l still 0 to 0.2` | stays where it is |
  | `hand_r above head at 0.2` | also `below`, `ahead`, `behind`, `left`, `right` of any bone, and `by 0.3`. Without a time, at some moment |
  | `hand_r at (0.3,-0.5,1.2) at 0.4` | and `within 0.05` of it |
  | `legs unchanged` | since the last version: any bones, or `legs arms feet hands body` |
  | `balanced at 0.8`, `loop closes` | |

  `tip` is that of what a hand holds. Anything else is given back as "look yourself", to be judged from a picture.

Not sure which number to change? `--how tip --times 0.28` lists, for each joint above that point, which way ten degrees more about x, y and z would move it: "forearm_r: (10,0,0) 0.15 down".

What it does not see: cloth and hair, the floor of your map, and bodies other than by how thick the bones are, so a blade that just grazes the skin may go untold. Look at a picture before you are done.

## Movement from files
`p = motion(rig, "run.bvh")` puts the movement in a `.bvh`, `.glb`, `.gltf` or `.fbx` file on your skeleton. Files may have another size, another rest pose and
other names: those of Mixamo, Unreal, Unity, VRM and of the CMU recordings are known. If a joint is not found, a warning lists the names in the file,
and `map=[("arm_l", "its name")]` says which it is. `.fbx` works in the same way, from FBX 7 on.

    clips("idle", run="run.bvh")
    p = motion(rig, "run.bvh", loop=true) if clip=="run" else cycle(rig, clip)

It stays on the spot unless you say `travel=true`. Fingers are one bone here, so movements of single fingers are left out.
Check the licence of a file before you put it in a game.

## A rigged character from another program
A `.glb`, `.gltf` or `.fbx` with a skeleton, from Blender or Mixamo for example, keeps its own bones, weights and clips with these four lines:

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

## A whole motion in one picture
`bleedner motion hero.pipe --clip slash --out sheet.png` draws one picture of 1200 pixels across:

- **The moments** in a row, from the side and from the front: start and end, where the fastest end is fastest, turns round, sets off and stops.
  The right side of the body is orange, its left blue and what it holds violet. The line is the way since the moment before.
- **The whole way** of that end, from the side, the front and above. The dots are at even times: far apart is fast, close together is slow.
  The numbers at the edges are the script's own coordinates, so a place can be read off and given to `reach()`.
- **Its speed** over time, with the highest in numbers.

`--since old.pipe` adds the version before: pale bodies behind the new ones at the same times, dashed ways and a pale curve.
It then follows the ends that the picture of the version before has, so that the two can be compared.
`--trace hand_r,sword` takes other bones or parts, up to three; of a part it follows the tip. `--times 0,0.2,0.35` takes your moments, up to eight.
If the body goes somewhere, the small views go along with it, and the marks on the ground show how far it came.
Speeds are those in the world, so a dash counts for the hand as well.
