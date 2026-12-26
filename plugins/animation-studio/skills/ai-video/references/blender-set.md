# A Blender model of the place: many shots, one building

Build the main place of a film once as a plain 3D model, render it from every camera the film needs, and let an image
edit model turn each render into a photograph. Every start image then shows the same building with the same stair,
lanterns and shore. Used for "One More Minute" (2026-12-25/26, a lake pavilion, 10 cameras); the pictures went through
Seedream 5.5 on Higgsfield (paid, name the price first).

## When it pays

- **Yes:** one place carries many shots, seen from different sides, from above, from the air; or a camera move has to
  pass real architecture.
- **No:** a place seen in one or two shots, or always from the same side. There a good picture, handed on as reference
  from shot to shot, is enough (the rooftop of the same film was made that way, without a model).
- Decide before the first start image. A model built later has to be fitted to pictures that already disagree.

## The way

1. **Model from code**, in metres: building, floor, stairs, railings, lamps, the one important prop (the cake table),
   shore and hills. Simple materials in the right colours, one low sun. No ornament, no wear, no people.
2. **One named camera per kind of view**: the main wide, the detail (moon gate), a long shot, straight from above, low
   from the floor, the air, the way in. Render stills at the size of the takes, look at them all on one sheet.
3. **First photograph = the main wide, empty of people.** Prompt: "Turn image 1, a plain 3D model of a film set, into a
   photograph of the real place. Keep the camera, the perspective and the position and number of every column, lantern,
   window bay, railing, stair ... exactly where they are", then the real materials with their wear, then the light, then
   "Photorealistic live-action film still ... Not a render, not a game".
4. **Every other camera gets two pictures**: its own render ("keep its camera and layout") and the first photograph
   ("the same building: take materials, ornament and light from it, not its view"). Without the second one each view
   gets its own paint and wood.
5. **People come last**: a picture of the place with the guests, then the singer from her reference sheet and the clothes
   from one fixed clothes picture. Say per image what it is for.
6. **Lay render and photograph side by side** before a take is made from it: count columns, look at stair, railing, props.
7. **Camera moves**: animate a camera in the same file, starting exactly at the camera of a finished photograph, and use
   it as motion reference (`video-reference.md`: `blockout_ref.py`, `video_ref.py --engine h3`).

## What held, what did not

| | Result (looked at side by side, six views) |
|---|---|
| columns, window bays, moon gate, stair, railing, jetty, cake table, hills | in the same place as in the render |
| long shadows on the floor, seen from above | kept as rendered: set the sun in Blender on purpose |
| another time of day | dusk with lit windows out of the same grey-day render, building unchanged |
| crane rise over the terrace (H3, Blender camera path) | followed the path, building stable; in the final film. The first seed lost a dancer for a moment, the second was taken |
| number of people | not controlled by the model: seventeen guests in one circle came as two circles |
| singer in a take | H3 in reference mode chose its own crop and dropped the cake: use the still as start image |

- The render may look like a toy. Only place, proportions and light direction are taken from it.
- Tell the edit model where the camera stands when the view is ambiguous ("we stand inside the hall under a flat timber
  ceiling: no roof tiles anywhere").
- A real or published picture may set the mood, but model your own architecture.
- Not tried: the local edit model for the whole set (Qwen-Image-Edit 2511 did it for one clay frame,
  `video-reference.md`), a room with many small things, a set that changes during the film.
