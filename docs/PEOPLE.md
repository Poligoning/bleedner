# People

Three lines make a dressed person who walks:

    rig = skeleton("person", 1.7, sex=1)
    p = cycle(rig, "walk")
    person(p, wear=["dress","shoes"], hair="chin")

`bleedner spec people` has all the words. Everything is made from Bleedner's own measures; no scanned or bought model is in it.

## Make them your own
- `person()` gives every part a name and a plain look. Change a part on a later line: `shirt = shirt | mat("denim", color=(0.2,0.3,0.5))`, or make it anew: `shirt = body(p, "shirt", length=1, loose=0.6) | mat("fabric")`. `del("soles")` takes one away.
- Your own things go with a bone: `hat = ... | bind(p, "head")`. Model them around `rig`, which stands at rest; `bone(rig, "head")` tells where a joint is. `examples/people` has a wizard with a hat and a knight in plate.
- `body(rig)` alone is one closed mesh with rings of faces round the eyes, the mouth and the joints. Cut it, add to it, and `bind(p)` afterwards.

## Faces
The eyes, the upper lids and the jaw are joints, so a blink, a look and a word need no morph targets, also in a game:
`pose(p, jaw=-15, lid_l=-32, lid_r=-32, eye_l=(0,0,20), eye_r=(0,0,20))`. `smile=` and `brows=` change the shape but not the number or the order of the points.

## In a game
- `detail=0` is a dressed person of 12,000 to 17,000 triangles, `detail=1` of 30,000 to 50,000. Long hair is the dearest part.
- Each garment has its own inside edge but no inside; the skin under it is drawn in by 6 mm so that it does not show through.
- Skirts hang from the hips and follow both thighs. In a very deep step a knee can come through.
