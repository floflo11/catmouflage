# Catmouflage

A cozy New Year's Eve hide-and-seek: 21 cats are camouflaged in a living room. Throw yarn at anything that looks a bit too alive.

Play locally:

    python3 -m http.server 8137 --directory public

then open http://localhost:8137

## How it is made
- `public/` is the whole game (three.js, no build step). `cat.js` fur, poses and breeds; `world.js` lighting, fire, window, collision; `game.js` play; `audio.js` synthesised sound.
- `tools/build.sh 4096 72` rebuilds the room in Blender and re-bakes its lighting. Afterwards open `?dev&probes` with a receiver on port 8138 to refresh `probes.json`, which lights the cats.
- `?dev` exposes `window.G` and `devsheet.js` contact sheets for checking hiding spots.

## Credit
Cat base mesh: ["cat" by toti.shroom](https://sketchfab.com/3d-models/cat-51cc3bfb49b64128aa54ffa29f36d8c1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified (re-rigged, new coats, fur, eyes). three.js is MIT.
