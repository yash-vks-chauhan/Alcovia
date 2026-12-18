# Landscapes

Four landscapes: `north`, `south` and `west` each hold one student's two goals, and `range` holds a coach's five students. Three steps make them, and the results are already in `web/assets/land`, so you only need this to change a mountain or a trail.

```sh
cd web/landscapes
node sculpt.js build                                    # erosion and rock ledges, a few seconds each
blender -b --factory-startup -P render.py -- north build ../assets/land     # rock, snow and baked light
node trails.js build ../assets/land north               # the paths, and the heights the browser draws
```

- **Trails** can be changed without rendering again. Edit `ROUTES` in `trails.js` and repeat the last step.
- **`render.py` and `assets/world/land.js` share one mapping** from ground to picture (`unwrap` and `ease`). Its setting, `soft`, travels in each landscape's JSON, so the browser always uses what the picture was rendered with.
- A render takes about eight minutes on a laptop GPU. If the graphics card runs out of memory, add `cpu` to the Blender command.
- Made with Node.js 22 and Blender 5.2.
