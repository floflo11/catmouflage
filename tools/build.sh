#!/bin/zsh
# geometry -> lightmaps -> web assets.  tools/build.sh <size> <spp>
cd "$(dirname "$0")/.."
blender -b -P tools/room.py -- export 2>&1 | grep -E "^objects|exported|Error|Traceback"
blender -b tools/room.blend -P tools/bake.py -- lamp,fire,tree,night $1 $2 2>&1 | grep -E "^baked|Error|Traceback"
blender -b -P tools/encode.py -- lamp fire tree night 2>&1 | grep -E "max|Error|Traceback"
python3 tools/pack.py
