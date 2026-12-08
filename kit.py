"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The helpers run in a namespace of their own and are copied into the one the agent's code runs
in. So a variable of the agent with the name of a helper (`col`, `key`, `camera`) costs it that
one helper and breaks nothing else. REFERENCE below is what the agent reads to use them: its
core in every session (`client.py help`), a topic or one entry when it needs them. Keep the core
short: it is the price of the kit in every session. Only general helpers belong here, nothing
that is made for one scene.

An agent often runs a step again after an error. So a helper that is given a name that exists
replaces or rebuilds what has it, and the scene does not fill up with copies (Box.001).
"""

# What `client.py help` prints, read from here without running this file. First the core, which
# the agent reads in every session: keep it short, tests/test_help.py holds its budget. Then the
# topics, each from a line "## NAME: what it holds" on; `help NAME` prints one. In a topic, a
# line with two spaces in front starts the entry of a helper (its signature as in its def, then
# at least three spaces and what it does) or of a command (its arguments as in client.py);
# lines with more spaces go on with it, `help NAME` prints that entry alone. Lines at the left
# are notes of the topic. Every helper and every command has one entry, the core's line of
# commands is made from them. A new helper or command: an entry in the topic of its area. A
# topic without entries is not listed in the core yet.
REFERENCE = """\
`run` code has bpy, math, random, Vector and these helpers. One expression returns its value,
else set `result = ...`; print() works. Paths: relative to your folder.
Colors: "#rrggbb", "#rgb", sRGB (r, g, b) 0-1 or "3200K". rot= in degrees, else as in bpy.
An existing name is replaced, a material rebuilt: steps can run again. A helper's name you
assign is yours (back: key = _aif["key"]).
  clear(frames=1, fps=24)   remove all objects and unused data, set the frame range
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, **op)   new mesh object;
      kind: plane cube circle sphere ico cylinder cone torus monkey grid
  flat(name, color)   toon(name, base, shadow)   pbr(name, color, roughness=0.5, metallic=0)
      materials: unlit; lit and shadow color, needs a light; lit
  light(kind, name, energy, loc=(0,0,0), target=None)   kind: SUN POINT SPOT AREA
  world(color, strength=1)   background color
  camera(loc, target, lens=35)   scene camera, looks at target; frame() fits all
  key(ob, frame, location=(0,0,2), rot_z=90, interp="LINEAR")   set values, keyframe them
  render_setup(width, height, samples=32, engine="AUTO")   AUTO: EEVEE on a GPU, else CYCLES
## session: the Blender, your code, files
  help [TOPIC|NAME ...]   the core; a topic; the entry of a helper or command
  run [FILE|-c CODE] [--timeout S] [--full] [--atomic] [--quiet]   your Python code in
      Blender, from FILE, CODE or stdin (FILE - or none); stopped after S seconds (100, 0:
      never); --full: long output is not shortened; --atomic: if it fails or is stopped, the
      scene goes back to how it was before; stderr says what it changed: + added, - removed,
      ~ moved, Box.001 copies (did it run twice?); --quiet: not that
  stats [--reset] [--by-command]   what this session cost you so far; --reset: then count from
      zero; --by-command: which commands cost what
  do "CMD; CMD ..."   several commands in one call: one process and connection, and you write
      python3 client.py once; stops at the first that fails
  save FILE   save the scene as a .blend file
  api NAME [--grep TEXT] [--full] | api op ID | api find TEXT   the bpy API of this Blender,
      not as remembered: TYPE[.PROP] (Scene.eevee), a node type's inputs, an op's parameters;
      find: where a name is (properties, sockets, ops); enum items that really work
--pid N or --name NAME before a command talks to that Blender (start --name NAME: several).
Warnings about your code come on stderr: fix them, they mean deprecated or wrong API.
## objects: make, copy, place and remove objects
  clear(frames=1, fps=24)   remove all objects and unused data, set frames 1 to `frames`
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, smooth=None,
      ink_width=None, shadow=None, **op)   new mesh object; kind: plane cube circle sphere
      ico cylinder cone torus monkey grid; scale: a number or (x, y, z); smooth: True, False
      or degrees, sharper edges stay (cylinder, cone: 30); ink_width: an outline;
      shadow=False: casts none; **op goes to the mesh operator (size=, radius=, depth=, ...)
  text(body, mat, name=None, loc=(0,0,0), rot=(90,0,0), size=1, extrude=0.05,
      align="CENTER", bevel=0, font=None, mesh=False)   3D text centered on loc, read from
      -Y; bevel: round edges; font: a .ttf/.otf file; mesh: a mesh object (for modifiers)
  finish(mat, smooth=True, name=None)   give the object a bpy.ops ..._add() just made the
      material, smoothing (as in add) and name; returns it
  parent(child, parent)   child keeps its place in the world; parent None: unparent
  delete(pattern)   remove the objects matching ("Tree*"; or objects, a list) and their unused
      data; returns how many
Helpers that make something return it. Copies at random, on a ground or a circle; objects
lined up, spaced, fitted: help arrange.
## modelling: the shape of objects
  modifier(ob, kind, name=None, **settings)   add a modifier, or set the one of that name:
      modifier(ob, "BEVEL", width=0.1); kind as in bpy or as Blender shows it ("Array");
      returns it
  apply(ob, transform=True, modifiers=False)   bake into the data, the look stays; transform:
      True rotation and scale, "all" location too; modifiers: True (those that render, in
      order) or names
  boolean(ob, cutter, op="DIFFERENCE", apply=False)   Boolean modifier named after the cutter,
      op UNION INTERSECT too, the cutter hidden; apply: baked in, cutter removed; says when
      nothing is left or the cut leaves holes
  join(objects, name=None)   join into the first one; returns it
  separate(ob, by="LOOSE")   split into objects: LOOSE parts, MATERIAL, SELECTED; returns all
      parts, ob first
  dup(ob, loc=None, rot=None, scale=None, linked=True, name=None)   copy sharing the mesh
      (linked=False: its own), placed as given
  place_on(ob, target=None, gap=0.0)   move ob up or down until its lowest point rests on the
      target (first over its middle if not over it), else on what is below it, else z=0;
      a sphere added at z=0 is half sunk
  bisect(ob, point=(0,0,0), normal=(0,0,1), keep="below", fill=True, other=None)   cut at a
      plane: keep "below", "above" or "both" (the rest a new object); fill closes the cut
Mesh data, bmesh, UV, origin, bpy.ops without a context error: help mesh. Round edges,
fewer faces, symmetry: help detail. Rooms, stairs, pipes, furniture: help parts. Trees,
terrain, rocks: help nature.
## mesh: mesh data, bmesh, UV, origin; bpy.ops without "poll() failed, context is incorrect"
  mesh(name, verts, faces=(), edges=(), mat=None, loc=(0,0,0))   object from vertices and
      faces (lists of vertex indices), checked; closed shapes get outward normals
  edit(ob)   with edit(ob) as bm: bmesh of the mesh, written back after the block, closed parts
      with outward normals; no operator, any mode
  uv(ob, method="smart", **params)   UV unwrap: smart cube cylinder sphere unwrap; params go to
      its uv operator (uv.smart_project ...)
  origin(ob, where="BOTTOM")   move the origin, not the shape: BOTTOM, CENTER of its box,
      GEOMETRY (mean of the vertices) or a point (x, y, z) in the world
  op(name, /, objects=None, mode=None, select_all=True, **params)   run any operator
      ("uv.smart_project", params its own) where its poll passes: objects (names too)
      selected, the first active, in mode (None: EDIT for mesh. uv. curve. armature., else
      OBJECT), in EDIT all selected unless select_all=False; all comes back after, also on
      error; returns the active object
  ctx(objects, mode="OBJECT", select_all=True)   the same for several operators:
      with ctx(ob, "EDIT"): bpy.ops.mesh.inset(thickness=0.1); ...
The data API needs no context: prefer it where there is one (ob.location, modifiers, bmesh).
## shapes: solids from a few numbers, Blender's node groups, array, mirror
  lathe(name, profile, mat=None, segments=32, loc=(0,0,0), angle=360, rot=(0,0,0))
      profile [(r, z), ...] turned around Z: vase, glass, column; closed where r is 0; a
      profile that ends where it starts: a ring; normals out, smooth, UVs
  extrude(name, outline, depth, mat=None, loc=(0,0,0), bevel=0, rot=(0,0,0))   closed prism:
      outline [(x, y), ...] filled, z 0 to depth; [outer, hole, ...] for holes; bevel:
      rounded edges (a Bevel modifier)
  tube(name, points, radius, mat=None, closed=False, segments=12, smooth=True)   closed
      mesh along [(x, y, z), ...] or a curve object: cable, pipe, handle; smooth: round
      bends through the points, False: straight, mitered corners
  curve(name, points, mat=None, closed=False, smooth=True)   curve through the points, a
      path; smooth: Bezier, False: straight lines
  essentials(name=None, target=None, **inputs)   node group Blender ships (Curve to Tube,
      Scatter on Surface, Bloom ...), appended once; on an object a modifier, on a node
      tree, material or scene a node; inputs by socket name (profile_resolution=12);
      essentials(): the names
  array(ob, count, offset=(1,0,0), relative=True, merge=False)   Array modifier: offset in
      sizes of ob or (relative=False) meters; merge: weld copies that touch
  mirror(ob, axis="X", bisect=False)   Mirror modifier at the origin, axis "X", "XY" ...;
      bisect: cut at the plane first
Run again, each changes what has its name: no copies.
## detail: round edges, subdivide, thickness, fewer faces, remesh, symmetry
  bevel(ob, width=None, segments=3, angle=30)   round the edges sharper than angle (degrees);
      width in meters, None: 5 % of the thinnest side; smooth, flat sides stay flat
  subdivide(ob, levels=2, simple=False, render=None)   smoother, each level 4 times the
      faces; render: the levels in renders (None: the same); simple: the shape kept
  solidify(ob, thickness=0.02, offset=-1, even=True)   a surface made thick (meters); offset
      -1 behind the normals, 1 in front, 0 both ways
  decimate(ob, ratio=None, faces=None)   fewer faces, the shape kept: ratio of the triangles
      kept, or about faces triangles; the modifier's face_count says how many
  remesh(ob, voxel=None, smooth=True)   one closed surface of even faces, voxel meters (None:
      1/64 of the longest side): overlapping parts become one
  lowpoly(ob, faces=None, ratio=0.3)   the low-poly look: decimate to about faces (or ratio),
      every face flat; returns the modifier
  symmetrize(ob, axis="X", keep="+")   the mesh the same on both sides of its own axis: the
      + half copied onto the - side ("-": the other way); changes the mesh
Each is a modifier, returned and set again when run again. Sizes are meters in the world (an
uneven scale goes into the mesh first); past 2 million faces an error says what fits.
## parts: rooms, stairs, pipes, furniture
  room(width=4, depth=4, height=2.6, wall=0.15, doors=(), windows=(), mat=None, floor=True,
      ceiling=False, name="Room", loc=(0,0,0))   walls round width x depth inside, on loc;
      doors [(side, along, w, h)], windows [(side, along, w, h, sill=0.9)]; side N S E W
      (+y -y +x -x), along: from the wall's middle (x on N S, y on E W); floor, ceiling:
      True, False or a material; returns the walls, floor and ceiling their children
  stairs(steps=10, width=1, rise=0.18, run=0.28, mat=None, name="Stairs", loc=(0,0,0),
      rot_z=0)   solid stairs up along +y from loc, centered on x; the top at steps * rise
  pipe(name, points, radius, mat=None, bend=None, wall=0, flanges=False, segments=16)
      straight runs through the points, round elbows of bend (None: 3 * radius); wall:
      hollow, open ends; flanges: rings at the ends and at each elbow
  furniture(kind=None, mat=None, soft=None, name=None, loc=(0,0,0), rot_z=0, width=None,
      depth=None, height=None)   table desk chair stool shelf bed sofa cabinet lamp in their
      usual sizes, front toward -y, on loc; soft: cushions, mattress; furniture(): the sizes
Run again: replaced.
## nature: trees, terrain, rocks, ground from a picture
  plant(height=4, kind="leafy", seed=0, bark=None, leaves=None, name="Tree", loc=(0,0,0))
      a tree: "leafy" or "pine", standing on loc, exactly height tall; bark, leaves:
      materials
  terrain(size=20, height=2, seed=0, detail=64, roughness=0.5, mat=None, name="Terrain",
      loc=(0,0,0))   hills: size x size meters, detail squares a side, z 0 to height;
      roughness 0 smooth to 1 rugged; UVs
  rock(size=1, seed=0, detail=3, roughness=0.4, mat=None, name="Rock", loc=(0,0,0))   a
      stone size long, flat base resting on loc; detail 1 to 5
  from_heightmap(image, size=20, height=2, detail=128, mat=None, name="Heightmap",
      loc=(0,0,0))   ground from a picture: white high, black low; size along its longer
      side; UVs over it
Stones or trees on it: scatter(ob, n, on=ground), help arrange. The same seed makes the same
shape, another seed another one. Run again: replaced.
## arrange: copies at random or on a circle, line up, space, fit
  scatter(ob, count, area=None, seed=0, scale=(0.8,1.2), rot_z=True, z=None, on=None,
      spacing=None, align=False)   ob and count-1 linked copies at random: in area (x0, x1,
      y0, y1; -5 to 5) at z, or on the surface of on, base down; spacing: meters apart;
      align: along the surface; past 300 on a surface instances by Geometry Nodes (ob hidden,
      the modifier returned)
  ring(ob, count, radius, center=(0,0), face=True)   ob and count-1 linked copies on a
      circle, turned along it; returns them
  align(objects, axis="X", to="min", target=None)   line up by their boxes: to "min"
      "center" "max"; axis "X", "XY"...; target: a number, an object, None: the first
  distribute(objects, axis="X", gap=None)   even gaps between their boxes, first and last
      stay; gap: meters, from the first on
  fit_inside(ob, container, margin=0, keep_ratio=True)   scale and move ob into an object's
      box, two corners or a size (x, y, z) around it
  along(ob, path, count=None, spacing=None, align=True, base=False, name=None)   copies of ob
      on the curve path: count, or one each spacing m; align: turned with it, up stays up;
      base: their bottoms on it (posts); Geometry Nodes, ob hidden; returns their holder
objects: objects, names or patterns ("Chair*"). scatter and ring run again replace their
copies.
## materials: colors and materials
  col(color)   linear (r, g, b) for bpy, from "#rrggbb", "#rgb", sRGB (r, g, b) 0-1 or "3200K"
  flat(name, color, strength=1)   material with one unlit color
  toon(name, base, shadow, split=0.35)   two flat colors, lit and shadow; needs a light
  pbr(name, color, roughness=0.5, metallic=0, emission=None, strength=1)   lit material
      (Principled BSDF); emission: it glows in that color
  gradient(name, stops, axis="Y")   unlit gradient across the object along axis; stops:
      [(position 0-1, color), ...]
  ink(ob, width=0.03)   dark outline around a mesh object; again: the new width
  cel(ob, color, shadow=None, outline=0.02, split=0.35)   cartoon look: toon() colors as its
      material, an ink() outline (0: none); shadow None: the color darker
  glass(name, color="#ffffff", roughness=0, ior=1.45)   clear or tinted, frosted by roughness
  metal(name, color="silver", roughness=0.25)   silver gold copper brass iron steel aluminium
      chrome, or a color
  plastic(name, color, roughness=0.35, coat=0)   coat: clear lacquer on top, 0 to 1
  fabric(name, color, roughness=1)   cloth: soft sheen, no shine
  skin(name, tone="#e0ac8a", roughness=0.45)   light under the surface, red at the edges
  material(name)   (material, node tree) with the tree emptied, to build your own nodes
A material made again with its name is rebuilt in place, its objects keep it. A helper's
mat takes a material, the name of one, or a color: "#c0392b" gets a pbr() of it.
## textures: image files and patterns into a material
  texture(mat_or_name, path, kind="color", projection="UV", scale=1.0)   image file into the
      material: kind color, roughness metal normal bump alpha (read as data); projection
      BOX needs no UV map; a name makes a white pbr() first; returns the material
  noise(mat, scale=5, detail=2, colors=("#ffffff", "#000000"), into="color")   cloudy noise:
      dirt, rock; into: color roughness metal bump alpha; colors may be numbers (0.2, 0.8)
  voronoi(mat, scale=5, colors=("#ffffff", "#000000"), into="color")   cells, first color in
      the middle of each
  checker(mat, scale=5, colors=("#ffffff", "#000000"), into="color")   checkerboard
  bricks(mat, scale=2.5, colors=("#a04a32", "#7c3a2a"), mortar="#c8c0b0", into="color")
      bricks in level rows on walls and floors; into="bump": sunk mortar
  stripes(mat, scale=5, colors=("#ffffff", "#000000"), into="color", axis="Z")   bands of the
      colors along axis (X Y Z, "XY", or (x, y, z))
  texture_set(mat, files, projection="UV", scale=1.0)   a downloaded set of maps: a folder,
      or the start of the names ("tex/Wood049_2K"); each map by its name (color diff,
      roughness, metalness, normal, height disp, opacity); returns {kind: path}
Patterns sit on the object (they move with it, no UV map needed); scale: per unit of the mesh.
A texture again into the same input replaces the one before.
## surfaces: wood, marble, rust, decals, baked textures, palettes
  wood(mat, scale=3, colors=("#c8996b", "#8a5a35"), distortion=4, into="color")   growth
      rings along the X of the mesh, scale per unit
  marble(mat, scale=1, colors=("#f2efe9", "#4e4943"), veins=0.5, into="color")   stone with
      veins of the second color; veins 0 thin to 1 wide
  rust(mat, amount=0.5, color="#8b4a2b", scale=3)   rust patches over what the material is,
      rough there; amount 0 to 1, 0 takes it away
  decal(target, image, at, size=0.5, name="Decal")   a picture stuck on the surface of target
      nearest the point at, upright, its alpha see-through; a child of target
  bake_textures(ob, folder="out/textures", size=1024, kinds=("color", "roughness",
      "normal"))   its materials into PNG files (Cycles; a UV map made if none) and the
      material "Name baked" of them, for export; returns {kind: path}
  palette(name="warm", n=5, harmony="analogous")   n colors that go together, "#rrggbb":
      warm cool pastel earth neon ocean forest sunset gray, or around a color "#rrggbb" by
      harmony analogous complementary triadic split shades
Patterns as in help textures: mat is a material, an object's or a name; again replaces.
## nodes: node trees written as text
  nodes(target, text, clear=True)   a node tree from lines  name = Type(input=value, ...);
      target: a material (or its name), a world, an object's material, a node group;
      clear: emptied first; returns {name: node}
  geonodes(ob, text, name="Nodes")   a Geometry Nodes modifier from text as nodes() reads it:
      i = Input() is ob, Output(...) what it becomes; an object input takes a name
  nodes_text(target)   a node tree as the text nodes() builds again (an object: its Geometry
      Nodes, else its material): read it, change it, build it
Type: a short name (Noise Principled ColorRamp Mix Math Bump Image Coords Output) or the
bl_idname. Inputs by name, spaces as _ (Base_Color=), or in order. A value is a number,
(x, y, z), "#rrggbb" or "3200K", "text", or a node above: noise (its first output),
noise.Fac, noise[1]. Lowercase keywords are settings, set first: operation="multiply",
data_type="RGBA", image="file.png" (data=True: not a color). A node may be made inside
another's arguments: Output(Principled(Base_Color="#c00")). Errors name the line.
Example: n = Noise(Scale=4); r = ColorRamp(n.Fac, stops=[(0.4, "#222"), (0.6, "#ddd")])
         b = Principled(Base_Color=r, Roughness=0.5); Output(b)
## light: lights and the world
  light(kind, name, energy, loc=(0,0,0), rot=(0,0,0), color=None, target=None, **data)
      kind: SUN POINT SPOT AREA; target (x, y, z) or an object aims it; **data sets the
      light: size=, spot_size=, ...
  world(color, strength=1)   background color, it lights the scene too
  lights(style="studio", target=None, strength=1.0, ratio=None)   lights aimed at target
      (None: the subjects), as bright on a coin as on a house; style studio product outdoor
      night; ratio: key to fill, 2 soft, 8 low key
  light_link(light, objects, mode="only", shadows=False)   the light lights only these
      objects (mode "exclude": all but them); shadows: theirs only; objects None: all again
  hdri(name="studio", strength=1.0, rot=0, sun=None)   world lit by an HDRI Blender ships:
      city courtyard forest interior night studio sunrise sunset; or an image file; rot:
      degrees; sun: an azimuth or a sun light, the HDRI's sun turned there
  sky(elevation=35, rotation=0, strength=1.0)   physical daylight sky with its sun, shadows
      in Cycles and EEVEE; elevation over the horizon, rotation clockwise from +Y, degrees
  time_of_day(hour, latitude=48.0, day=172, north=0.0, strength=1.0)   sky() with the sun
      of that hour and day of the year; dark blue at night; returns (elevation, rotation)
  fog(distance=50.0, color="#dde3ea", height=None)   what is that far fades to 5 %; height:
      a layer over the ground; None takes it away
  kelvin(k)   "#rrggbb" of light at k Kelvin: 1900 candle, 2700 bulb, 5500 sun, 10000 sky
## camera: cameras and what they see
  camera(loc, target, lens=35, ortho=None, name="Camera")   scene camera that looks at
      target (point or object); ortho: orthographic with that scale
  frame(objects=None, cam=None, margin=0.1, frames=None)   move the camera along its view
      until the objects (names too) just fit; None: all but big planes; frames="all": fit
      them at every frame, for what moves
  aim(ob, target)   turn a camera, light or object to look at a point or object
  focus(cam=None, target=None, fstop=2.8, blur=0.01)   depth of field, sharp at target
      (object or meters, None: the subjects); smaller fstop, more blur; None: off; "auto":
      what stands behind blurs by blur, a share of the picture's width
  lens_for(target=None, fill=0.6, cam=None)   set the focal length at which target (None:
      the subjects) fills that share of the picture, the camera not moved; returns it
  turntable(objects=None, turns=1, cam=None, height=0.3, lens=50)   the camera circles the
      objects over the frame range, even speed, a clean loop
  follow(ob, path, frames=None, turn=True)   ob moves along the curve path from start to end
      over frames (start, end); turn: faces where it goes
  cut(frame, cam)   cam is the scene camera from frame on
  critique [FILE] [--frame N] [--width W]   the composition by rules of thumb: size, placement,
      headroom, tilt, exposure, separation, room ahead, balance; "-" lines to fix, with the
      fix; no FILE: a render W wide (320)
## shots: camera moves, composition, exposure over time
  dolly(distance=2.0, frames=None, cam=None, ease=True)   the camera moves that far toward
      what it looks at (negative: away) over frames (start, end), the scene's by default
  orbit(degrees=90, frames=None, cam=None, target=None, ease=True)   around target (None:
      what it looks at) on a level circle, counterclockwise seen from above
  crane(height=3.0, frames=None, cam=None, ease=True)   up (negative: down), still aimed
  handheld(strength=1.0, cam=None, seed=0)   the camera in the hand: a slow sway on top of
      its motion; 3 walking, 0 takes it away
  compose(rule="thirds", target=None, at=None, cam=None)   turn the camera, horizon level,
      so the middle of target (None: the subjects) is on a point of thirds, golden, center;
      at: left right top bottom; returns (x, y) on the picture
  exposure(target=0.45, width=48, every=None)   set the view exposure so the picture's mean
      is about target, by small test renders; every=N: keyed every N frames, the
      brightness kept as the light changes; returns the stops
Moves go on top of the motion the camera has and add up; one aimed at a target stays aimed.
## animation: keyframes
  key(ob, frame, *paths, interp="LINEAR", **values)   set values and keyframe them:
      key(ob, 24, location=(0,0,2)); one axis: location_z=2; rot=, rot_z= in degrees;
      energy=, lens= of ob.data, strength=, color= of a material or world are found;
      other paths: key(ob, 24, "data.energy") keys as is, **{"data.energy": 5} sets;
      interp until the next key: BEZIER EASE_IN EASE_OUT CONSTANT ...
  keys(ob, path=None)   the frames ob has keys at: [1, 24]
  fcurves(ob, path=None)   its F-curves, Blender 5 channelbags too ("location", "data.energy")
  loop(ob, path=None, mode="REPEAT", offset=False)   the keys repeat for ever; MIRROR: there
      and back; offset: each round goes on from the last (a walk)
  shake(ob, strength=0.1, scale=8.0, path="location", seed=0)   random shake on top of the
      motion (handheld camera, rumble); strength in meters, degrees for rotation_euler
  retime(factor=None, frames=None, to=None, objects=None)   slower or faster: factor 2 takes
      twice as long; or frames=(1, 48), to=(1, 96); markers and the range follow
  layer(ob, name=None, blend="REPLACE")   its keys now on a layer of their own, new keys go
      on top: key only what changes there (location_z=), the rest comes from below
  track NAME [--start N] [--end N] [--step N] [--csv FILE]   where objects are frame by
      frame: x y z, the lowest point, speed per second; motion checked by numbers
## motion: ready-made motion of objects
  ease(ob, style="in-out", path=None)   how every key of ob (path: those) goes to the next:
      linear in out in-out smooth back bounce elastic constant
  bounce(ob, height=2.0, bounces=3, frames=None, squash=0.2)   falls from height onto where
      it is and bounces, each half as high, squashed as it lands; frames None: as fast as
      things fall, from the start; returns the frames it lands at
  pop(ob, frame=1, frames=8, overshoot=0.15, out=False)   grows from nothing to its size, a
      little past it first; out: shrinks away
  fade(ob, frame=1, frames=12, out=False)   fades in (out: away), its materials mixed with
      transparent by its color's alpha: others with them stay; not in Workbench
  walk_cycle(arm, frames=24, stride=0.5, lift=0.15, start=None)   a walk on the spot for an
      armature facing -Y, legs found by bone names (thigh shin .L .R), arms and hips too;
      looped; returns meters a second: key its location to go forward
  morph(ob, target, frame=1, frames=24)   ob takes the shape of target, a copy reshaped
  beats(file, fps=None)   (bpm, frames) of the beats of a sound file
  on_beat(ob, file, scale=1.15, frames=4)   ob pulses on each beat; video --audio FILE
  camera_shake(preset="handheld", strength=1.0, cam=None, frame=None, frames=None, seed=0)
      shakes at real frequencies: handheld walk run car quake hit (dies away)
Again: replaced. Most key only what they move: the rest stays yours to key.
## rigging: armatures, bones, weights, poses
  rig(ob, bones, name=None, weights="AUTO")   armature for the mesh ob: bones [(name, head,
      tail), (name, head, tail, parent), ...] in world coordinates; ob bound with AUTO
      weights (bone heat, else ENVELOPE), ENVELOPE or NONE; again: replaced
  pose(arm, bone, frame=None, rot=None, loc=None, scale=None)   pose a bone, rot in degrees
      around its own axes; with frame: keyed there
  ik(arm, bone, chain=2, pole=None)   bone (a shin, a forearm) and its parent bend to reach an
      empty "IK <bone>" at its tail: move or key it; pole: where the knee or elbow points
Vertices that bone heat misses go to their nearest bone. check: W volume-loss where skin
thins at a bent joint.
## characters: people, faces, motion capture
  figure(name="Figure", height=1.8, build=1.0, color="#d9a27a", loc=(0,0,0), face=True)
      a simple person facing -Y, rigged (hips spine chest neck head, thigh shin foot,
      upper_arm forearm hand .L .R), arms down; returns (mesh, armature)
  auto_rig(ob, name=None)   rig a person mesh in a T-pose facing -Y as figure() is rigged
  expression(fig, name="neutral", frame=None, amount=1.0)   neutral happy sad angry
      surprised blink on figure()'s face; keyed at frame
  lipsync(ob, file, shape="open", strength=1.0, start=None)   the mouth (figure()'s, or a
      shape key) opens with the loudness of speech in a sound file, shut in pauses
  retarget(source, target, names=None, frames=None, move=True)   the motion of one armature
      (load("x.bvh"), Mixamo FBX) onto another, bones matched by name (LeftUpLeg ~ thigh.L)
Both standing alike at rest (a T-pose); walk_cycle() and ik() work on all of them.
## physics: rigid bodies, cloth, soft bodies, breaking, baking
  rigid(ob, kind="ACTIVE", mass=1.0, shape="CONVEX_HULL", friction=0.5, bounce=0.1)   ob
      falls and collides (ACTIVE) or stays (PASSIVE); shape MESH BOX SPHERE too
  collider(ob, friction=0.5, bounce=0.0)   ob stays and stops what falls: rigid bodies and
      cloth
  cloth(ob, preset="cotton", pin=None, quality=5)   ob drapes over colliders; preset cotton
      silk leather rubber denim; pin: a vertex group that stays; needs a subdivided mesh
  soft(ob, stiffness=0.5, mass=1.0, damping=0.5, pin=None, quality=1.0)   ob wobbles and
      squashes on colliders, springs back: stiffness 0 jelly to 1 rubber; pin: a vertex group
      that holds its place
  shatter(ob, pieces=12, seed=0, when=None, glue=None, mass=1.0, physics=True)   ob broken
      into closed pieces that fall as rigid bodies, at once or from frame when; glue: they
      hold till a hit that strong (1 to 100); ob hidden; returns the pieces
  bake()   compute every simulation over the frames and keep it; run again after changes
  simulate [--detach] [--apply [ID]] [--force]   bake() as a command; --detach: in a second
      Blender, in the background (jobs, wait ID); --apply: load what it baked if the scene
      is as it was (--force: anyway, the changes are dropped)
Unbaked, a frame jumped to (look --frame, render --every) shows the start: bake() first.
Baked, check finds E sim-explodes (too fast, grown) and E fell-through (through a collider).
## effects: particles, smoke, fire, water, grass, hair
  emit(ob, count=200, frames=None, lifetime=48, speed=2.0, size=0.05, shape=None,
      gravity=True, bounce=(), seed=0)   particles from ob's surface, falling, bouncing off
      the objects of bounce; shown as shape (a small sphere); bake() for render --every
  smoke(name="Smoke", at=(0,0,0), size=1.0, color="#9a9a9a", density=1.0, rise=0.5,
      fire=False)   a rising column of smoke (fire: flames) of a volume: no simulation
  water(name="Water", size=20.0, waves=1.0, choppy=1.0, color="#1d4f6e", at=(0,0,0),
      speed=1.0)   a sea: Ocean waves, waves m high, moving; to the horizon: size=300
  grass(ob, height=0.15, density=300, color="#4d7a2b", seed=0, name="Grass")   blades on the
      faces of ob that face up, density a square meter, turned at random; Geometry Nodes;
      returns how many (at most 200000)
  hair(ob, length=0.1, count=2000, color="#3b2a1e", above=None, group=None, curl=0.0,
      clump=0.0, thickness=0.002, seed=0)   strands out of ob's surface, only above a height
      (m) or in a vertex group; curl, clump 0 to 1: twisted, in tufts; Cycles and EEVEE
## render: settings and output
  render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
      device="CPU", quality="final")   engine: AUTO (EEVEE on a real GPU, else Cycles),
      EEVEE, CYCLES (denoised) or WORKBENCH; device GPU: Cycles on the GPU or an error; sizes
      even (video); flat_colors: no tone mapping; quality draft: half size, 8 samples
  render DIR [--start --end --every N --missing --changed --draft --estimate --detach N --wait]
      frames DIR/0001.png ...; --start/--end N: from, to; --every N: every Nth; --missing:
      those without a file; --changed: those whose scene changed; --draft: half size, fewer
      samples; --estimate: the time; --detach N: in N more Blenders, --detach A,B: on these
      machines (ssh); over 80 s: the first frames here, the rest in the background (--wait: all)
  jobs [--cancel ID]   background renders: frames done, time left
  wait [ID] [--timeout 100]   until the jobs are done, at most so long; how far they are
  video DIR FILE [--fps N] [--quality Q] [--audio FILE]   cut the rendered frames into an
      H.264 video; Q lossless high medium low; FILE: a sound (wav, mp3) underneath
  still FILE [--frame N] [--transparent]   one frame at full size to deliver: .png .jpg .exr
      .webp .tif; --transparent: no background (png exr webp tif)
  film(transparent=None, motion_blur=None, time_limit=None, denoise=None)   picture settings,
      None leaves one as it is; time_limit: seconds a frame may take, Cycles (EEVEE 5.3+)
  use_gpu()   Cycles on the GPU if there is one, else the CPU; returns the kind
## compositing: effects on the rendered picture
  post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0)   effects in every frame, look
      and still: bloom glow round bright parts (1 is clear), vignette darker corners 0-1,
      grain 0-1, contrast -1 to 1, aberration color fringes 0-1; post(): none
## check: see the scene and find problems
  scene   short summary of the scene
  inspect NAME   facts about objects (* and ? work), defaults left out
  visible [--frame N]   how much of the picture each object covers, in %, and what is hidden
      behind others: numbers instead of a picture
  imgstats FILE   brightness, contrast, % white, % black, saturation of a picture
  diff A B [--out FILE]   what changed between two pictures: share, where, how much; --out: a
      picture with the change in red
  measure A B   how two objects stand: per axis gap or overlap, which is above, middles apart
  look FILE [--frame N] [--width 480] [--fast] [--crop NAME] [--views] [--shading MODE]   one
      frame as a small picture; --fast: Workbench in solid colors, the layout in a fraction
      of the time; --crop: only the part NAME fills, in detail; --views: camera | front,
      side | top, the camera a red cone; --shading: random xray matcap flat texture cavity
  pick X Y [--frame N] [--width 480]   what is at pixel X Y of a look picture that wide:
      object, point, distance, which way it faces, material
  preview FILE [--count 8] [--columns 4] [--width 240]   frames of the animation in one
      picture, fast like look --fast, nothing rendered
  sheet DIR FILE [--count 8] [--columns 4] [--width 320] [--shots]   rendered frames in one
      picture; --shots: first, middle, last of each shot
  check [DIR] [--video FILE] [--frames N]   quality gate: the scene, rendered frames and their
      video; prints only problems, E must be fixed, W is a hint; --frames: how many there are
## assets: import, export, deliver
  load(path, size=None, ground=True, at=(0,0,0), name=None)   a model file in: obj stl ply fbx
      glb gltf usd usdz abc, bvh (motion), or a .blend's objects; under an empty, the largest
      side size, its middle over at, standing on the ground; returns the empty
  import FILE [--size S] [--at X,Y,Z] [--name N] [--no-ground]   load() as a command, one
      line on what came in
  export FILE [--objects PATTERN] [--no-modifiers]   objects to obj stl ply fbx glb gltf usd
      usdz abc, modifiers applied; read back and compared, one line
  deliver FILE   save a .blend with every image, font and sound packed in: it opens anywhere
  append(path, kind=None, names=None)   materials node_groups worlds objects collections
      actions images meshes texts of a .blend copied in; a name that exists is replaced; no
      kind: prints what the file has
  from_svg(path, depth=0.05, size=1, mat=None, name=None, mesh=False, loc=(0,0,0),
      rot=(90,0,0))   a logo: the filled shapes of an SVG, size across, standing like text();
      its colors as materials "SVG #rrggbb" unless mat; mesh: a mesh object
## recipes: code and scene files to start from
  build FILE [--add] [--code] [--to F] [--timeout S] [--plan]   a new scene (--add: into this
      one) from YAML or JSON: frames fps render world hdri sky materials objects camera steps
      shots frame post bake accept, in that order with the helpers; materials {Red: "#c0392b"};
      objects [{add: cube, name: Box, mat: Red, loc: [0, 0, 1], rigid: {mass: 2}, key: [{frame:
      1, ...}]}]; steps [{turntable: [Box], height: 0.3}]; --code, --to: the code it ran, to go
      on from; --plan: a dry run
  build_scene(spec)   build as a helper: spec a dict as in the file; returns the code it ran
  recipe [NAME] [--to FILE]   tested code to start a common scene from: turntable drop wave
      night product title cloth fence chain lamps path; brief: a scene file with shots and
      criteria to fill in; prints it and the commands after it; --to: writes it
  init [DIR] [--force]   a folder for an agent (.): client.py, CLAUDE.md, .claude/settings.json;
      also as blender-ai-first init after pip install blender-ai-first[bpy]
## script: a script into a scene: shot list, criteria, storyboard
  shot(name, start, end, subject=None, framing="medium", side="front", move="static",
      focus=None, transition="cut", lens=50)   a camera "Shot <name>" cut to at start:
      framing wide full medium close extreme (or a share); side front back left right
      three-quarter high low above; move static push pull orbit crane handheld follow
  shot_list(entries)   shots one after the other: [{name, for: "2 s", subject, framing,
      from, move, focus, transition}]; the range ends with the last
  accept(*lines, clear=False)   criteria kept in the scene, tested by every check: NAME
      visible hidden moves still; NAME fills 10%+; NAME left of NAME; length 5 s; shots 3;
      no E, no W, no CODE; WHEN after them: in shot 2, at 24, 1-48, start, end
  criteria [LINE ...] [--clear]   accept() as a command; no LINE: the criteria there are
  shotlist   the shot list of the scene: frames, camera, lens, what it shows most, the move
  storyboard FILE [--width 240] [--columns 4]   the middle of each shot, fast, in a picture
A script: recipe brief --to brief.yaml (the scene, shots:, accept:), then build --plan, build,
storyboard, check (an unmet criterion is E accept), render --draft, sheet --shots, render.
## recovery: go back, stopped steps, crashes
  checkpoint [NAME]   keep the scene as it is now; no NAME: list them
  restore NAME   back to a checkpoint, your variables follow; old:NAME: of a crashed Blender
  reset   forget your variables, keep bpy and the helpers
  gc   remove data nothing uses (meshes, images ... of deleted objects): memory comes back
  history [N] [--save FILE]   your last N steps that worked; FILE: all, for replay
  replay FILE [--from N] [--timeout S]   run its steps again ("# step" lines), stops at one
      that fails; --timeout: for each step (100)
  progress(done, total=None, what="")   in a loop of a long step: you see "37/100 what"
      while it runs and in the message when it is stopped
  undo [N]   take back your last N run steps that changed the scene (1), queries are passed
      over; your variables follow, it names those whose data is gone; not past a file load
A step stopped by its timeout leaves the scene as far as the code got (run --atomic: as it
was before). A command your tool killed stops its step; the next one says so. render DIR
--missing goes on with a render.
After a crash, start names the checkpoints left. Crashes on render, or EEVEE very slow: doctor.
## blender: start, stop, several, crashes, this machine
  start [--blender PATH] [--no-gpu] [--watch] [--sandbox]   a headless Blender, unless one
      runs; its state; --no-gpu: Cycles in place of EEVEE, Workbench; --watch: restarted
      after a crash or when stuck, with its newest checkpoint; --sandbox: your code may not
      start programs, use the network or ctypes
  stop   quit Blender, only when the user asks
  ping   state of Blender: version, open file, pid, rss_mb (memory), up_s
  restart   a fresh Blender with the newest checkpoint (auto: every 10 steps that change)
A step past half the memory Blender may use says so once: gc, or save and restart.
  doctor [--blender PATH] [--fix]   what this machine can do, with or without a Blender:
      version, what your code meets in it, helpers, FFmpeg, GPU, Cycles devices, disk; E, W say
      what to change; --fix repairs the session folder and keeps a Blender whose drawing
      crashes from drawing
Where Blender cannot draw (no GPU context, start --no-gpu, doctor --fix), Cycles on the CPU
renders in place of EEVEE and Workbench: look, visible, render work, a line on stderr says so.
"""

import contextlib
import math
import os
import random
import re

import bpy
from mathutils import Matrix, Quaternion, Vector


def col(color):
    """sRGB color to linear RGB: "#rrggbb", "#rgb" (# may be left out), (r, g, b) from 0 to 1, or
    a color temperature: 3200 or "3200K" (Kelvin, kelvin())."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    k = _kelvin_of(color)
    if k is not None:
        return _kelvin_linear(k)
    if isinstance(color, str):
        match = re.fullmatch(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", color.strip())
        if not match:
            raise ValueError("bad color {!r}, use '#rrggbb' or '3200K'".format(color))
        text = match.group(1)
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        return tuple(lin(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    try:
        rgb = [float(c) for c in color][:3]
    except (TypeError, ValueError):
        rgb = []
    # Colors from 0 to 255 are a common slip, they would all come out white.
    if len(rgb) != 3 or not all(0.0 <= c <= 1.0 for c in rgb):
        raise ValueError("bad color {!r}, use (r, g, b) from 0 to 1, '#rrggbb' or a temperature "
                         "in Kelvin, 1000 to 40000".format(color))
    return tuple(lin(c) for c in rgb)


def _nodes(owner):
    """The node tree of a material or world. Blender 5 always uses it and warns about use_nodes."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        owner.use_nodes = True
    return owner.node_tree


def material(name):
    """A material with an empty node tree. The material of that name is reused if there is one:
    the objects that have it keep it, and a step that runs again makes no Name.001."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    tree = _nodes(mat)
    tree.nodes.clear()
    return mat, tree


def toon(name, base, shadow, split=0.35):
    """Two flat colors: lit and shadow. Diffuse light is turned into a hard step. EEVEE only
    (Shader to RGB): a scene whose engine AUTO set to Cycles moves to EEVEE."""
    scene = bpy.context.scene
    if scene.render.engine == 'CYCLES' and scene.get("aif_engine_auto"):
        _engine(scene, "EEVEE", scene.eevee.taa_render_samples)
        scene["aif_engine_auto"] = True
        print("toon(): the scene renders with EEVEE now, Cycles has no toon shading")
    mat, tree = material(name)
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*col(shadow), 1)
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (*col(base), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    tree.links.new(to_rgb.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    mat.diffuse_color = (*col(base), 1)
    return mat


def flat(name, color, strength=1.0):
    mat, tree = material(name)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    emission.inputs["Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    return mat


def gradient(name, stops, axis="Y"):
    """Unlit gradient along one axis of the object, stops are (position 0 to 1, color)."""
    mat, tree = material(name)
    coords = tree.nodes.new("ShaderNodeTexCoord")
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    # By position only: two stops at one place would compare their colors, "#fff" with a tuple.
    stops = sorted(stops, key=lambda stop: stop[0])
    axis = axis.upper()
    elements = ramp.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (*col(color), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(coords.outputs["Generated"], split.inputs[0])
    tree.links.new(split.outputs[axis], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(stops[len(stops) // 2][1]), 1)
    return mat


def pbr(name, color, roughness=0.5, metallic=0.0, emission=None, strength=1.0):
    """A lit material (Principled BSDF), optionally glowing in the color `emission`."""
    mat, tree = material(name)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col(color), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*col(emission), 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bsdf.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    mat.roughness = roughness
    mat.metallic = metallic
    return mat


def _radians(angles):
    return tuple(math.radians(a) for a in angles)


def _ink_material(color):
    """The material of ink hulls: the color where a face of the hull looks at the camera,
    nothing where it looks away. EEVEE and Workbench cull those faces; Cycles does not cull,
    the shader makes them transparent there (without it an inked object is a dark blot)."""
    mat, tree = material("Ink")
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    geometry.name = "Backfacing"
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    mix = tree.nodes.new("ShaderNodeMixShader")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(geometry.outputs["Backfacing"], mix.inputs[0])
    tree.links.new(emission.outputs[0], mix.inputs[1])
    tree.links.new(clear.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    mat.use_backface_culling = True
    # For shadows too. Otherwise the hull shades the object it surrounds, and the object shows
    # nothing but its shadow color.
    mat.use_backface_culling_shadow = True
    return mat


def ink(ob, width=0.03):
    """Ink outline: a second, slightly larger hull that is only visible from the inside. An
    outline the object has already gets the new width, a second one would only cost time."""
    mat = bpy.data.materials.get("Ink")
    if mat is None or "Backfacing" not in [n.name for n in _nodes(mat).nodes]:
        mat = _ink_material("#1c1626")
    materials = ob.data.materials
    if mat.name not in [m.name for m in materials if m]:
        materials.append(mat)
    mod = ob.modifiers.get("Ink") or ob.modifiers.new("Ink", 'SOLIDIFY')
    mod.thickness = width
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = [m.name if m else "" for m in materials].index(mat.name)
    ob.visible_shadow = True
    return ob


def _remove(objects):
    """Remove the objects, then their data (mesh, curve, light, camera) that no object uses now."""
    data = list(dict.fromkeys(ob.data for ob in objects if ob.data is not None))
    # In one go: one by one, every removal looks through the whole file (1 s for 2000).
    bpy.data.batch_remove(objects)
    bpy.data.batch_remove([d for d in data if d.users == 0])


def _replace(name, ob):
    """Give the new object `ob` the name. An object that has the name already is removed, and
    what pointed to it (a child, a constraint, the scene camera) points to `ob` instead."""
    old = bpy.data.objects.get(name)
    if old is not None and old != ob:
        # `ob` takes the place of the old object in its collections, not a second one there.
        homes = list(ob.users_collection)
        for collection in homes:
            collection.objects.unlink(ob)
        old.user_remap(ob)
        if not ob.users_collection:
            for collection in homes:
                collection.objects.link(ob)
        _remove([old])
    ob.name = name
    _name_data(ob)
    return ob


def _name_data(ob):
    """Name the data after the object, unless other objects share it."""
    if ob.data is not None and ob.data.users == 1:
        ob.data.name = ob.name


def _smooth(mesh, smooth):
    """True: smooth faces, False: flat ones, a number: smooth, but edges between faces at a
    larger angle (degrees) stay sharp, like the rims of a cylinder."""
    if smooth is False or smooth is None:
        mesh.shade_flat()
        return
    mesh.shade_smooth()
    if smooth is True:
        return
    if hasattr(mesh, "set_sharp_from_angle"):
        mesh.set_sharp_from_angle(angle=math.radians(smooth))
    else:
        # Blender 4.0 and older.
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(smooth)


def _object_mode():
    """Leave edit (or another) mode, which code of the agent can leave on. The add operators
    would else put a new mesh into the edited object, and the others refuse to run."""
    if bpy.context.mode != 'OBJECT' and bpy.context.object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')


def _aim_point(target):
    """(x, y, z) of a point, or where an object is in the world."""
    if isinstance(target, bpy.types.Object):
        bpy.context.view_layer.update()
        return target.matrix_world.translation.copy()
    return Vector(target)


def _mat(mat):
    """The material mat stands for: a material, None, the name of one, or a color ("#c0392b",
    (r, g, b)) that gets a lit material of that color. Else one line on what works."""
    if mat is None or isinstance(mat, bpy.types.Material):
        return mat
    if isinstance(mat, str) and bpy.data.materials.get(mat) is not None:
        return bpy.data.materials[mat]
    try:
        col(mat)
    except (ValueError, TypeError):
        raise TypeError("mat {!r} is no material: give pbr(\"Name\", \"#rrggbb\"), flat(...), "
                        "the name of a material there is, or a color".format(mat)) from None
    return pbr(mat if isinstance(mat, str) else "Color " + " ".join(
        "{:.3g}".format(c) for c in mat), mat)


def finish(mat, smooth=True, name=None):
    """Give the object that an operator just added its material and name."""
    ob = bpy.context.active_object
    mat = _mat(mat)
    if mat is not None:
        ob.data.materials.append(mat)
    _smooth(ob.data, smooth)
    if name:
        _replace(name, ob)
    return ob


# Kind: mesh operator, smooth by default (an angle: edges sharper than that stay sharp).
_ADD = {
    "plane": ("primitive_plane_add", False),
    "cube": ("primitive_cube_add", False),
    "circle": ("primitive_circle_add", False),
    "sphere": ("primitive_uv_sphere_add", True),
    "ico": ("primitive_ico_sphere_add", True),
    "cylinder": ("primitive_cylinder_add", 30),
    "cone": ("primitive_cone_add", 30),
    "torus": ("primitive_torus_add", True),
    "monkey": ("primitive_monkey_add", True),
    "grid": ("primitive_grid_add", False),
}


def add(kind, mat, name=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, smooth=None,
        ink_width=None, shadow=None, **op):
    if kind not in _ADD:
        raise ValueError("no kind {!r}, kinds: {:s}".format(kind, " ".join(_ADD)))
    operator, smooth_default = _ADD[kind]
    # Before the operator: a wrong mat leaves no object behind.
    mat = _mat(mat)
    _object_mode()
    getattr(bpy.ops.mesh, operator)(location=loc, rotation=_radians(rot), **op)
    ob = finish(mat, smooth_default if smooth is None else smooth, name)
    if isinstance(scale, (int, float)):
        scale = (scale, scale, scale)
    if scale is not None:
        ob.scale = scale
    if ink_width:
        ink(ob, ink_width)
    if shadow is not None:
        ob.visible_shadow = shadow
    return ob


def text(body, mat, name=None, loc=(0, 0, 0), rot=(90, 0, 0), size=1.0, extrude=0.05,
         align="CENTER", bevel=0.0, font=None, mesh=False):
    """3D text. Standing up by default, so that a camera on the -Y side can read it. bevel:
    rounded edges that deep; font: a .ttf or .otf file; mesh: a mesh object instead of a text
    object, for modifiers, booleans and bmesh (the letters can no longer be edited)."""
    mat = _mat(mat)
    if font is not None and not os.path.isfile(font):
        raise ValueError("text: no font file {:s} (.ttf, .otf)".format(os.path.abspath(font)))
    data = bpy.data.curves.new(name or "Text", 'FONT')
    data.body = body
    data.size = size
    data.extrude = extrude
    data.bevel_depth = bevel
    data.bevel_resolution = 2 if bevel else 0
    data.align_x = align.upper()
    data.align_y = 'CENTER'
    if font is not None:
        data.font = bpy.data.fonts.load(os.path.abspath(font), check_existing=True)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name or "Text", data)
    bpy.context.collection.objects.link(ob)
    if name:
        _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return _as_mesh(ob) if mesh else ob


def _as_mesh(ob):
    """A mesh object in place of a curve or text object: its shape as it shows, the same name,
    place and materials; the old object and its data go."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    data = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph),
                                           preserve_all_data_layers=True, depsgraph=depsgraph)
    new = bpy.data.objects.new(ob.name, data)
    for collection in ob.users_collection:
        collection.objects.link(new)
    new.matrix_world = ob.matrix_world.copy()
    name = ob.name
    _remove([ob])
    new.name = name
    _name_data(new)
    return new


def _strips(editor):
    """The strips of a sequence editor: `strips` since Blender 4.4, `sequences` before."""
    return editor.strips if hasattr(editor, "strips") else editor.sequences


def _fcurves(data):
    """The F-curves of the action of an ID. Blender 4.4 and newer keep them per slot."""
    anim = data.animation_data
    if not anim or not anim.action:
        return ()
    if not hasattr(anim, "action_slot"):
        return anim.action.fcurves
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
    return bag.fcurves if bag else ()


def _socket(tree, name):
    """The open input `name` of the shader of a material or world: "strength" is the Strength
    of an Emission or the Emission Strength of a Principled BSDF, "color" its (Base) Color."""
    label = name.replace("_", " ").lower()
    for node in tree.nodes:
        if node.type in {'EMISSION', 'BSDF_PRINCIPLED', 'BACKGROUND'}:
            for socket in node.inputs:
                if not socket.is_linked and socket.name.lower() in (
                        label, "base " + label, "emission " + label):
                    return socket
    return None


def _property(owner, name):
    """(owner, name) of what key() sets: an input of a material or world, a property of the
    data of an object (energy of a light, lens of a camera), or else of the owner itself."""
    tree = getattr(owner, "node_tree", None)
    if tree is not None and isinstance(owner, (bpy.types.Material, bpy.types.World)):
        socket = _socket(tree, name)
        if socket is not None:
            return socket, "default_value"
    data = owner.data if isinstance(owner, bpy.types.Object) else None
    if data is not None and name in data.bl_rna.properties:
        return data, name
    return owner, name


def _split_path(path):
    """'modifiers["A.1"].width' -> ('modifiers["A.1"]', 'width'): at the last dot outside []."""
    depth = 0
    for i in range(len(path) - 1, -1, -1):
        depth += {"]": 1, "[": -1}.get(path[i], 0)
        if path[i] == "." and depth == 0:
            return path[:i], path[i + 1:]
    return "", path


# Names of add() that key() takes too, and whether the values are degrees.
_KEY_ALIASES = {"loc": ("location", False), "rot": ("rotation_euler", True)}


def _key_target(ob, path):
    """(owner, name, index, degrees) of a path of key(): "location", "data.energy",
    "location[2]", "location_z" or ("location", 2). Index -1 is the whole array."""
    index = -1
    if isinstance(path, tuple):
        path, index = path
    match = re.fullmatch(r"(.+)\[(\d+)\]", path) or re.fullmatch(r"(.+)\.([xyzw])", path)
    if match:
        path, number = match.groups()
        index = int(number) if number.isdigit() else "xyzw".index(number)
    head, name = _split_path(path)
    # Blender reads names in double quotes only: modifiers['Bevel'] -> modifiers["Bevel"].
    head = re.sub(r"\['([^'\]]*)'\]", r'["\1"]', head)
    owner = ob
    if head:
        try:
            owner = ob.path_resolve(head)
        except ValueError:
            raise ValueError("no {!r} in {:s}".format(head, ob.name)) from None

    def resolve(name):
        name, degrees = _KEY_ALIASES.get(name, (name, False))
        return (*_property(owner, name), degrees)
    found = resolve(name)
    # One axis: location_z, rot_x, scale_y; unless that is the name of a property (shift_x).
    axis = re.fullmatch(r"(\w+)_([xyzw])", name)
    if index < 0 and axis and not hasattr(found[0], found[1]):
        index = "xyzw".index(axis.group(2))
        found = resolve(axis.group(1))
    return found[0], found[1], index, found[2]


# Easing of the interpolation, for the names that are not one of Blender.
_EASE = {"EASE_IN": ("SINE", 'EASE_IN'), "EASE_OUT": ("SINE", 'EASE_OUT')}


def _interpolate(owner, name, index, frame, interp):
    """Set the interpolation of the keys at that frame, from them to the next key."""
    kind, easing = _EASE.get(interp, (interp, 'AUTO'))
    path = owner.path_from_id(name)
    for curve in _fcurves(owner.id_data):
        if curve.data_path != path or index >= 0 and curve.array_index != index:
            continue
        # Keys are sorted by frame and mostly made in order: from the end it is a short way.
        for point in reversed(curve.keyframe_points):
            if point.co.x < frame - 0.01:
                break
            if point.co.x < frame + 0.01:
                point.interpolation = kind
                point.easing = easing


def key(ob, frame, *paths, interp="LINEAR", **values):
    """Keyframe the given paths as they are, and the given values after setting them.

    Blender 5 gives keys made from Python a Bezier curve, whatever the preferences say, so the
    interpolation is always set here."""
    interp = (interp or "LINEAR").upper()
    kinds = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items.keys()
    if interp not in kinds and interp not in _EASE:
        raise ValueError("no interp {!r}, use LINEAR, BEZIER, EASE_IN, EASE_OUT, CONSTANT, "
                         "BOUNCE ...".format(interp))
    targets = [_key_target(ob, path)[:3] for path in paths]
    for path, value in values.items():
        owner, name, index, degrees = _key_target(ob, path)
        if degrees:
            value = math.radians(value) if index >= 0 else _radians(value)
        current = getattr(owner, name)
        if isinstance(value, str) and not isinstance(current, str) and index < 0:
            # A color, for a property of 3 values (light) or 4 (node input).
            value = (*col(value), 1.0)[:len(current)]
        if index >= 0:
            current[index] = value
        else:
            setattr(owner, name, value)
        targets.append((owner, name, index))
    for owner, name, index in targets:
        owner.keyframe_insert(name, index=index, frame=frame)
        _interpolate(owner, name, index, frame, interp)
    return ob


def light(kind, name, energy, loc=(0, 0, 0), rot=(0, 0, 0), color=None, target=None, **data):
    _object_mode()
    bpy.ops.object.light_add(type=kind.upper(), location=loc, rotation=_radians(rot))
    ob = _replace(name, bpy.context.active_object)
    ob.data.energy = energy
    if color is not None:
        ob.data.color = col(color)
    if target is not None:
        # A light shines along its -Z axis.
        direction = _aim_point(target) - Vector(loc)
        ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    for path, value in data.items():
        setattr(ob.data, path, value)
    return ob


def world(color, strength=1.0):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    background = next((n for n in tree.nodes if n.type == 'BACKGROUND'), None)
    if background is None:
        # A tree the agent emptied or built without one: a background at the world output.
        background = tree.nodes.new("ShaderNodeBackground")
        out = next((n for n in tree.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output),
                   None) or tree.nodes.new("ShaderNodeOutputWorld")
        tree.links.new(background.outputs[0], out.inputs["Surface"])
    background.inputs["Color"].default_value = (*col(color), 1)
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast).
    scene.world.color = col(color)


# Data that is removed with the objects once nothing uses it. Materials before images, which
# they use.
_UNUSED = ("meshes", "curves", "cameras", "lights", "materials", "node_groups", "textures",
           "images", "actions")


def _purge():
    """Remove the data that nothing uses, so that names start clean. Removing a material can
    leave its image unused, so again a few times. Before Blender 4.3 the file holds the brushes,
    whose grease pencil brushes keep materials ("Dots Stroke"): they let go of them first."""
    for brush in getattr(bpy.data, "brushes", ()):
        settings = getattr(brush, "gpencil_settings", None)
        if settings is not None and getattr(settings, "material", None) is not None:
            settings.material = None
    for _round in range(8):
        unused = [d for kind in _UNUSED for d in getattr(bpy.data, kind) if d.users == 0]
        if not unused:
            return
        bpy.data.batch_remove(unused)


def _set_fps(render, fps):
    """A frame rate such as 24 or 29.97: Blender keeps it as fps / fps_base."""
    render.fps = max(1, round(fps))
    render.fps_base = render.fps / fps


def clear(frames=1, fps=24):
    _remove(list(bpy.data.objects))
    _purge()
    scene = bpy.context.scene
    scene.timeline_markers.clear()
    scene.frame_start = 1
    scene.frame_end = frames
    _set_fps(scene.render, fps)
    # Straight moves between keyframes unless the agent asks for something else, also for the
    # keyframe operators.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'


def camera(loc, target, lens=35, ortho=None, name="Camera"):
    # Before the old target goes, which may be the object given.
    point = _aim_point(target)
    _object_mode()
    aim = bpy.data.objects.new(name + " Target", None)
    bpy.context.collection.objects.link(aim)
    aim = _replace(name + " Target", aim)
    aim.location = point
    bpy.ops.object.camera_add(location=loc)
    cam = _replace(name, bpy.context.active_object)
    cam.data.lens = lens
    if ortho:
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = ortho
    track = cam.constraints.new('TRACK_TO')
    track.target = aim
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


def cut(frame, cam):
    """From `frame` on the scene is seen through `cam`: a marker bound to the camera. Before the
    first cut the camera of the first cut is used."""
    markers = bpy.context.scene.timeline_markers
    marker = next((m for m in markers if m.frame == frame), None) or markers.new(
        cam.name, frame=frame)
    marker.name = cam.name
    marker.camera = cam
    return marker


def delete(pattern):
    """Remove the objects whose names match the pattern (* ? [ ] work), or the objects given,
    and their data that no object uses now. Returns how many objects were removed."""
    import fnmatch
    objects = []
    # A list may hold names and patterns too.
    for item in [pattern] if isinstance(pattern, (str, bpy.types.Object)) else pattern:
        if isinstance(item, str):
            objects += [ob for ob in bpy.data.objects if fnmatch.fnmatchcase(ob.name, item)]
        else:
            objects.append(item)
    objects = list(dict.fromkeys(objects))
    _remove(objects)
    return len(objects)


def parent(child, parent):
    """Parent the child, or unparent it with None. It stays where it is in the world."""
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent
    # So the location of the child keeps the numbers it has in the world.
    child.matrix_parent_inverse = parent.matrix_world.inverted() if parent else Matrix()
    child.matrix_world = world
    return child


def _copies(ob, count):
    """[ob] and count - 1 linked copies of it in its collections. Copies that were made of ob
    before are removed first, so that a step that runs again does not double them."""
    _remove([o for o in bpy.data.objects if o.get("aif_copy_of") == ob.name and o != ob])
    # The name of the data may have been taken by the data of the old copies.
    _name_data(ob)
    copies = [ob]
    for i in range(1, count):
        copy = ob.copy()
        copy["aif_copy_of"] = ob.name
        for collection in ob.users_collection:
            collection.objects.link(copy)
        copies.append(copy)
    return copies


def scatter(ob, count, area=None, seed=0, scale=(0.8, 1.2), rot_z=True, z=None, on=None,
            spacing=None, align=False):
    """ob and count - 1 linked copies at random places, the same places for the same seed.
    Without on: in area (x from, x to, y from, y to; -5 to 5 by default) at the height z (that
    of ob). on: an object whose surface they stand on, base down (area limits them in x and
    y); spacing: meters at least between them; align: upright along the surface, else up.
    Past SCATTER_COPIES on a surface no copies are made: Geometry Nodes on the surface show
    ob that often (about count; ob is hidden) and the modifier is returned. ob keeps its own
    size and turn, so that running the step again changes nothing."""
    import warnings
    ob = _object_of(ob)
    if not isinstance(count, int) or count < 1:
        raise ValueError("scatter: count is a whole number of 1 or more, not {!r}".format(count))
    if spacing is not None and spacing <= 0:
        raise ValueError("scatter: spacing is meters over 0, not {!r}".format(spacing))
    rng = random.Random(seed)
    surface = None
    if on is not None:
        surface = _object_of(on, "surface")
        if surface == ob:
            raise ValueError("scatter: ob can not stand on itself")
        if surface.type != 'MESH':
            raise ValueError("scatter: on is a mesh to stand on, {:s} is a {:s}".format(
                surface.name, surface.type))
        if count > SCATTER_COPIES:
            return _scatter_nodes(ob, surface, count, seed, scale, rot_z, spacing, align)
    _scatter_nodes_off(ob)
    size, turn = ob.scale.copy(), ob.rotation_euler.z
    if surface is None:
        area = (-5, 5, -5, 5) if area is None else area
        height = ob.location.z if z is None else z
        places = [((rng.uniform(area[0], area[1]), rng.uniform(area[2], area[3]), height), None)
                  for _i in range(count)]
    else:
        places = _surface_points(surface, count, rng, spacing, area)
        if len(places) < count:
            warnings.warn("scatter: room for {:d} of {:d} on {:s} with spacing {:g}".format(
                len(places), count, surface.name, spacing), stacklevel=2)
    copies = _copies(ob, len(places))
    # The lowest point of ob below its origin: that goes onto the surface.
    bottom = min(corner[2] for corner in ob.bound_box)
    own = ob.rotation_euler.to_quaternion()
    for i, (item, (point, normal)) in enumerate(zip(copies, places)):
        factor, angle = rng.uniform(*scale), rng.uniform(0.0, 2.0 * math.pi)
        if i:
            item.scale = size * factor
        if normal is None:
            item.location = point
            if i and rot_z:
                item.rotation_euler.z = turn + angle
            continue
        up = normal if align and i else Vector((0.0, 0.0, 1.0))
        if i:
            twist = Quaternion((0.0, 0.0, 1.0), angle if rot_z else 0.0)
            item.rotation_euler = (Vector((0.0, 0.0, 1.0)).rotation_difference(up) @ twist @
                                   own).to_euler()
        item.location = Vector(point) - up * bottom * item.scale.z
    return copies


# More copies than this on a surface: Geometry Nodes instances instead (scatter).
SCATTER_COPIES = 300


def _surface_points(surface, count, rng, spacing, area):
    """[(point, normal)] in the world: random on the faces of the surface as it renders, as many
    on each face as its area gives; spacing apart (fewer when there is no room)."""
    import bisect as bisection
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = surface.evaluated_get(depsgraph)
    mesh = shown.to_mesh()
    try:
        matrix = shown.matrix_world.copy()
        mesh.calc_loop_triangles()
        corners = [matrix @ vert.co for vert in mesh.vertices]
        triangles, totals, total = [], [], 0.0
        for tri in mesh.loop_triangles:
            a, b, c = (corners[i] for i in tri.vertices)
            size = (b - a).cross(c - a).length / 2
            if size > 1e-12:
                total += size
                triangles.append((a, b, c))
                totals.append(total)
    finally:
        shown.to_mesh_clear()
    if not triangles:
        raise ValueError("scatter: {:s} has no faces to stand on".format(surface.name))
    cells, found = {}, []
    tries = 0
    while len(found) < count and tries < 30 * count + 100:
        tries += 1
        a, b, c = triangles[min(bisection.bisect_right(totals, rng.random() * total),
                                len(triangles) - 1)]
        u, v = rng.random(), rng.random()
        if u + v > 1.0:
            u, v = 1.0 - u, 1.0 - v
        point = a + (b - a) * u + (c - a) * v
        if area is not None and not (area[0] <= point.x <= area[1] and
                                     area[2] <= point.y <= area[3]):
            continue
        if spacing:
            key = tuple(int(math.floor(value / spacing)) for value in point)
            near = (cells.get((key[0] + i, key[1] + j, key[2] + k), ())
                    for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1))
            if any((point - other).length < spacing for group in near for other in group):
                continue
            cells.setdefault(key, []).append(point)
        normal = (b - a).cross(c - a).normalized()
        found.append((point, normal if normal.z >= 0 else -normal))
    return found


def _scatter_nodes_off(ob):
    """Remove the Geometry Nodes scatter of ob (from any surface), show ob again."""
    name = "Scatter " + ob.name
    for other in bpy.data.objects:
        mod = other.modifiers.get(name)
        if mod is not None and mod.type == 'NODES':
            other.modifiers.remove(mod)
    tree = bpy.data.node_groups.get(name)
    if tree is not None and tree.users == 0:
        bpy.data.node_groups.remove(tree)
    if ob.get("aif_scatter_hidden"):
        ob.hide_render = False
        ob.hide_viewport = False
        del ob["aif_scatter_hidden"]


def _scatter_nodes(ob, surface, count, seed, scale, rot_z, spacing, align):
    """scatter past SCATTER_COPIES: a node group on the surface that puts instances of ob on
    its faces. Returns the modifier."""
    _copies(ob, 1)
    _scatter_nodes_off(ob)
    name = "Scatter " + ob.name
    tree = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, 'GeometryNodeTree')
    tree.nodes.clear()
    tree.interface.clear()
    tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nodes, links = tree.nodes, tree.links
    bpy.context.view_layer.update()
    # The nodes work in the space of the surface: its scale divides sizes and spacing.
    stretch = surface.matrix_world.to_scale()
    local_area = sum(face.area for face in surface.data.polygons) or 1.0
    source, sink = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    spread = nodes.new("GeometryNodeDistributePointsOnFaces")
    spread.distribute_method = 'POISSON' if spacing else 'RANDOM'
    spread.inputs["Seed"].default_value = seed
    if spacing:
        spread.inputs["Distance Min"].default_value = spacing / (sum(stretch) / 3)
        # Poisson takes the points that are too close away: count or fewer.
        spread.inputs["Density Max"].default_value = count / local_area
    else:
        spread.inputs["Density"].default_value = count / local_area
    links.new(source.outputs[0], spread.inputs["Mesh"])
    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = 'ORIGINAL'
    info.inputs["Object"].default_value = ob
    info.inputs["As Instance"].default_value = True
    place = nodes.new("GeometryNodeInstanceOnPoints")
    links.new(spread.outputs["Points"], place.inputs["Points"])
    links.new(info.outputs["Geometry"], place.inputs["Instance"])
    factor = _random_float(nodes, scale[0], scale[1], seed + 1)
    sized = nodes.new("ShaderNodeVectorMath")
    sized.operation = 'SCALE'
    sized.inputs[0].default_value = Vector([s / t for s, t in zip(ob.scale, stretch)])
    links.new(factor, sized.inputs["Scale"])
    links.new(sized.outputs[0], place.inputs["Scale"])
    own = nodes.new("FunctionNodeEulerToRotation")
    own.inputs[0].default_value = ob.rotation_euler
    rotation = own.outputs[0]
    if rot_z:
        angle = _random_float(nodes, 0.0, 2.0 * math.pi, seed + 2)
        axis = nodes.new("ShaderNodeCombineXYZ")
        links.new(angle, axis.inputs["Z"])
        twist = nodes.new("FunctionNodeEulerToRotation")
        links.new(axis.outputs[0], twist.inputs[0])
        turned = nodes.new("FunctionNodeRotateRotation")
        turned.rotation_space = 'GLOBAL'
        links.new(rotation, turned.inputs["Rotation"])
        links.new(twist.outputs[0], turned.inputs["Rotate By"])
        rotation = turned.outputs[0]
    if align:
        upright = nodes.new("FunctionNodeRotateRotation")
        upright.rotation_space = 'GLOBAL'
        links.new(rotation, upright.inputs["Rotation"])
        links.new(spread.outputs["Rotation"], upright.inputs["Rotate By"])
        rotation = upright.outputs[0]
    links.new(rotation, place.inputs["Rotation"])
    # Base down: the lowest point of ob onto the surface, in the space of each instance.
    lift = nodes.new("GeometryNodeTranslateInstances")
    lift.inputs["Local Space"].default_value = True
    lift.inputs["Translation"].default_value = (0.0, 0.0, -min(c[2] for c in ob.bound_box))
    links.new(place.outputs[0], lift.inputs["Instances"])
    join_node = nodes.new("GeometryNodeJoinGeometry")
    links.new(lift.outputs[0], join_node.inputs[0])
    links.new(source.outputs[0], join_node.inputs[0])
    links.new(join_node.outputs[0], sink.inputs[0])
    mod = surface.modifiers.new(name, 'NODES')
    mod.node_group = tree
    # ob is what they show: not itself in the picture.
    ob.hide_render = True
    ob.hide_viewport = True
    ob["aif_scatter_hidden"] = True
    return mod


def _random_float(nodes, low, high, seed):
    """The output of a new Random Value node of numbers from low to high. Its sockets differ:
    one set for each type before Blender 5, those of the type only since."""
    node = nodes.new("FunctionNodeRandomValue")
    node.data_type = 'FLOAT'
    numbers = [socket for socket in node.inputs if socket.type == 'VALUE' and
               socket.name in ("Min", "Max")]
    numbers[0].default_value, numbers[1].default_value = low, high
    node.inputs["Seed"].default_value = seed
    return next(socket for socket in node.outputs if socket.type == 'VALUE')

def ring(ob, count, radius, center=(0, 0), face=True):
    """ob and count - 1 linked copies on a circle around center, at the height of ob unless
    center has a z. With face, each is turned by its angle on the circle (+X points out)."""
    turn = ob.rotation_euler.z
    height = center[2] if len(center) > 2 else ob.location.z
    copies = _copies(ob, count)
    for i, item in enumerate(copies):
        angle = 2.0 * math.pi * i / count
        item.location = (center[0] + radius * math.cos(angle),
                         center[1] + radius * math.sin(angle), height)
        if face:
            item.rotation_euler.z = turn + angle
    return copies


def _bounds(ob, depsgraph):
    """(low, high): the box in the world of ob as it renders, its children with it; the place
    of an object without a surface."""
    import numpy as np
    group = [item for item in [ob] + _descendants(ob)
             if item.type in _GEOMETRY_TYPES and not item.hide_render]
    if not group:
        point = ob.matrix_world.translation
        return point.copy(), point.copy()
    points = np.concatenate([_points_of(item, depsgraph) for item in group])
    return Vector(points.min(axis=0).tolist()), Vector(points.max(axis=0).tolist())


def _axes_of(axis, what):
    """[0, 1, 2] indices of "X", "XY", ... (one letter each)."""
    text = str(axis).upper()
    if not text or any(letter not in "XYZ" for letter in text) or len(set(text)) != len(text):
        raise ValueError("{:s}: axis is X, Y, Z or some of them (\"XY\"), not {!r}".format(
            what, axis))
    return ["XYZ".index(letter) for letter in text]


def _move_world(ob, delta):
    """Move ob by delta in the world, also when it has a parent."""
    ob.matrix_world = Matrix.Translation(delta) @ ob.matrix_world


def _arranged(objects, what):
    """The objects of a list (names, patterns as delete takes them), each once, without those
    whose parent is among them: they move with it."""
    import fnmatch
    found = []
    for item in [objects] if isinstance(objects, (str, bpy.types.Object)) else objects:
        if isinstance(item, str) and any(c in item for c in "*?["):
            found += sorted((ob for ob in bpy.data.objects if fnmatch.fnmatchcase(ob.name, item)),
                            key=lambda ob: ob.name)
        else:
            found.append(_object_of(item))
    found = list(dict.fromkeys(found))
    if not found:
        raise ValueError("{:s}: no objects".format(what))
    inside = set(found)
    return [ob for ob in found if not any(up in inside for up in _ancestors(ob))]


def _ancestors(ob):
    found, up = [], ob.parent
    while up is not None:
        found.append(up)
        up = up.parent
    return found


def align(objects, axis="X", to="min", target=None):
    """Line the objects up along axis (X, Y, Z or some: "XY") by their boxes in the world:
    to "min" (their low sides), "center" or "max". target: where (a number), an object (its
    side), None: where the first one is. Children move with their parent. Returns them."""
    obs = _arranged(objects, "align")
    sides = {"min": 0, "center": 1, "max": 2}
    if to not in sides:
        raise ValueError("align: to is \"min\", \"center\" or \"max\", not {!r}".format(to))
    axes = _axes_of(axis, "align")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def side(box, index):
        low, high = box
        return (low[index], (low[index] + high[index]) / 2, high[index])[sides[to]]

    boxes = [_bounds(ob, depsgraph) for ob in obs]
    if isinstance(target, (int, float)):
        goal = {index: float(target) for index in axes}
    else:
        box = boxes[0] if target is None else _bounds(_object_of(target, "target"), depsgraph)
        goal = {index: side(box, index) for index in axes}
    for ob, box in zip(obs, boxes):
        delta = Vector((0.0, 0.0, 0.0))
        for index in axes:
            delta[index] = goal[index] - side(box, index)
        _move_world(ob, delta)
    return obs


def distribute(objects, axis="X", gap=None):
    """Space the objects evenly along axis by their boxes in the world, in the order they are
    along it now. gap None: the first and the last stay, the gaps between the boxes are made
    equal; a gap in meters: the first stays, each next one starts gap after the one before.
    Returns them in that order."""
    obs = _arranged(objects, "distribute")
    index = _axes_of(axis, "distribute")
    if len(index) != 1:
        raise ValueError("distribute: one axis, X, Y or Z, not {!r}".format(axis))
    index = index[0]
    if len(obs) < 2:
        return obs
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    boxes = {ob: _bounds(ob, depsgraph) for ob in obs}
    obs.sort(key=lambda ob: (boxes[ob][0][index] + boxes[ob][1][index]) / 2)
    lengths = [boxes[ob][1][index] - boxes[ob][0][index] for ob in obs]
    start = boxes[obs[0]][0][index]
    if gap is None:
        span = boxes[obs[-1]][1][index] - start
        gap = (span - sum(lengths)) / (len(obs) - 1)
    at = start
    for ob, length in zip(obs, lengths):
        delta = Vector((0.0, 0.0, 0.0))
        delta[index] = at - boxes[ob][0][index]
        _move_world(ob, delta)
        at += length + gap
    return obs


def fit_inside(ob, container, margin=0.0, keep_ratio=True):
    """Scale and move ob so that its box in the world fills the container's, margin meters
    inside each side, centered in it. container: an object, two corners ((x, y, z), (x, y, z))
    or a size (x, y, z) around where ob is now. keep_ratio: one scale for all axes (it touches
    the container on the tightest one), False: each axis fills (an object not turned).
    Returns it."""
    ob = _object_of(ob)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    low, high = _bounds(ob, depsgraph)
    middle = (low + high) / 2
    if isinstance(container, (bpy.types.Object, str)):
        box_low, box_high = _bounds(_object_of(container, "container"), depsgraph)
    else:
        values = list(container)
        if len(values) == 2 and all(len(corner) == 3 for corner in values):
            corners = [Vector(corner) for corner in values]
            box_low = Vector([min(c[i] for c in corners) for i in range(3)])
            box_high = Vector([max(c[i] for c in corners) for i in range(3)])
        elif len(values) == 3 and all(isinstance(v, (int, float)) for v in values):
            half = Vector(values) / 2
            box_low, box_high = middle - half, middle + half
        else:
            raise ValueError("fit_inside: container is an object, two corners or a size "
                             "(x, y, z), not {!r}".format(container))
    room = (box_high - box_low) - Vector((2 * margin,) * 3)
    if min(room) <= 0:
        raise ValueError("fit_inside: the margin {:g} leaves no room in a container of {:s}"
                         .format(margin, ", ".join("{:.3g}".format(v) for v in box_high - box_low)))
    size = high - low
    factors = [room[i] / size[i] if size[i] > 1e-9 else None for i in range(3)]
    if all(factor is None for factor in factors):
        raise ValueError("fit_inside: {:s} has no size".format(ob.name))
    if keep_ratio:
        scale = Vector((min(factor for factor in factors if factor is not None),) * 3)
    else:
        turn = ob.matrix_world.to_3x3().normalized()
        if any(max(abs(value) for value in row) < 1 - 1e-4 for row in turn):
            raise ValueError("fit_inside: {:s} is turned, so keep_ratio=False would shear it: "
                             "apply(ob) first, or keep_ratio=True".format(ob.name))
        scale = Vector([factor if factor is not None else 1.0 for factor in factors])
    goal = (box_low + box_high) / 2
    ob.matrix_world = (Matrix.Translation(goal) @ Matrix.Diagonal(scale.to_4d()) @
                       Matrix.Translation(-middle) @ ob.matrix_world)
    return ob


def bisect(ob, point=(0, 0, 0), normal=(0, 0, 1), keep="below", fill=True, other=None):
    """Cut the mesh of ob at the plane through point (world) facing along normal. keep: the
    part "below" the plane (against the normal), "above" or "both" (the part above becomes a
    new object, named other or "Name above"). fill: closes the cut of a closed mesh. The mesh
    changes: run it once (a mesh other objects share gets its own). Returns ob, or both."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("bisect: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if keep not in ("below", "above", "both"):
        raise ValueError("bisect: keep is \"below\", \"above\" or \"both\", not {!r}".format(
            keep))
    normal = Vector(normal)
    if normal.length < 1e-9:
        raise ValueError("bisect: normal has no direction")
    normal.normalize()
    if keep == "both":
        name = other or ob.name + " above"
        twin = ob.copy()
        twin.data = ob.data.copy()
        for collection in ob.users_collection:
            collection.objects.link(twin)
        _replace(name, twin)
        bisect(ob, point, normal, "below", fill)
        bisect(twin, point, normal, "above", fill)
        return [ob, twin]
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    bpy.context.view_layer.update()
    matrix = ob.matrix_world
    inverse = matrix.inverted()
    local_point = inverse @ Vector(point)
    local_normal = (matrix.to_3x3().transposed() @ normal).normalized()
    _object_mode()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    closed = all(edge.is_manifold for edge in bm.edges)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    done = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=local_point,
                                  plane_no=local_normal, clear_outer=keep == "below",
                                  clear_inner=keep == "above")
    if fill and closed:
        edges = [item for item in done["geom_cut"] if isinstance(item, bmesh.types.BMEdge)
                 and item.is_valid and item.is_boundary]
        if edges:
            made = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=edges,
                                           normal=local_normal)
            # The cap looks out of the part that is kept: toward the side that went.
            out = local_normal if keep == "below" else -local_normal
            for face in made["geom"]:
                if isinstance(face, bmesh.types.BMFace):
                    face.smooth = False
                    face.normal_update()
                    if face.normal.dot(out) < 0:
                        face.normal_flip()
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def modifier(ob, kind, name=None, **settings):
    """Add a modifier and set its settings. The one of that name is set again instead, so that
    running a step again does not stack a second one."""
    kind = kind.upper().replace(" ", "_")
    kinds = bpy.types.Modifier.bl_rna.properties["type"].enum_items
    # The names Blender shows work too: "Subdivision Surface" is SUBSURF, "Geometry Nodes" NODES.
    shown = {item.name.upper().replace(" ", "_"): item.identifier for item in kinds}
    kind = kind if kind in kinds else shown.get(kind, kind)
    if kind not in kinds:
        import difflib
        close = difflib.get_close_matches(kind, list(dict.fromkeys([*kinds.keys(), *shown])), 3)
        raise ValueError("no modifier kind {!r}{:s}".format(
            kind, ", close: " + " ".join(close) if close else ""))
    name = name or kinds[kind].name
    mod = ob.modifiers.get(name)
    if mod is not None and mod.type != kind:
        ob.modifiers.remove(mod)
        mod = None
    mod = mod or ob.modifiers.new(name, kind)
    for path, value in settings.items():
        setattr(mod, path, value)
    return mod


_GEOMETRY_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}

def _has_surface(ob):
    if ob.hide_render or ob.type not in _GEOMETRY_TYPES or _volume_only(ob):
        return False
    return ob.type != 'MESH' or len(ob.data.polygons) > 0


def _subjects(scene, depsgraph):
    """What frame() fits by default: every object with a surface, except planes (a mesh whose
    box is under 1 % as thick as it is long) that are longer than every solid object, such as
    ground, sky and backdrop. A scene of planes only keeps them all."""
    sides = {ob: sorted(ob.evaluated_get(depsgraph).dimensions) for ob in scene.objects
             if _has_surface(ob)}
    flat = {ob for ob, s in sides.items() if ob.type == 'MESH' and s[0] < 0.01 * s[2]}
    solid = max((s[2] for ob, s in sides.items() if ob not in flat), default=None)
    if solid is None:
        return list(sides)
    return [ob for ob, s in sides.items() if ob not in flat or s[2] <= solid]


def _aim(cam):
    """The point a TRACK_TO or DAMPED_TRACK constraint keeps the camera looking at, or None."""
    for con in cam.constraints:
        if (con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute and
                con.influence > 0):
            return con.target.matrix_world.translation
    return None


def _frame_points(scene, objects, frames):
    """World corners of the boxes of the objects: at the current frame, or at the frames given
    ("all": the first, the last and 10 between), the frame put back after."""
    if frames is None:
        frames = [scene.frame_current]
    elif frames == "all":
        span = scene.frame_end - scene.frame_start
        frames = sorted({scene.frame_start + round(i * span / 11) for i in range(12)})
    now = scene.frame_current
    points = []
    try:
        for number in frames:
            if number != scene.frame_current:
                scene.frame_set(number)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            points += [ob.matrix_world @ Vector(corner)
                       for ob in (o.evaluated_get(depsgraph) for o in objects)
                       for corner in ob.bound_box]
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)
    return points


def frame(objects=None, cam=None, margin=0.1, frames=None):
    """Move the camera along its view until the boxes of the objects (at the current frame) just
    fit into the picture, with `margin` of its width and height free at each side. The camera
    keeps its direction: a tracking camera moves on the line to its target, and stops before
    it. An orthographic camera gets a new scale. frames "all" or [numbers]: the boxes at those
    frames, so something that moves stays in the picture all the way."""
    if not 0 <= margin < 0.5:
        raise ValueError("margin is a share of the picture, 0 to 0.5")
    scene = bpy.context.scene
    cam = cam or scene.camera
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)" if cam is None else
                           "{:s} is no camera".format(cam.name))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    # One object or names do too.
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    # The orientation that the constraints give, in view coordinates: the camera looks along -Z.
    view = cam.evaluated_get(depsgraph).matrix_world.normalized()
    to_view = view.inverted()
    points = [to_view @ point for point in _frame_points(scene, objects, frames)]
    if not points:
        raise ValueError("frame() has no objects to fit")
    data = cam.data
    corners = data.view_frame(scene=scene)
    xs, ys = [v.x for v in corners], [v.y for v in corners]
    dx, dy = margin * (max(xs) - min(xs)), margin * (max(ys) - min(ys))
    left, right, bottom, top = min(xs) + dx, max(xs) - dx, min(ys) + dy, max(ys) - dy
    near = data.clip_start * 1.1
    if data.type == 'ORTHO':
        # The frame grows with the scale, the distance does not matter.
        data.ortho_scale *= max(1e-6, max(max(p.x / right, p.x / left, p.y / top, p.y / bottom)
                                          for p in points))
        forward = min(0.0, min(-p.z - near for p in points))
    else:
        depth = -corners[0].z
        left, right, bottom, top = (s / depth for s in (left, right, bottom, top))
        # A point is inside at a distance of x / right or more (and so on for each side). Moving
        # forward takes the same off the distance of every point.
        forward = min(-p.z - max(p.x / right, p.x / left, p.y / top, p.y / bottom, near)
                      for p in points)
    target = _aim(cam)
    if target is not None:
        # Past its target, the constraint would turn the camera around.
        ahead = -(to_view @ target).z
        forward = min(forward, ahead - max(near, 0.01 * ahead))
    step = view.to_3x3() @ Vector((0.0, 0.0, -forward))
    if cam.parent:
        step = (cam.parent.matrix_world @ cam.matrix_parent_inverse).to_3x3().inverted() @ step
    cam.location += step
    data.clip_end = max(data.clip_end, 1.1 * (max(-p.z for p in points) - forward))
    bpy.context.view_layer.update()
    return cam


def _engine(scene, engine, samples):
    """Set the render engine: EEVEE, CYCLES or WORKBENCH (BLENDER_EEVEE and the like work too);
    AUTO: EEVEE on a real GPU, else Cycles."""
    name = engine.upper().replace("BLENDER_", "").replace("_NEXT", "")
    # Kept: toon() moves a scene whose engine AUTO chose to EEVEE, one chosen by name it leaves.
    scene["aif_engine_auto"] = name == "AUTO"
    if name == "AUTO":
        name = _auto_engine()
    # The engines are tried by name. The list of the property is no help: Blender fills it by a
    # function that bl_rna does not call, it names EEVEE alone in Blender 5.
    names = {"EEVEE": ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'), "CYCLES": ('CYCLES',),
             "WORKBENCH": ('BLENDER_WORKBENCH',)}
    if name not in names:
        raise ValueError("no engine {!r}, use EEVEE, CYCLES, WORKBENCH or AUTO".format(engine))
    for identifier in names[name]:
        # BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5, BLENDER_EEVEE before and after.
        with contextlib.suppress(TypeError):
            scene.render.engine = identifier
            break
    else:
        raise RuntimeError("this Blender has no " + name.title())
    if name == "CYCLES":
        # A GPU can not be counted on in a headless Blender: render_setup(device="GPU").
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        import _cycles
        scene.cycles.use_denoising = bool(getattr(_cycles, "with_openimagedenoise", False))


def _device(scene, device):
    """Cycles on the CPU or the GPU (OptiX, CUDA, HIP, Metal, oneAPI: the best there is)."""
    kind = str(device).upper()
    if kind not in ("CPU", "GPU"):
        raise ValueError("no device {!r}, use CPU or GPU".format(device))
    if kind == "GPU" and use_gpu() == "CPU":
        raise RuntimeError("no GPU for Cycles in this Blender (doctor lists its devices): "
                           "render_setup(..., device=\"CPU\")")
    scene.cycles.device = kind


# A draft (render_setup(quality="draft"), render --draft): samples at most, by engine, and the
# levels of subdivision at render at most. Half the size besides.
_DRAFT_SAMPLES = {"EEVEE": 8, "CYCLES": 16}
_DRAFT_SUBDIVISION = 1


def render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
                 device="CPU", quality="final"):
    scene = bpy.context.scene
    kind = str(quality).lower()
    if kind not in ("final", "draft"):
        raise ValueError("quality is \"final\" or \"draft\", not {!r}".format(quality))
    draft = kind == "draft"
    _engine(scene, engine, samples)
    _device(scene, device)
    # Even: H.264 takes no odd width or height, and the frames are rendered before the video.
    # A draft is half of it: a multiple of 4 then, so that the half is even too.
    unit = 4 if draft else 2
    scene.render.resolution_x = unit * math.ceil(width / unit)
    scene.render.resolution_y = unit * math.ceil(height / unit)
    scene.render.resolution_percentage = 50 if draft else 100
    if draft or scene.get("aif_quality") == "draft":
        scene.render.use_simplify = draft
        scene.render.simplify_subdivision_render = _DRAFT_SUBDIVISION if draft else 6
    if draft and hasattr(scene, "cycles"):
        scene.cycles.samples = min(samples, _DRAFT_SAMPLES["CYCLES"])
    scene["aif_quality"] = kind
    _set_fps(scene.render, fps)
    image = scene.render.image_settings
    if hasattr(image, "media_type"):
        # Blender 5: a video output knows no PNG, the type comes first.
        image.media_type = 'IMAGE'
    image.file_format = 'PNG'
    scene.eevee.taa_render_samples = min(samples, _DRAFT_SAMPLES["EEVEE"]) if draft else samples
    if flat_colors:
        # No tone mapping, so the colors on screen are the colors that were chosen.
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    return scene.render.engine


# -----------------------------------------------------------------------------
# Wave 6a, modelling: operators that never fail on their context, and the mesh work an agent
# does most (apply, UV, join, separate, bmesh, mesh from data, booleans, copies, placing).
#
# "poll() failed, context is incorrect" is the error LLM-written bpy code meets most: an
# operator needs an active object, a selection, a mode or an editor. ctx() sets the first three
# for real (the view layer's active object and selection, the object's mode), so every operator
# called inside sees them the way it would in Blender's window, and puts all back afterwards.

# The object mode an operator needs, by the start of its name, when op() is not told one. The
# first that fits. Adding a primitive works in object mode, though its operator is in mesh.
_OP_MODES = (
    (("mesh.primitive_", "curve.primitive_", "surface.primitive_"), 'OBJECT'),
    (("mesh.", "uv.", "curve.", "surface.", "armature.", "lattice.", "mball."), 'EDIT'),
    ("pose.", 'POSE'),
    ("sculpt.", 'SCULPT'),
    ("paint.weight", 'WEIGHT_PAINT'),
    ("paint.vertex", 'VERTEX_PAINT'),
    ("particle.", 'PARTICLE_EDIT'),
)
# The kind of object the operators of a module work on, for the line on a failed poll.
_OP_TYPES = (
    (("mesh.", "uv.", "sculpt.", "paint."), ('MESH',)),
    (("curve.", "surface."), ('CURVE', 'SURFACE')),
    (("armature.", "pose."), ('ARMATURE',)),
    ("lattice.", ('LATTICE',)),
    ("mball.", ('META',)),
)
# Modules of operators that need an editor of their own, which a Blender without a window lacks.
_OP_EDITORS = ("node.", "image.", "sequencer.", "graph.", "action.", "clip.", "text.",
               "console.", "outliner.", "file.", "info.", "nla.", "buttons.", "spreadsheet.")
# The mode names of bpy.context.mode, for the object modes that mode_set takes.
_MODE_ALIASES = {"PAINT_WEIGHT": 'WEIGHT_PAINT', "PAINT_VERTEX": 'VERTEX_PAINT',
                 "PAINT_TEXTURE": 'TEXTURE_PAINT', "PARTICLE": 'PARTICLE_EDIT'}
# What selects all elements of an object in edit mode, by its type.
_SELECT_ALL = {'MESH': "mesh", 'CURVE': "curve", 'SURFACE': "curve", 'ARMATURE': "armature",
               'LATTICE': "lattice", 'META': "mball"}
# The ways uv() unwraps, the uv operator of each.
_UV_METHODS = {"smart": "smart_project", "cube": "cube_project", "cylinder": "cylinder_project",
               "sphere": "sphere_project", "unwrap": "unwrap"}
# Vertices of an object that place_on() casts rays from, at most: the lowest half of them, the
# others spread over the object. More cost time and rarely touch first.
_PLACE_SAMPLES = 300


def _alive(item):
    """False for an object that an operator removed (join): touching it would raise."""
    try:
        item.name
        return True
    except ReferenceError:
        return False


def _object_of(item, what="object"):
    """The object of a name, or the object itself."""
    if isinstance(item, bpy.types.Object):
        return item
    if isinstance(item, str):
        found = bpy.data.objects.get(item)
        if found is None:
            import difflib
            close = difflib.get_close_matches(item, bpy.data.objects.keys(), 3)
            raise ValueError("no {:s} {:s}{:s}".format(
                what, item, ", close: " + ", ".join(close) if close else ""))
        return found
    raise TypeError("{!r} is no object or name of one".format(item))


def _objects_of(objects):
    """[objects] of an object, a name or a list of them; None stays None (nothing given)."""
    if objects is None:
        return None
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    return list(dict.fromkeys(_object_of(item) for item in objects))


def _mode_name(mode):
    """The object mode for mode_set: "edit" and "EDIT_MESH" (bpy.context.mode) are EDIT."""
    name = str(mode or "OBJECT").upper().replace(" ", "_")
    name = 'EDIT' if name.startswith("EDIT_") and name != "EDIT_GPENCIL" else name
    name = _MODE_ALIASES.get(name, name)
    modes = bpy.types.Object.bl_rna.properties["mode"].enum_items.keys()
    if name not in modes:
        raise ValueError("no mode {!r}, modes: {:s}".format(mode, " ".join(modes)))
    return name


def _mode_set(mode, ob):
    """Switch `ob`, the active object, into the object mode. The override keeps a context the
    agent's code may have set from pointing mode_set to another object."""
    with bpy.context.temp_override(active_object=ob, object=ob):
        bpy.ops.object.mode_set(mode=mode)


def _leave_modes(layer):
    """Back to object mode, from any mode of any object of the view layer."""
    for _round in range(4):
        moded = [ob for ob in layer if ob.mode != 'OBJECT']
        if not moded:
            return
        ob = layer.active if layer.active in moded else moded[0]
        layer.active = ob
        _mode_set('OBJECT', ob)


def _select_only(layer, objects):
    """Exactly these objects selected in the view layer."""
    chosen = set(ob.name for ob in objects)
    for ob in layer:
        if ob.select_get() != (ob.name in chosen):
            ob.select_set(ob.name in chosen)


def _ctx_restore(layer, active, selected, moded, mode, hidden):
    """Put back what ctx() changed, as far as it still exists: an operator may have removed
    objects (join) or made new ones. Never an error of its own: the agent's matters more."""
    with contextlib.suppress(Exception):
        _leave_modes(layer)
    with contextlib.suppress(Exception):
        _select_only(layer, [ob for ob in selected if _alive(ob) and ob.name in layer])
        if active is None or _alive(active) and active.name in layer:
            layer.active = active
    if mode != 'OBJECT' and _alive(active) and active.name in layer:
        with contextlib.suppress(Exception):
            # Several objects in edit mode go back into it together, as they were.
            _select_only(layer, [ob for ob in moded if _alive(ob) and ob.name in layer])
            _mode_set(mode, active)
            _select_only(layer, [ob for ob in selected if _alive(ob) and ob.name in layer])
    for ob, viewport, hide, select in hidden:
        if _alive(ob):
            with contextlib.suppress(Exception):
                ob.hide_viewport = viewport
                ob.hide_select = select
                if ob.name in layer:
                    ob.hide_set(hide)


@contextlib.contextmanager
def ctx(objects, mode="OBJECT", select_all=True):
    """With these objects selected (the first one active) and in the mode, operators find the
    context they poll for. Hidden objects are shown meanwhile: hidden ones can be neither
    selected nor edited. The mode, the selection, the active object and what was hidden come
    back afterwards, also after an error. objects None: the selection as it is."""
    layer = bpy.context.view_layer.objects
    obs = _objects_of(objects)
    mode = _mode_name(mode)
    if any(ob.name not in layer for ob in obs or ()):
        # The view layer learns of objects linked by code (mesh()) only when it is updated.
        bpy.context.view_layer.update()
    for ob in obs or ():
        if ob.name not in layer:
            raise ValueError("{:s} is in no collection of the view layer: "
                             "bpy.context.collection.objects.link(ob)".format(ob.name))
    active = layer.active
    selected = [ob for ob in layer if ob.select_get()]
    moded = [ob for ob in layer if ob.mode != 'OBJECT']
    mode_before = active.mode if active is not None and active in moded else (
        moded[0].mode if moded else 'OBJECT')
    hidden = []
    try:
        _leave_modes(layer)
        if obs is not None:
            for ob in obs:
                state = (ob, ob.hide_viewport, ob.hide_get(), ob.hide_select)
                if any(state[1:]):
                    hidden.append(state)
                    ob.hide_viewport = False
                    ob.hide_set(False)
                    ob.hide_select = False
            _select_only(layer, obs)
            layer.active = obs[0] if obs else None
        target = layer.active
        if mode != 'OBJECT':
            if target is None:
                raise ValueError("{:s} mode needs an object: give it, as op(name, ob)".format(mode))
            try:
                _mode_set(mode, target)
            except (RuntimeError, TypeError) as ex:
                # mode_set lists only the modes of the active object's type: a light has one.
                text = str(ex).split("\n")[0]
                modes = re.search(r"not found in \((.*)\)", text)
                why = "its modes: " + " ".join(re.findall(r"\w+", modes.group(1))) if modes else \
                    re.sub(r"^Operator bpy\.ops\.\S+ (failed, )?", "", text)
                raise RuntimeError("{:s} ({:s}) can not go into {:s} mode; {:s}".format(
                    target.name, target.type, mode, why)) from None
            if target.mode != mode:
                raise RuntimeError("{:s} ({:s}) can not go into {:s} mode".format(
                    target.name, target.type, mode))
            module = _SELECT_ALL.get(target.type)
            if mode == 'EDIT' and select_all and module:
                getattr(bpy.ops, module).select_all(action='SELECT')
        yield target
    finally:
        _ctx_restore(layer, active, selected, moded, mode_before, hidden)


def _op_find(name):
    """(idname, operator) of "uv.smart_project", "bpy.ops.uv.smart_project" or with "()"."""
    idname = re.sub(r"^bpy\.ops\.|\(.*\)$", "", str(name).strip())
    operator = _api_operator(idname)
    if operator is None:
        raise ValueError("no op {:s}{:s}".format(idname, _api_close(idname, _api_op_names())))
    return idname, operator


def _op_mode(idname):
    for starts, mode in _OP_MODES:
        if idname.startswith(starts):
            return mode
    return 'OBJECT'


def _op_why(idname, operator):
    """One line on why the operator does not run: Blender's word for it, the state, and what
    is most likely missing."""
    layer = bpy.context.view_layer.objects
    active = layer.active
    text = "op {:s} can not run ({:s}): {:s} mode, active {:s}, {:d} selected".format(
        idname, _api_poll(operator), bpy.context.mode,
        "{:s} ({:s})".format(active.name, active.type) if active else "none",
        sum(1 for ob in layer if ob.select_get()))
    if idname.startswith(_OP_EDITORS):
        return text + "; it needs a {:s} editor, there is none without a window: use the " \
            "data API (api find TEXT)".format(idname.split(".")[0])
    for starts, types in _OP_TYPES:
        if idname.startswith(starts) and (active is None or active.type not in types):
            return text + "; it needs a {:s} object: op({!r}, ob)".format(
                " or ".join(types), idname)
    if active is None:
        return text + "; give it the objects: op({!r}, ob)".format(idname)
    return text


def _members():
    """The objects of the context, from the view layer: an override the agent's code is in
    must not point the operator to others."""
    layer = bpy.context.view_layer.objects
    selected = [ob for ob in layer if ob.select_get()]
    found = {"selected_objects": selected,
             "selected_editable_objects": [ob for ob in selected if ob.library is None]}
    if layer.active is not None:
        found.update(active_object=layer.active, object=layer.active)
    return found


def op(name, /, objects=None, mode=None, select_all=True, **params):
    """Run the operator with the objects selected and the first active, in the mode it needs,
    and everything as it was afterwards (ctx). Returns the active object after it: the one an
    operator made or joined into. `name` is positional only: an operator may have a
    parameter of that name (geometry.attribute_add)."""
    idname, operator = _op_find(name)
    mode = _op_mode(idname) if mode is None else mode
    with ctx(objects, mode, select_all):
        with bpy.context.temp_override(**_members()):
            if not operator.poll():
                raise RuntimeError(_op_why(idname, operator))
            result = operator(**params)
        made = bpy.context.view_layer.objects.active
    if 'CANCELLED' in result:
        raise RuntimeError("op {:s} was cancelled, nothing changed".format(idname))
    if 'FINISHED' not in result:
        # Modal: it waits for the mouse or keys, which never come without a window.
        raise RuntimeError("op {:s} did not finish ({:s}): it waits for input, there is none"
                           .format(idname, " ".join(sorted(result))))
    return made if made is not None and _alive(made) else result


def _transform_parts(transform):
    """{"location", "rotation", "scale"} that apply() bakes: True is rotation and scale."""
    parts = ("location", "rotation", "scale")
    if transform is True:
        return {"rotation", "scale"}
    if not transform:
        return set()
    words = re.findall(r"\w+", transform.lower()) if isinstance(transform, str) else [
        str(word).lower() for word in transform]
    if words == ["all"]:
        return set(parts)
    wrong = [word for word in words if word not in parts]
    if wrong:
        raise ValueError("apply: transform is True, False, 'all' or of location rotation "
                         "scale, not {!r}".format(transform))
    return set(words)


def _apply_modifiers(ob, which):
    """Bake modifiers into the mesh in stack order: True all that render, or the names given.
    From the evaluated mesh, so it works on a mesh that copies share too: only this object
    gets the new one."""
    if ob.type != 'MESH':
        raise ValueError("apply: modifiers only on a mesh, {:s} is a {:s}: op('object.convert', "
                         "ob, target='MESH') makes it one".format(ob.name, ob.type))
    mods = list(ob.modifiers)
    if which is True:
        chosen = [mod for mod in mods if mod.show_render]
    else:
        names = [which] if isinstance(which, str) else list(which)
        for name in names:
            if name not in ob.modifiers:
                raise ValueError("apply: {:s} has no modifier {:s}; it has: {:s}".format(
                    ob.name, name, ", ".join(mod.name for mod in mods) or "none"))
        chosen = [ob.modifiers[name] for name in names]
    if not chosen:
        return
    shown = [(mod, mod.show_viewport) for mod in mods]
    try:
        for mod in mods:
            mod.show_viewport = mod in chosen
        depsgraph = bpy.context.evaluated_depsgraph_get()
        data = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph),
                                               preserve_all_data_layers=True, depsgraph=depsgraph)
    finally:
        for mod, value in shown:
            mod.show_viewport = value
    for mod in chosen:
        ob.modifiers.remove(mod)
    old = ob.data
    ob.data = data
    if old.users == 0:
        name = old.name
        bpy.data.meshes.remove(old)
        data.name = name
    else:
        _name_data(ob)


def apply(ob, transform=True, modifiers=False):
    """Bake the transform and the modifiers into the data, the object looks the same. First the
    modifiers, which work in the object's own space, then the transform."""
    ob = _object_of(ob)
    parts = _transform_parts(transform)
    if parts and ob.type not in _GEOMETRY_TYPES | {'ARMATURE', 'LATTICE', 'GREASEPENCIL'}:
        raise ValueError("apply: {:s} is a {:s}, it has no shape to bake its transform into"
                         .format(ob.name, ob.type))
    with ctx(ob):
        if modifiers:
            _apply_modifiers(ob, modifiers)
        if parts:
            # isolate_users: a linked copy (dup, scatter) gets its own mesh, the others stay.
            bpy.ops.object.transform_apply(location="location" in parts,
                                           rotation="rotation" in parts,
                                           scale="scale" in parts, isolate_users=True)
            _name_data(ob)
    return ob


def uv(ob, method="smart", **params):
    """UV unwrap the whole mesh. The projections around an axis follow the object, not the view
    that a Blender without a window does not have."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("uv: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    name = _UV_METHODS.get(str(method).lower())
    if name is None:
        raise ValueError("uv: no method {!r}, methods: {:s}".format(method, " ".join(_UV_METHODS)))
    if name in ("cylinder_project", "sphere_project"):
        params.setdefault("direction", 'ALIGN_TO_OBJECT')
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    op("uv." + name, ob, 'EDIT', **params)
    return ob


def join(objects, name=None):
    """Join the objects into the first one. A name replaces the object that has it, as add()."""
    obs = _objects_of(objects)
    if not obs:
        raise ValueError("join: no objects")
    first = obs[0]
    other = next((ob for ob in obs if ob.type != first.type), None)
    if other is not None:
        raise ValueError("join: {:s} is a {:s}, {:s} a {:s}: only objects of one type".format(
            other.name, other.type, first.name, first.type))
    if len(obs) > 1:
        # The mesh of the first one grows: objects outside the join that share it keep theirs.
        users = [ob for ob in bpy.data.objects if ob.data == first.data and ob not in obs]
        if users and first.data is not None:
            first.data = first.data.copy()
        joined = [ob.data for ob in obs[1:] if ob.data is not None and ob.data != first.data]
        first = op("object.join", obs, 'OBJECT')
        # Blender leaves the data of the joined objects behind, unused: it would pile up.
        bpy.data.batch_remove([data for data in dict.fromkeys(joined) if data.users == 0])
    if name:
        _replace(name, first)
    return first


def separate(ob, by="LOOSE"):
    """Split the mesh into objects. The parts are named "Name 2", "Name 3" ...: Name.001 would
    look like a step that ran twice."""
    ob = _object_of(ob)
    kind = str(by).upper()
    if kind not in ("LOOSE", "MATERIAL", "SELECTED"):
        raise ValueError("separate: by is LOOSE, MATERIAL or SELECTED, not {!r}".format(by))
    if ob.type != 'MESH':
        raise ValueError("separate: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if ob.data.users > 1:
        # Edit mode edits the mesh: its linked copies would lose the parts too.
        ob.data = ob.data.copy()
    before = set(bpy.data.objects)
    # Nothing to split is no error: one part is the answer.
    with ctx(ob, 'EDIT', select_all=kind != "SELECTED"):
        bpy.ops.mesh.separate(type=kind)
    parts = [item for item in bpy.data.objects if item not in before]
    for number, part in enumerate(parts, 2):
        part.name = "{:s} {:d}".format(ob.name, number)
        _name_data(part)
    return [ob] + parts


def _islands_closed(bm):
    """The faces of each closed part of the bmesh: every edge of it between two faces."""
    for face in bm.faces:
        face.tag = False
    found = []
    for start in bm.faces:
        if start.tag:
            continue
        start.tag = True
        island, todo, closed = [], [start], True
        while todo:
            face = todo.pop()
            island.append(face)
            for edge in face.edges:
                links = edge.link_faces
                if len(links) != 2:
                    closed = False
                for other in links:
                    if not other.tag:
                        other.tag = True
                        todo.append(other)
        if closed:
            found.append(island)
    for face in bm.faces:
        face.tag = False
    return found


def _outward(bm):
    """Normals of closed parts point outward. Open ones (a ground, a leaf) keep their side: no
    rule says which is out."""
    import bmesh
    for island in _islands_closed(bm):
        bmesh.ops.recalc_face_normals(bm, faces=island)
    bm.normal_update()


@contextlib.contextmanager
def edit(ob):
    """bmesh of the mesh, written back after the block, closed parts with outward normals. No
    operator, no mode switch: in edit mode it is the mesh being edited. In object mode an error
    inside leaves the mesh as it was."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("edit: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    data = ob.data
    editing = ob.mode == 'EDIT'
    if editing:
        bm = bmesh.from_edit_mesh(data)
    else:
        bm = bmesh.new()
        bm.from_mesh(data)
    try:
        # bm.verts[i] works at once, not only after ensure_lookup_table().
        for elements in (bm.verts, bm.edges, bm.faces):
            elements.ensure_lookup_table()
        yield bm
        _outward(bm)
        if editing:
            bmesh.update_edit_mesh(data)
        else:
            bm.to_mesh(data)
            data.update()
    finally:
        if not editing:
            bm.free()


def mesh(name, verts, faces=(), edges=(), mat=None, loc=(0, 0, 0)):
    """A mesh object from vertices and index lists, checked before Blender sees them: a wrong
    index is one line here, not a crash or a silent hole."""
    import bmesh
    import warnings
    points = [tuple(float(c) for c in vert) for vert in verts]
    wrong = next((i for i, point in enumerate(points) if len(point) != 3), None)
    if wrong is not None:
        raise ValueError("mesh: vertex {:d} has {:d} coordinates, not 3".format(
            wrong, len(points[wrong])))
    faces = [[int(i) for i in face] for face in faces]
    edges = [[int(i) for i in edge] for edge in edges]
    for kind, items, least in (("face", faces, 3), ("edge", edges, 2)):
        for number, item in enumerate(items):
            if len(item) < least or kind == "edge" and len(item) != 2:
                raise ValueError("mesh: {:s} {:d} has {:d} vertices, {:s}".format(
                    kind, number, len(item), "3 or more" if kind == "face" else "2"))
            bad = next((i for i in item if not 0 <= i < len(points)), None)
            if bad is not None:
                raise ValueError("mesh: {:s} {:d} uses vertex {:d}, there are {:d} (0 to {:d})"
                                 .format(kind, number, bad, len(points), len(points) - 1))
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    if data.validate(clean_customdata=False):
        warnings.warn("mesh {:s}: Blender removed broken parts (a face twice, a vertex twice "
                      "in a face)".format(name), stacklevel=2)
    bm = bmesh.new()
    bm.from_mesh(data)
    _outward(bm)
    bm.to_mesh(data)
    bm.free()
    data.update()
    mat = _mat(mat)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    ob.location = loc
    return ob


def boolean(ob, cutter, op="DIFFERENCE", apply=False):
    """A Boolean modifier named after the cutter, set again when it runs again. The cutter is
    hidden in render and viewport: agents forget, and it shows as a solid box. apply: the cut is
    baked in and the cutter removed, unless another Boolean uses it."""
    ob = _object_of(ob)
    cutter = _object_of(cutter, "cutter")
    if cutter == ob:
        raise ValueError("boolean: the cutter is the object itself")
    if cutter.type != 'MESH':
        # Blender would take it without a word and cut nothing.
        raise ValueError("boolean: the cutter {:s} is a {:s}, not a mesh: op('object.convert', "
                         "cutter, target='MESH') makes it one".format(cutter.name, cutter.type))
    import warnings
    kind = str(op).upper()
    if kind not in ("DIFFERENCE", "UNION", "INTERSECT"):
        raise ValueError("boolean: op is DIFFERENCE, UNION or INTERSECT, not {!r}".format(op))
    # What ob shows without this cut: the one of a step run before is off meanwhile.
    old = ob.modifiers.get(cutter.name)
    shown = old.show_viewport if old is not None else None
    if old is not None:
        old.show_viewport = False
    before = _shown_mesh_facts(ob) if ob.type == 'MESH' else None
    if old is not None:
        old.show_viewport = shown
    hidden = (cutter.hide_render, cutter.hide_viewport)
    mod = modifier(ob, "BOOLEAN", name=cutter.name, operation=kind)
    mod.operand_type = 'OBJECT'
    mod.object = cutter
    cutter.hide_render = True
    cutter.hide_viewport = True
    # Checked: Blender says nothing when a cut leaves nothing or tears the surface open.
    said = _boolean_said(ob, cutter, mod, kind, before) if before is not None else None
    if not apply:
        if said:
            warnings.warn("boolean: " + said[0], stacklevel=2)
        return mod
    if said and said[1]:
        ob.modifiers.remove(mod)
        cutter.hide_render, cutter.hide_viewport = hidden
        raise ValueError("boolean: {:s}; nothing applied".format(said[0]))
    _apply_modifiers(ob, [mod.name])
    if said:
        warnings.warn("boolean: " + said[0], stacklevel=2)
    used = any(other.type == 'BOOLEAN' and other.object == cutter
               for item in bpy.data.objects for other in item.modifiers)
    if not used:
        _remove([cutter])
    return ob


def symmetrize(ob, axis="X", keep="+"):
    """Make the mesh the same on both sides of the plane through its origin across axis (its
    own X, Y or Z): keep "+" copies the half on the + side onto the - side, "-" the other way.
    The mesh changes (one that other objects share gets its own). Returns it."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("symmetrize: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    index = _axes_of(axis, "symmetrize")
    if len(index) != 1:
        raise ValueError("symmetrize: one axis, X, Y or Z, not {!r}".format(axis))
    if keep not in ("+", "-"):
        raise ValueError("symmetrize: keep is \"+\" or \"-\", not {!r}".format(keep))
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    _object_mode()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:],
                         direction=("" if keep == "+" else "-") + "XYZ"[index[0]], dist=1e-4)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def _shown_mesh_facts(ob):
    """(faces, edges that are not between two faces) of the mesh ob shows."""
    import bmesh
    bpy.context.view_layer.update()
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        facts = (len(bm.faces), sum(1 for edge in bm.edges if not edge.is_manifold))
        bm.free()
    finally:
        shown.to_mesh_clear()
    return facts


def _boolean_said(ob, cutter, mod, kind, before):
    """What is wrong with the result of a Boolean modifier, None when nothing: no face left, or
    open edges that ob did not have."""
    faces, open_edges = _shown_mesh_facts(ob)
    if not faces:
        return ("nothing of {:s} is left: {:s}".format(ob.name, "the cutter {:s} covers it all"
                                                       .format(cutter.name) if kind != "INTERSECT"
                                                       else "it and {:s} do not overlap".format(
                                                           cutter.name)), True)
    if open_edges > before[1]:
        _cutter_faces, cutter_open = _shown_mesh_facts(cutter)
        why = ("the cutter {:s} is not closed ({:d} open edges)".format(cutter.name, cutter_open)
               if cutter_open else "faces of the cutter lie on faces of {:s}: move it 1 mm"
               .format(ob.name))
        return ("the result has {:d} open edges, {:s} had {:d}: {:s}".format(
            open_edges, ob.name, before[1], why), False)
    return None


def lowpoly(ob, faces=None, ratio=0.3):
    """The low-poly look: fewer faces (decimate: about `faces` triangles, or `ratio` of them),
    each one flat. Returns the modifier, set again when run again."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("lowpoly: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    mod = decimate(ob, ratio=None if faces is not None else ratio, faces=faces)
    ob.data.shade_flat()
    # Smoothing that modifiers add (Smooth by Angle, a bevel's hardened normals) would round the
    # facets again.
    for other in list(ob.modifiers):
        if other.type == 'NODES' and other.node_group is not None and \
                other.node_group.name.startswith("Smooth by Angle"):
            ob.modifiers.remove(other)
    return mod


def dup(ob, loc=None, rot=None, scale=None, linked=True, name=None):
    """A copy of the object in its collections, placed as given. linked: it shares the mesh, as
    scatter() copies do, so editing one edits all."""
    ob = _object_of(ob)
    if name is not None and name == ob.name:
        raise ValueError("dup: name {:s} is the original's own".format(name))
    copy = ob.copy()
    if not linked and ob.data is not None:
        copy.data = ob.data.copy()
    for collection in ob.users_collection or [bpy.context.collection]:
        collection.objects.link(copy)
    if name:
        # Not one of scatter()'s copies of the original: those are removed when it runs again.
        if "aif_copy_of" in copy:
            del copy["aif_copy_of"]
        _replace(name, copy)
    else:
        # Name.001 on purpose: the line on what a step changed does not call it a step that
        # ran twice. Not the original's name, scatter() and ring() would take it for theirs.
        copy["aif_copy_of"] = "dup of " + ob.name
    if loc is not None:
        copy.location = loc
    if rot is not None:
        copy.rotation_euler = _radians(rot)
    if scale is not None:
        copy.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    return copy


def _descendants(ob):
    found, todo = [], list(ob.children)
    while todo:
        child = todo.pop()
        found.append(child)
        todo.extend(child.children)
    return found


def _points_of(ob, depsgraph):
    """World positions (n x 3) of the vertices of the object as it renders, of the corners of
    its box for other types."""
    import numpy as np
    shown = ob.evaluated_get(depsgraph)
    if shown.type == 'MESH' and len(shown.data.vertices):
        local = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = np.array([tuple(corner) for corner in shown.bound_box], dtype=np.float64)
    matrix = np.array(shown.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _height_under(scene, depsgraph, x, y, z, skip, only):
    """z of the first surface straight under (x, y, z) that is not of the objects `skip`, or
    of `only` when given; None where there is none."""
    origin, down = Vector((x, y, z)), Vector((0.0, 0.0, -1.0))
    for _step in range(64):
        hit, where, _normal, _index, other, _matrix = scene.ray_cast(depsgraph, origin, down)
        if not hit:
            return None
        name = getattr(other, "original", other).name
        if name == only if only is not None else name not in skip:
            return where.z
        origin = where + down * 1e-4
    return None


def place_on(ob, target=None, gap=0.0):
    """Move ob up or down until its lowest point rests on what is under it: rays straight down
    from points of ob find the surface under each, ob goes where none is below its surface and
    one touches. With a target only the target counts (from above its top: ob may be sunk in
    it); ob not over it is moved over its middle first. Nothing under it: z = 0."""
    import numpy as np
    ob = _object_of(ob)
    target = None if target is None else _object_of(target, "target")
    if target == ob:
        raise ValueError("place_on: the target is the object itself")
    view_layer = bpy.context.view_layer
    view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    group = [ob] + _descendants(ob)
    # Its children move with it: a table stands on the legs it has as children.
    parts = [item for item in group if item == ob or (
        item.type in _GEOMETRY_TYPES and not item.hide_render)]
    points = np.concatenate([_points_of(item, depsgraph) for item in parts])
    if len(points) > _PLACE_SAMPLES:
        half = _PLACE_SAMPLES // 2
        lowest = np.argpartition(points[:, 2], half)[:half]
        spread = np.linspace(0, len(points) - 1, half).astype(int)
        points = points[np.unique(np.concatenate([lowest, spread]))]
    skip = {item.name for item in group}
    if target is not None:
        top = _points_of(target, depsgraph)[:, 2].max()
        start = max(top, points[:, 2].max()) + 1e-3
    else:
        start = points[:, 2].max() + 1e-3

    def heights(points):
        """How far ob has to go up (down when negative) for no point to be under its surface,
        None when no point has a surface under it."""
        values = []
        for x, y, z in points:
            surface = _height_under(scene, depsgraph, x, y, start, skip,
                                    target.name if target is not None else None)
            if surface is not None:
                values.append(surface - z)
        return max(values) if values else None

    move = Vector((0.0, 0.0, 0.0))
    rise = heights(points)
    if rise is None and target is not None:
        box = _points_of(target, depsgraph)
        middle = (box.min(axis=0) + box.max(axis=0)) / 2 - (
            points.min(axis=0) + points.max(axis=0)) / 2
        move.x, move.y = middle[0], middle[1]
        points = points + np.array([middle[0], middle[1], 0.0])
        rise = heights(points)
        if rise is None:
            rise = top - points[:, 2].min()
    elif rise is None:
        rise = -points[:, 2].min()
    move.z = rise + gap
    ob.matrix_world = Matrix.Translation(move) @ ob.matrix_world
    view_layer.update()
    return ob


def origin(ob, where="BOTTOM"):
    """Move the origin of the object, not its shape: the middle of the bottom of its box, the
    middle of the box, the mean of its vertices, or a point in the world. Objects that share the
    mesh keep their shape where it is too, children stay where they are."""
    import numpy as np
    ob = _object_of(ob)
    if ob.type not in ('MESH', 'CURVE'):
        raise ValueError("origin: {:s} is a {:s}, only a mesh or a curve".format(ob.name, ob.type))
    view_layer = bpy.context.view_layer
    view_layer.update()
    data = ob.data
    if isinstance(where, str):
        if ob.type == 'MESH' and len(data.vertices):
            points = np.empty(len(data.vertices) * 3, dtype=np.float64)
            data.vertices.foreach_get("co", points)
            points = points.reshape(-1, 3)
        else:
            points = np.array([tuple(corner) for corner in ob.bound_box], dtype=np.float64)
        low, high = points.min(axis=0), points.max(axis=0)
        middle = (low + high) / 2
        point = {"BOTTOM": (middle[0], middle[1], low[2]), "CENTER": middle,
                 "GEOMETRY": points.mean(axis=0)}.get(where.upper())
        if point is None:
            raise ValueError("origin: where is BOTTOM, CENTER, GEOMETRY or a point (x, y, z), "
                             "not {!r}".format(where))
        point = Vector(tuple(point))
    else:
        point = ob.matrix_world.inverted() @ Vector(where)
    if point.length < 1e-9:
        return ob
    users = [item for item in bpy.data.objects if item.data == data]
    children = {child: child.matrix_world.copy() for user in users for child in user.children}
    data.transform(Matrix.Translation(-point), shape_keys=True)
    for user in users:
        user.matrix_world = user.matrix_world @ Matrix.Translation(point)
    view_layer.update()
    for child, matrix in children.items():
        child.matrix_world = matrix
    view_layer.update()
    return ob


# -----------------------------------------------------------------------------
# Wave 6b, shapes: bodies of revolution, prisms, tubes and curves from a few numbers, the node
# groups Blender ships, Array and Mirror in one call. Each saves the agent a page of bmesh or
# modifier code that it would otherwise get wrong first (normals inside, open caps, 5.x names).

def _shape_object(name, data, mat, loc=(0, 0, 0), rot=(0, 0, 0)):
    """A new object of the data in the active collection, with the material. An object of that
    name is replaced, so a step that runs again makes no Name.001."""
    _object_mode()
    mat = _mat(mat)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return ob


def _shape_mesh(name, rings, along, cyclic=False, caps=False, sharp=(), seam=True):
    """A mesh of rings of points, each ring joined to the next by a band of faces.

    rings: lists of points, of one length, or of one point (a pole, where a profile touches
    the axis). The faces turn from point k to k + 1 of a ring and from ring i to i + 1 so that
    their normals point out when k runs counterclockwise around the direction of i. along: v of
    the UVs per ring, one more when `cyclic` (the last ring joins the first). caps: n-gons on the
    first and the last ring. sharp: rings whose edges stay sharp. seam: each ring is a full turn
    (its last point joins its first)."""
    import bmesh
    around = max(len(ring) for ring in rings)
    steps = around if seam else around - 1
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    verts = [[bm.verts.new(point) for point in ring] for ring in rings]
    pairs = [(i, i + 1) for i in range(len(rings) - 1)] + ([(len(rings) - 1, 0)] if cyclic else [])

    def face(corners, smooth=True):
        """corners: (vert, u, v). Two faces on the same points are one: a profile that runs
        along the axis has nothing to show there."""
        try:
            made = bm.faces.new([vert for vert, _u, _v in corners])
        except ValueError:
            return
        made.smooth = smooth
        for loop, (_vert, u, v) in zip(made.loops, corners):
            loop[uv].uv = (u, v)

    for i, j in pairs:
        low, high = verts[i], verts[j]
        if len(low) == 1 and len(high) == 1:
            continue
        for k in range(steps):
            k2 = (k + 1) % around
            u, u2 = k / steps, (k + 1) / steps
            if len(low) == 1:
                corners = [(low[0], (k + 0.5) / steps, along[i]), (high[k2], u2, along[i + 1]),
                           (high[k], u, along[i + 1])]
            elif len(high) == 1:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[0], (k + 0.5) / steps, along[i + 1])]
            else:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[k2], u2, along[i + 1]), (high[k], u, along[i + 1])]
            face(corners)
    if caps:
        for ring, start in ((verts[0], True), (verts[-1], False)):
            disc = [(vert, 0.5 + 0.5 * math.cos(2 * math.pi * k / around),
                     0.5 + 0.5 * math.sin(2 * math.pi * k / around)) for k, vert in enumerate(ring)]
            # The start cap looks back along the tube, the end cap forward.
            face(disc[::-1] if start else disc, smooth=False)
    for i in set(sharp) | ({0, len(rings) - 1} if caps else set()):
        ring = verts[i]
        for k in range(steps if len(ring) > 1 else 0):
            edge = bm.edges.get((ring[k], ring[(k + 1) % around]))
            if edge is not None:
                edge.smooth = False
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _shape_turn(a, b, c):
    """The angle in degrees by which a path through a, b, c turns at b, 0 when straight."""
    first, second = Vector(b) - Vector(a), Vector(c) - Vector(b)
    if first.length < 1e-9 or second.length < 1e-9:
        return 0.0
    return math.degrees(first.angle(second))


def lathe(name, profile, mat=None, segments=32, loc=(0, 0, 0), angle=360, rot=(0, 0, 0)):
    """A body of revolution: the profile [(r, z), ...] turned around the Z axis of the object.

    Where the profile touches the axis (r 0) the body is closed by a pole; a profile that ends
    where it starts is a ring (a tire, a washer). The normals point out whichever way the
    profile runs. Smooth, but the edges where the profile turns by more than 30 degrees stay
    sharp, like the rim of a glass."""
    points = [(float(r), float(z)) for r, z in profile]
    ring = len(points) > 2 and math.dist(points[0], points[-1]) < 1e-9
    if ring:
        points.pop()
    if len(points) < 2:
        raise ValueError("a profile needs 2 points or more: [(r, z), ...]")
    if any(r < 0 for r, _z in points):
        raise ValueError("r is the distance from the axis, 0 or more")
    if not 0 < angle <= 360 or segments < 3:
        raise ValueError("angle is more than 0 and at most 360 degrees, segments 3 or more")
    # Outward normals need the profile counterclockwise in the (r, z) plane, closed along the
    # axis when it is open: its signed area (shoelace) says which way it runs.
    loop = points if ring else points + [(0.0, points[-1][1]), (0.0, points[0][1])]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1]))
    if area < 0:
        points.reverse()
    seam = angle >= 360
    count = segments if seam else segments + 1
    turns = [math.radians(angle) * k / segments for k in range(count)]
    rings = [[(0.0, 0.0, z)] if r < 1e-9 else [(r * math.cos(a), r * math.sin(a), z)
                                               for a in turns] for r, z in points]
    path = points + points[:1] if ring else points
    lengths = [0.0]
    for p, q in zip(path, path[1:]):
        lengths.append(lengths[-1] + math.dist(p, q))
    along = [length / max(lengths[-1], 1e-9) for length in lengths]
    count = len(points)
    sharp = [i for i in range(count) if (ring or 0 < i < count - 1) and _shape_turn(
        points[i - 1], points[i], points[(i + 1) % count]) > 30]
    mesh = _shape_mesh(name, rings, along, cyclic=ring, sharp=sharp, seam=seam)
    return _shape_object(name, mesh, mat, loc, rot)


def _shape_loops(outline):
    """The loops of an outline: [(x, y), ...] or [[(x, y), ...], ...], without a last point
    that repeats the first, nor a point that repeats the one before."""
    first = outline[0] if len(outline) else ()
    loops = [outline] if len(first) and isinstance(first[0], (int, float)) else outline
    found = []
    for loop in loops:
        points = []
        for x, y in loop:
            if not points or math.dist(points[-1], (x, y)) > 1e-9:
                points.append((float(x), float(y)))
        if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-9:
            points.pop()
        if len(points) < 3:
            raise ValueError("an outline needs 3 points or more: [(x, y), ...]")
        found.append(points)
    if not found:
        raise ValueError("no outline: [(x, y), ...], or [outer, hole, ...]")
    return found


def extrude(name, outline, depth, mat=None, loc=(0, 0, 0), bevel=0, rot=(0, 0, 0)):
    """A closed prism: the outline [(x, y), ...] filled and pushed up from z 0 to depth. Several
    loops [outer, hole, ...]: a loop inside another is a hole. bevel: rounded edges of that width
    (a Bevel modifier, to change later)."""
    import bmesh
    loops = _shape_loops(outline)
    if not depth:
        raise ValueError("depth 0 makes no prism")
    bm = bmesh.new()
    for points in loops:
        verts = [bm.verts.new((x, y, 0.0)) for x, y in points]
        for a, b in zip(verts, verts[1:] + verts[:1]):
            bm.edges.new((a, b))
    # Concave outlines and holes as Blender fills a 2D curve, as few faces as it can.
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=bm.edges[:],
                            normal=(0.0, 0.0, 1.0))
    if not bm.faces:
        bm.free()
        raise ValueError("the outline encloses nothing")
    for edge in [edge for edge in bm.edges if not edge.link_faces]:
        bm.edges.remove(edge)
    top = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])["geom"]
    bmesh.ops.translate(bm, vec=(0.0, 0.0, depth),
                        verts=[item for item in top if isinstance(item, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = _shape_object(name, mesh, mat, loc, rot)
    if bevel:
        # Smooth with hardened normals: the bevels look round and the flat sides stay flat.
        mesh.shade_smooth()
        modifier(ob, "BEVEL", width=bevel, segments=3, limit_method='ANGLE', harden_normals=True)
    else:
        _smooth(mesh, 30)
    return ob


def _shape_spline(data, points, closed, smooth):
    """A spline through the points (x, y) or (x, y, z) in the curve data: Bezier with handles
    that Blender places itself, or straight lines."""
    points = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if len(points) < 2:
        raise ValueError("a path needs 2 points or more: [(x, y, z), ...]")
    spline = data.splines.new('BEZIER' if smooth else 'POLY')
    # Before the points: the handles of the ends depend on it.
    spline.use_cyclic_u = closed
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for point, co in zip(spline.bezier_points, points):
            point.handle_left_type = point.handle_right_type = 'AUTO'
            point.co = co
    else:
        spline.points.add(len(points) - 1)
        for point, co in zip(spline.points, points):
            point.co = (*co, 1.0)
    return spline


def curve(name, points, mat=None, closed=False, smooth=True):
    """A curve object through the points: a path that follow-path constraints can use, or the
    middle line of a tube. smooth: a Bezier curve with automatic handles, else straight lines."""
    data = bpy.data.curves.new(name, 'CURVE')
    # New curve data is flat (2D) and no path.
    data.dimensions = '3D'
    data.use_path = True
    _shape_spline(data, points, closed, smooth)
    return _shape_object(name, data, mat)


def _shape_samples(spline):
    """(points, cyclic) along a spline as it renders: Bezier segments in steps of 8 degrees of
    turn at most, a straight one in one step."""
    from mathutils.geometry import interpolate_bezier
    cyclic = spline.use_cyclic_u
    if spline.type != 'BEZIER':
        return [point.co.xyz for point in spline.points], cyclic
    knots = list(spline.bezier_points)
    pairs = list(zip(knots, knots[1:] + (knots[:1] if cyclic else [])))
    samples = []
    for a, b in pairs:
        # How far the segment turns: from its start to the straight line and from there to its
        # end, so that an S with the same direction at both ends counts too.
        chord = b.co - a.co
        turn = sum(direction.angle(chord, 0.0) for direction in (
            a.handle_right - a.co, b.co - b.handle_left) if direction.length > 1e-9)
        steps = max(1, min(32, math.ceil(math.degrees(turn) / 8)))
        samples += interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, steps + 1)[:-1]
    if not cyclic:
        samples.append(knots[-1].co.copy())
    return samples, cyclic


def tube(name, points, radius, mat=None, closed=False, segments=12, smooth=True):
    """A closed mesh tube of the radius along the points [(x, y, z), ...] or along a curve object
    (its first spline, the tube where the curve is). smooth: round bends through the points (the
    path of curve() with them), else straight pieces with mitered corners.

    A mesh, not a curve with a bevel: its ends are closed n-gons, so the tube is one closed
    surface with outward normals that booleans, outlines (ink), solidify and the checks of
    qc take like any other mesh."""
    place = None
    if isinstance(points, bpy.types.Object):
        if points.type != 'CURVE' or not points.data.splines:
            raise ValueError("{:s} is no curve with a spline".format(points.name))
        # Where the curve is now, also when the step just moved it.
        bpy.context.view_layer.update()
        place = points.matrix_world.copy()
        samples, cyclic = _shape_samples(points.data.splines[0])
    else:
        data = bpy.data.curves.new(".aif-path", 'CURVE')
        try:
            samples, cyclic = _shape_samples(_shape_spline(data, points, closed, smooth))
        finally:
            bpy.data.curves.remove(data)
    if segments < 3 or radius <= 0:
        raise ValueError("segments 3 or more, radius more than 0")
    path = []
    for point in samples:
        if not path or (point - path[-1]).length > 1e-9:
            path.append(Vector(point))
    if cyclic and len(path) > 2 and (path[0] - path[-1]).length < 1e-9:
        path.pop()
    count = len(path)
    if count < 2:
        raise ValueError("the path has no length")
    ahead = [(path[(i + 1) % count] - path[i]).normalized() for i in range(count)]
    # The directions of the pieces before and after each point; the ends have one piece.
    pieces = [(ahead[i - 1], ahead[i]) if cyclic else
              (ahead[max(0, i - 1)], ahead[min(i, count - 2)]) for i in range(count)]
    tangents, normals, sharp, lengths = [], [], [], [0.0]
    normal = None
    for i, (before, after) in enumerate(pieces):
        tangent = before + after
        tangent = (after if tangent.length < 1e-6 else tangent).normalized()
        if normal is None:
            up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
            normal = tangent.cross(up).normalized()
        else:
            # Turned as little as the path turns (parallel transport), so the tube does not
            # twist along the way.
            normal = tangents[-1].rotation_difference(tangent) @ normal
            normal = (normal - normal.dot(tangent) * tangent).normalized()
        tangents.append(tangent)
        normals.append(normal)
        if i:
            lengths.append(lengths[-1] + (path[i] - path[i - 1]).length)
        if before.angle(after, 0.0) > math.radians(30):
            sharp.append(i)
    twist = 0.0
    if cyclic:
        lengths.append(lengths[-1] + (path[0] - path[-1]).length)
        # Around a loop the turned frame need not come back as it started: the difference goes
        # out evenly along the loop instead of into one twisted band at the start.
        back = tangents[-1].rotation_difference(tangents[0]) @ normals[-1]
        twist = math.atan2(tangents[0].dot(back.cross(normals[0])), back.dot(normals[0]))
    total = lengths[-1]
    circle = [(math.cos(2 * math.pi * k / segments), math.sin(2 * math.pi * k / segments))
              for k in range(segments)]
    rings = []
    for i, (before, after) in enumerate(pieces):
        tangent = tangents[i]
        normal = Matrix.Rotation(twist * lengths[i] / total, 3, tangent) @ normals[i]
        side = tangent.cross(normal)
        # A corner: the ring lies in the plane between both pieces, stretched across the bend
        # so that the tube keeps its width (a miter).
        bend = after - before
        bend -= bend.dot(tangent) * tangent
        axis = bend.normalized() if bend.length > 1e-9 else None
        stretch = 1.0 / max(tangent.dot(after), 0.25) - 1.0
        ring = []
        for c, s in circle:
            offset = c * normal + s * side
            if axis is not None:
                offset += stretch * offset.dot(axis) * axis
            ring.append(path[i] + radius * offset)
        rings.append(ring)
    along = [length / (2 * math.pi * radius) for length in lengths]
    mesh = _shape_mesh(name, rings, along, cyclic=cyclic, caps=not cyclic, sharp=sharp)
    ob = _shape_object(name, mesh, mat)
    if place is not None:
        ob.matrix_world = place
    return ob


def _ring_prism(bm, center, direction, outer, inner, length, segments):
    """A closed ring around the axis direction through center: outer and inner radius (inner 0:
    a disc), length along the axis. Its faces, the normals out."""
    import bmesh
    direction = Vector(direction).normalized()
    side = direction.orthogonal().normalized()
    other = direction.cross(side)
    circles = []
    for offset, radius in ((-0.5, outer), (0.5, outer), (0.5, inner), (-0.5, inner)):
        if radius <= 0:
            circles.append(None)
            continue
        middle = Vector(center) + direction * (offset * length)
        circles.append([bm.verts.new(middle + radius * (math.cos(2 * math.pi * k / segments) *
                                                         side + math.sin(2 * math.pi * k /
                                                                         segments) * other))
                        for k in range(segments)])
    faces = []
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
        low, high = circles[a], circles[b]
        if low is None and high is None:
            continue
        if low is None or high is None:
            ring = high if low is None else low
            faces.append(bm.faces.new(ring))
            continue
        for k in range(segments):
            k2 = (k + 1) % segments
            faces.append(bm.faces.new((low[k], low[k2], high[k2], high[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face in faces:
        face.smooth = True
    return faces


def pipe(name, points, radius, mat=None, bend=None, wall=0.0, flanges=False, segments=16):
    """A pipe along the points [(x, y, z), ...]: straight runs joined by round elbows of the
    bend radius (None: 3 * radius, as elbows are), unlike tube's corners. wall: hollow, open
    ends that thick; flanges: rings at its ends and where each elbow begins and ends. Returns
    it."""
    import bmesh
    points = [Vector(point) for point in points]
    points = [p for i, p in enumerate(points) if i == 0 or (p - points[i - 1]).length > 1e-9]
    if len(points) < 2:
        raise ValueError("pipe: two points or more, apart")
    if radius <= 0 or not 0 <= wall < radius:
        raise ValueError("pipe: radius over 0, wall 0 or more and under the radius")
    bend = 3.0 * radius if bend is None else bend
    if bend <= radius:
        raise ValueError("pipe: bend {:g} is no more than the radius {:g}: the inside of the "
                         "elbow would fold".format(bend, radius))
    # How much of the runs before and after each corner its elbow takes, per meter of bend.
    takes = [0.0] * len(points)
    for i in range(1, len(points) - 1):
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        if turn > math.radians(179):
            raise ValueError("pipe: at point {:d} it turns back on itself".format(i))
        takes[i] = math.tan(turn / 2)
    room = min(((points[i + 1] - points[i]).length / (takes[i] + takes[i + 1])
                for i in range(len(points) - 1) if takes[i] + takes[i + 1] > 0), default=None)
    if room is not None and bend > room + 1e-9:
        raise ValueError("pipe: the elbows of bend {:g} do not fit between the points: bend={:.3g} "
                         "fits".format(bend, room))
    path, joints = [points[0]], []
    for i in range(1, len(points) - 1):
        if takes[i] < 1e-6:
            path.append(points[i])
            continue
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        start = points[i] - a * (bend * takes[i])
        inward = (b - a * a.dot(b)).normalized()
        middle = start + inward * bend
        axis = a.cross(b).normalized()
        steps = max(2, math.ceil(turn / math.radians(7.5)))
        for k in range(steps + 1):
            path.append(middle + Matrix.Rotation(turn * k / steps, 3, axis) @ (start - middle))
        joints += [(path[-steps - 1], a), (path[-1], b)]
    path.append(points[-1])
    ob = tube(name, path, radius, mat, segments=segments, smooth=False)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if wall:
        # Open ends (the caps are the faces that are not smooth), then the wall inward.
        bmesh.ops.delete(bm, geom=[face for face in bm.faces if not face.smooth],
                         context='FACES_ONLY')
        shell = bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=wall)
        del shell
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if flanges:
        length = radius * 0.5
        ends = [(points[0], (points[1] - points[0]).normalized(), 1),
                (points[-1], (points[-1] - points[-2]).normalized(), -1)]
        for point, direction, inward in ends:
            _ring_prism(bm, point + direction * (inward * length / 2), direction, radius * 1.7,
                        radius, length, segments)
        for point, direction in joints:
            _ring_prism(bm, point, direction, radius * 1.7, radius, length, segments)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def array(ob, count, offset=(1, 0, 0), relative=True, merge=False):
    """The Array modifier: count copies in a row, each `offset` further, in sizes of the object
    (relative) or in meters. merge: copies that touch are welded into one mesh."""
    if isinstance(offset, (int, float)):
        offset = (offset, 0, 0)
    mod = modifier(ob, "ARRAY", count=count, use_relative_offset=relative,
                   use_constant_offset=not relative, use_merge_vertices=merge)
    if relative:
        mod.relative_offset_displace = offset
    else:
        mod.constant_offset_displace = offset
    return mod


def mirror(ob, axis="X", bisect=False):
    """The Mirror modifier across the planes of the object's origin on the axes ("X", "XY",
    "XYZ"). bisect: the mesh is cut at the plane first, so a half that reaches across does not
    show twice."""
    axes = axis.upper()
    if not axes or any(letter not in "XYZ" for letter in axes):
        raise ValueError("axis is one or more of X Y Z, as 'X' or 'XY'")
    flags = tuple(letter in axes for letter in "XYZ")
    return modifier(ob, "MIRROR", use_axis=flags,
                    use_bisect_axis=flags if bisect else (False, False, False))


# -----------------------------------------------------------------------------
# Detail: the modifiers an agent reaches for most, with sizes in meters in the world

# Faces a modifier may make at most: more stalls every look and render of the scene.
FACES_MAX = 2000000


def _modifier_mesh(ob, what):
    """The mesh object of an object or a name; else one line on how it becomes one."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("{:s}: {:s} is a {:s}, not a mesh: op('object.convert', {!r}, "
                         "target='MESH') makes it one".format(what, ob.name, ob.type, ob.name))
    return ob


def _uneven(values):
    sizes = [abs(value) for value in values]
    return max(sizes) - min(sizes) > 1e-6 * max(sizes)


def _world_scale(ob, what):
    """The one factor from the object's own units to meters in the world. A scale that differs
    by axis is applied to its mesh first where that changes nothing else (its own mesh, no
    children, no animation): a width in the modifier would else differ by axis."""
    if _uneven(ob.matrix_world.to_scale()) and _uneven(ob.scale):
        keys = ob.animation_data is not None and ob.animation_data.action is not None
        if ob.data.users == 1 and not ob.children and not keys:
            ob.data.transform(Matrix.Diagonal([abs(c) for c in ob.scale]).to_4x4(),
                              shape_keys=True)
            ob.scale = [math.copysign(1.0, c) for c in ob.scale]
            bpy.context.view_layer.update()
    scale = ob.matrix_world.to_scale()
    if _uneven(scale):
        raise ValueError("{:s}: {:s} is scaled unevenly ({:s}), the {:s} would differ by axis: "
                         "apply(ob) first".format(what, ob.name, ", ".join(
                             "{:.3g}".format(c) for c in scale), what))
    return abs(scale[0])


def _shown_without(ob, kind):
    """(faces, triangles, area in its own units) of the mesh the object shows without the
    modifier of `kind` that modifier() names and sets again."""
    mod = ob.modifiers.get(bpy.types.Modifier.bl_rna.properties["type"].enum_items[kind].name)
    shown = mod.show_viewport if mod is not None else None
    if mod is not None:
        mod.show_viewport = False
    try:
        evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        polygons = evaluated.data.polygons
        return (len(polygons), sum(len(p.vertices) - 2 for p in polygons),
                sum(p.area for p in polygons))
    finally:
        if mod is not None:
            mod.show_viewport = shown


def bevel(ob, width=None, segments=3, angle=30):
    """Round the edges sharper than `angle` degrees: a Bevel modifier. width in meters in the
    world, None: 5 % of the thinnest side of the object. Smooth shading with hardened normals:
    the bevels look round, the flat sides stay flat. Returns the modifier."""
    ob = _modifier_mesh(ob, "bevel")
    if not isinstance(segments, int) or segments < 1:
        raise ValueError("bevel: segments is a whole number of 1 or more, not {!r}".format(
            segments))
    if not 0 < angle <= 180:
        raise ValueError("bevel: angle is in degrees, over 0 up to 180, not {!r}".format(angle))
    scale = _world_scale(ob, "bevel")
    if width is None:
        sides = [side for side in ob.dimensions if side > 1e-6]
        if not sides:
            raise ValueError("bevel: {:s} has no size, give the width".format(ob.name))
        width = 0.05 * min(sides)
    if width <= 0:
        raise ValueError("bevel: width is in meters, over 0, not {!r}".format(width))
    ob.data.shade_smooth()
    return modifier(ob, "BEVEL", width=width / scale, segments=segments, limit_method='ANGLE',
                    angle_limit=math.radians(angle), harden_normals=True)


def solidify(ob, thickness=0.02, offset=-1, even=True):
    """Give a surface a thickness in meters: a Solidify modifier. offset -1: it grows behind the
    normals (inward on a closed shape), 1 in front, 0 both ways. even: the same thickness at
    corners. Returns the modifier."""
    ob = _modifier_mesh(ob, "solidify")
    if not thickness:
        raise ValueError("solidify: thickness 0 adds nothing")
    if not -1 <= offset <= 1:
        raise ValueError("solidify: offset is -1 to 1, not {!r}".format(offset))
    scale = _world_scale(ob, "solidify")
    return modifier(ob, "SOLIDIFY", thickness=thickness / scale, offset=offset,
                    use_even_offset=even, use_quality_normals=True)


def subdivide(ob, levels=2, simple=False, render=None):
    """Smoother: a Subdivision Surface modifier, `levels` in the viewport and `render` (None: the
    same) in renders, each level four times the faces. simple: the faces split, the shape kept.
    Smooth shading unless simple. Past FACES_MAX: an error that names the level that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "subdivide")
    render = levels if render is None else render
    for value in (levels, render):
        if not isinstance(value, int) or not 0 <= value <= 6:
            raise ValueError("subdivide: levels are 0 to 6, not {!r}".format(value))
    faces = max(1, _shown_without(ob, "SUBSURF")[0])
    top = max(levels, render)
    if faces * 4 ** top > FACES_MAX:
        fits = max(0, int(math.floor(math.log(FACES_MAX / faces, 4))))
        raise ValueError("subdivide: {:d} faces at level {:d} make {:d}, over {:d}: level {:d} "
                         "fits".format(faces, top, faces * 4 ** top, FACES_MAX, fits))
    if not simple:
        ob.data.shade_smooth()
    return modifier(ob, "SUBSURF", levels=levels, render_levels=render,
                    subdivision_type='SIMPLE' if simple else 'CATMULL_CLARK')


def decimate(ob, ratio=None, faces=None):
    """Fewer faces, the shape kept as far as it goes: a Decimate modifier (collapse). ratio: the
    share of the triangles kept (0.1: a tenth), or faces: about that many triangles. Returns the
    modifier; its face_count says how many faces it shows."""
    ob = _modifier_mesh(ob, "decimate")
    if (ratio is None) == (faces is None):
        raise ValueError("decimate: give ratio (0.1 keeps a tenth) or faces (about so many), "
                         "one of them")
    if faces is not None:
        if faces < 4:
            raise ValueError("decimate: faces is 4 or more, not {!r}".format(faces))
        ratio = min(1.0, faces / max(1, _shown_without(ob, "DECIMATE")[1]))
    if not 0 < ratio <= 1:
        raise ValueError("decimate: ratio is over 0 and up to 1, not {!r}".format(ratio))
    mod = modifier(ob, "DECIMATE", decimate_type='COLLAPSE', ratio=ratio)
    # Its face_count is set when the object is evaluated.
    bpy.context.evaluated_depsgraph_get()
    return mod


def remesh(ob, voxel=None, smooth=True):
    """One closed surface of even faces: a Remesh modifier (voxels). Joins overlapping parts into
    one shell, gives a shape faces to sculpt or decimate. voxel: the size of the faces in meters,
    None: 1/64 of the longest side. Past FACES_MAX: an error that names a voxel that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "remesh")
    scale = _world_scale(ob, "remesh")
    if voxel is None:
        voxel = max(ob.dimensions) / 64.0
    if voxel <= 0:
        raise ValueError("remesh: voxel is in meters, over 0, not {!r}".format(voxel))
    area = _shown_without(ob, "REMESH")[2] * scale * scale
    estimate = area / (voxel * voxel)
    if estimate > FACES_MAX:
        raise ValueError("remesh: voxel {:.3g} m makes about {:d} faces, over {:d}: voxel={:.3g} "
                         "fits".format(voxel, int(estimate), FACES_MAX,
                                       1.05 * math.sqrt(area / FACES_MAX)))
    return modifier(ob, "REMESH", mode='VOXEL', voxel_size=voxel / scale, adaptivity=0.0,
                    use_smooth_shade=smooth)


# -----------------------------------------------------------------------------
# Parts: things built of a few numbers that scenes need again and again

# The walls of room(): the axis along the wall, the side of the room it is on.
_ROOM_SIDES = {"N": (0, 1), "S": (0, -1), "E": (1, 1), "W": (1, -1)}


def _box_mesh(name, low, high):
    """A closed box mesh from corner low to corner high, normals out."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    return data


def _room_openings(kind, openings, width, depth, height, wall):
    """[(low, high)] of the boxes that cut the openings, in the room's own space, checked."""
    boxes = []
    for number, opening in enumerate(openings, 1):
        try:
            side, along, wide, high, *rest = opening
        except (TypeError, ValueError):
            raise ValueError("room: {:s} {:d} is (side, along, width, height{:s}), not {!r}"
                             .format(kind, number, ", sill" if kind == "window" else "",
                                     opening)) from None
        side = str(side).upper()
        if side not in _ROOM_SIDES:
            raise ValueError("room: {:s} {:d}: side is N, S, E or W (+y, -y, +x, -x), not {!r}"
                             .format(kind, number, opening[0]))
        sill = (rest[0] if rest else 0.9) if kind == "window" else 0.0
        axis, sign = _ROOM_SIDES[side]
        length = depth if axis else width
        if wide <= 0 or high <= 0 or abs(along) + wide / 2 > length / 2 - 0.01:
            raise ValueError("room: {:s} {:d} on {:s}: {:g} m wide at {:g} from the middle does "
                             "not fit the wall, {:g} m long inside".format(
                                 kind, number, side, wide, along, length))
        if sill < 0 or sill + high > height - 0.01:
            raise ValueError("room: {:s} {:d} on {:s}: {:g} m up to {:g} m reaches the top of the "
                             "wall, {:g} m".format(kind, number, side, sill, sill + high, height))
        middle = (depth if axis == 0 else width) / 2 + wall / 2
        lo, hi = [0.0, 0.0, sill - (0.1 if sill == 0 else 0.0)], [0.0, 0.0, sill + high]
        across = 1 - axis
        lo[axis], hi[axis] = along - wide / 2, along + wide / 2
        lo[across], hi[across] = sign * middle - wall, sign * middle + wall
        boxes.append((tuple(lo), tuple(hi)))
    return boxes


def room(width=4.0, depth=4.0, height=2.6, wall=0.15, doors=(), windows=(), mat=None,
         floor=True, ceiling=False, name="Room", loc=(0, 0, 0)):
    """Four walls round a space width (x) by depth (y) meters inside, height high and wall thick,
    standing on loc (the floor's top). doors [(side, along, width, height)], windows [(side,
    along, width, height, sill)] (sill 0.9 left out) are cut through: side N S E W is the wall
    at +y -y +x -x, along the place from the middle of that wall (x on N and S, y on E and W).
    floor and ceiling: True, False or a material of their own. Returns the walls; the floor and
    ceiling are their children."""
    if min(width, depth, height, wall) <= 0:
        raise ValueError("room: width, depth, height and wall are meters over 0")
    cuts = (_room_openings("door", doors, width, depth, height, wall) +
            _room_openings("window", windows, width, depth, height, wall))
    w, d = width / 2, depth / 2
    outer = [(-w - wall, -d - wall), (w + wall, -d - wall), (w + wall, d + wall),
             (-w - wall, d + wall)]
    walls = extrude(name, [outer, [(-w, -d), (w, -d), (w, d), (-w, d)]], height, mat)
    for number, (low, high) in enumerate(cuts):
        cutter = bpy.data.objects.new("{:s} Cut {:d}".format(name, number),
                                      _box_mesh("{:s} Cut {:d}".format(name, number), low, high))
        bpy.context.collection.objects.link(cutter)
        boolean(walls, cutter, apply=True)
    walls.location = loc
    for part, given, z in (("Floor", floor, (-0.05, 0.0)), ("Ceiling", ceiling,
                                                            (height, height + 0.05))):
        old = bpy.data.objects.get("{:s} {:s}".format(name, part))
        if not given:
            if old is not None:
                _remove([old])
            continue
        slab = extrude("{:s} {:s}".format(name, part), outer, z[1] - z[0],
                       mat if given is True else given, loc=(loc[0], loc[1], loc[2] + z[0]))
        parent(slab, walls)
    return walls


def stairs(steps=10, width=1.0, rise=0.18, run=0.28, mat=None, name="Stairs", loc=(0, 0, 0),
           rot_z=0):
    """A solid flight of stairs up along +y from loc, width wide (x, centered): steps steps,
    each rise high and run deep; the top at steps * rise, steps * run long. rot_z turns it
    (degrees). Returns it."""
    if not isinstance(steps, int) or steps < 1:
        raise ValueError("stairs: steps is a whole number of 1 or more, not {!r}".format(steps))
    if min(width, rise, run) <= 0:
        raise ValueError("stairs: width, rise and run are meters over 0")
    profile = [(0.0, 0.0)]
    for step in range(steps):
        profile += [(step * run, (step + 1) * rise), ((step + 1) * run, (step + 1) * rise)]
    profile.append((steps * run, 0.0))
    # The side view in x, y pushed along z, then turned: x the width, y forward, z up.
    ob = extrude(name, profile, width, mat, loc=loc, rot=(0, 0, rot_z))
    ob.data.transform(Matrix(((0, 0, 1, -width / 2), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    ob.data.update()
    return ob


def _noise_at(point, offset, octaves, roughness):
    """Fractal noise -1 to 1 at a point: octaves of Perlin noise, each twice as fine and
    `roughness` as strong as the one before."""
    from mathutils import noise
    value = total = 0.0
    amplitude = 1.0
    for octave in range(octaves):
        value += amplitude * noise.noise(point * (2.0 ** octave) + offset)
        total += amplitude
        amplitude *= roughness
    return value / total


def terrain(size=20.0, height=2.0, seed=0, detail=64, roughness=0.5, mat=None, name="Terrain",
            loc=(0, 0, 0)):
    """Rolling ground: a grid size by size meters of detail by detail squares, centered on loc,
    raised by fractal noise from 0 to height. seed: another landscape; roughness 0 to 1: smooth
    hills to rugged ones. UVs, smooth shading. Returns it."""
    if not isinstance(detail, int) or not 1 <= detail <= 512:
        raise ValueError("terrain: detail is 1 to 512 squares a side, not {!r}".format(detail))
    if not 0 <= roughness <= 1:
        raise ValueError("terrain: roughness is 0 to 1, not {!r}".format(roughness))
    if size <= 0 or height < 0:
        raise ValueError("terrain: size over 0, height 0 or more")
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    count = detail + 1
    # About four hills across, whatever the size.
    points = [(size * (i / detail - 0.5), size * (j / detail - 0.5))
              for j in range(count) for i in range(count)]
    values = [_noise_at(Vector((x, y, 0.0)) * (4.0 / size), offset, 6, roughness)
              for x, y in points]
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    verts = [(x, y, height * (value - low) / span) for (x, y), value in zip(points, values)]
    faces = [(j * count + i, j * count + i + 1, (j + 1) * count + i + 1, (j + 1) * count + i)
             for j in range(detail) for i in range(detail)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    layer = data.uv_layers.new(name="UVMap")
    corners = [0] * len(data.loops)
    data.loops.foreach_get("vertex_index", corners)
    layer.data.foreach_set("uv", [c for index in corners for c in (
        (index % count) / detail, (index // count) / detail)])
    data.update()
    data.shade_smooth()
    return _shape_object(name, data, mat, loc)


def rock(size=1.0, seed=0, detail=3, roughness=0.4, mat=None, name="Rock", loc=(0, 0, 0)):
    """A stone: a sphere of `detail` (1 to 5) subdivisions dented by noise (roughness 0 to 1),
    squashed, with a flat base; size meters at its longest side, its lowest point at loc so it
    lies on the ground there. seed: another stone. Returns it."""
    import bmesh
    if not isinstance(detail, int) or not 1 <= detail <= 5:
        raise ValueError("rock: detail is 1 to 5, not {!r}".format(detail))
    if not 0 <= roughness <= 1:
        raise ValueError("rock: roughness is 0 to 1, not {!r}".format(roughness))
    if size <= 0:
        raise ValueError("rock: size is meters over 0, not {!r}".format(size))
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    stretch = Vector((1.0, rng.uniform(0.7, 1.0), rng.uniform(0.5, 0.8)))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=detail, radius=1.0)
    for vert in bm.verts:
        normal = vert.co.normalized()
        dent = _noise_at(normal * 1.5, offset, 4, 0.5)
        vert.co = normal * (1.0 + 0.9 * roughness * dent)
        vert.co = Vector([c * s for c, s in zip(vert.co, stretch)])
    # Chipped: a few flat faces where planes cut it off, the base one of them.
    cuts = [(Vector((0.0, 0.0, -1.0)), 0.7)] + [
        (Vector([rng.gauss(0.0, 1.0) for _axis in range(3)]).normalized(),
         rng.uniform(0.75, 0.92)) for _cut in range(3 + detail)]
    for normal, keep in cuts:
        reach = max(vert.co.dot(normal) for vert in bm.verts)
        plane = keep * reach
        for vert in bm.verts:
            over = vert.co.dot(normal) - plane
            if over > 0:
                vert.co -= normal * over
    low = Vector([min(vert.co[i] for vert in bm.verts) for i in range(3)])
    high = Vector([max(vert.co[i] for vert in bm.verts) for i in range(3)])
    factor = size / max(high - low)
    middle = (low + high) / 2
    for vert in bm.verts:
        vert.co = Vector(((vert.co.x - middle.x) * factor, (vert.co.y - middle.y) * factor,
                          (vert.co.z - low.z) * factor))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    _smooth(data, 40)
    return _shape_object(name, data, mat, loc)


def _taper(bm, path, start, end, segments=8):
    """A closed tube in bm along path (Vectors) whose radius goes from start to end. Its faces,
    the normals out."""
    import bmesh
    count = len(path)
    rings, normal, before = [], None, None
    for i, point in enumerate(path):
        ahead = (path[min(i + 1, count - 1)] - path[max(i - 1, 0)]).normalized()
        if normal is None:
            normal = ahead.orthogonal().normalized()
        else:
            normal = before.rotation_difference(ahead) @ normal
            normal = (normal - normal.dot(ahead) * ahead).normalized()
        before = ahead
        side = ahead.cross(normal)
        radius = start + (end - start) * i / (count - 1)
        rings.append([bm.verts.new(point + radius * (math.cos(2 * math.pi * k / segments) *
                                                     normal + math.sin(2 * math.pi * k /
                                                                       segments) * side))
                      for k in range(segments)])
    faces = [bm.faces.new((low[k], low[(k + 1) % segments], high[(k + 1) % segments], high[k]))
             for low, high in zip(rings, rings[1:]) for k in range(segments)]
    faces += [bm.faces.new(rings[0]), bm.faces.new(rings[-1])]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _blob(bm, center, radius, rng, offset, flat=0.8):
    """A dented sphere (a clump of leaves) in bm. Its faces."""
    import bmesh
    made = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    turn = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    for vert in made["verts"]:
        normal = vert.co.normalized()
        size = radius * (1.0 + 0.25 * _noise_at(normal * 1.7 + turn, offset, 3, 0.5))
        vert.co = Vector(center) + Vector((normal.x * size, normal.y * size,
                                           normal.z * size * flat))
    faces = list({face for vert in made["verts"] for face in vert.link_faces})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def plant(height=4.0, kind="leafy", seed=0, bark=None, leaves=None, name="Tree",
          loc=(0, 0, 0)):
    """A tree height meters tall standing on loc: kind "leafy" (a trunk, branches and clumps of
    leaves) or "pine" (a trunk in tiers of cones). One object, two materials: bark and leaves
    (None: brown and green). seed: another tree. Returns it. Not tree(): `tree` is the name
    code gives a node tree (mat, tree = material(...))."""
    import bmesh
    if kind not in ("leafy", "pine"):
        raise ValueError("plant: kind is \"leafy\" or \"pine\", not {!r}".format(kind))
    if height <= 0:
        raise ValueError("plant: height is meters over 0, not {!r}".format(height))
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    bark = _mat(bark) if bark is not None else pbr("Tree bark", "#5b4030", roughness=0.9)
    leaves = _mat(leaves) if leaves is not None else pbr(
        "Tree leaves" if kind == "leafy" else "Pine needles",
        "#4f7f35" if kind == "leafy" else "#2f5a3a", roughness=0.8)
    bm = bmesh.new()
    crown = []

    def bent(start, direction, length, pieces, droop=0.0, wobble=0.08):
        """Points from start along direction, each a little off, bending up or down."""
        points, here = [Vector(start)], Vector(start)
        direction = Vector(direction).normalized()
        for _piece in range(pieces):
            off = Vector([rng.gauss(0.0, wobble) for _axis in range(3)])
            direction = (direction + off + Vector((0.0, 0.0, droop))).normalized()
            here = here + direction * (length / pieces)
            points.append(here)
        return points

    if kind == "leafy":
        base = height / 28
        trunk = bent((0, 0, 0), (0, 0, 1), height * 0.62, 6, wobble=0.04)
        _taper(bm, trunk, base, base * 0.5, 10)
        crown += _blob(bm, trunk[-1] + Vector((0, 0, height * 0.12)), height * 0.24, rng, offset)
        count = rng.randint(4, 6)
        for i in range(count):
            at = rng.uniform(0.55, 0.95)
            index = at * (len(trunk) - 1)
            low = int(index)
            start = trunk[low].lerp(trunk[min(low + 1, len(trunk) - 1)], index - low)
            turn = 2 * math.pi * (i + rng.uniform(-0.3, 0.3)) / count
            rise = math.radians(rng.uniform(30, 55))
            direction = Vector((math.cos(turn) * math.cos(rise), math.sin(turn) * math.cos(rise),
                                math.sin(rise)))
            branch = bent(start, direction, height * rng.uniform(0.22, 0.32), 3, 0.05)
            _taper(bm, branch, base * 0.45, base * 0.15, 6)
            crown += _blob(bm, branch[-1], height * rng.uniform(0.13, 0.18), rng, offset)
    else:
        base = height / 35
        trunk = bent((0, 0, 0), (0, 0, 1), height * 0.9, 5, wobble=0.02)
        _taper(bm, trunk, base, base * 0.3, 8)
        tiers = 5
        for i in range(tiers):
            share = i / (tiers - 1)
            radius = height * (0.33 - 0.2 * share) * rng.uniform(0.9, 1.1)
            depth = height * (0.34 - 0.1 * share)
            bottom = height * (0.18 + 0.56 * share) if i < tiers - 1 else height - depth
            made = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius,
                                         radius2=0.0, depth=depth)
            middle = trunk[0].lerp(trunk[-1], min(1.0, (bottom + depth / 2) / (height * 0.9)))
            spin = Matrix.Rotation(rng.uniform(0, math.pi), 3, 'Z')
            for vert in made["verts"]:
                # The rim of each tier a little uneven.
                if vert.co.z < 0:
                    vert.co.x *= rng.uniform(0.85, 1.1)
                    vert.co.y *= rng.uniform(0.85, 1.1)
                    vert.co.z -= depth * rng.uniform(0.0, 0.08)
                vert.co = spin @ vert.co + Vector((middle.x, middle.y, bottom + depth / 2))
            faces = list({face for vert in made["verts"] for face in vert.link_faces})
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            crown += faces
    for face in crown:
        face.material_index = 1
    for face in bm.faces:
        face.smooth = face.material_index == 1 or len(face.verts) == 4
    # Exactly that tall, the base at 0.
    low = min(vert.co.z for vert in bm.verts)
    high = max(vert.co.z for vert in bm.verts)
    factor = height / (high - low)
    for vert in bm.verts:
        vert.co = Vector((vert.co.x * factor, vert.co.y * factor, (vert.co.z - low) * factor))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(bark)
    data.materials.append(leaves)
    return _shape_object(name, data, None, loc)


# The kinds of furniture(): width (x), depth (y), height (z) in meters, as they are sold.
FURNITURE = {
    "table": (1.6, 0.9, 0.75), "desk": (1.4, 0.7, 0.75), "chair": (0.45, 0.5, 0.9),
    "stool": (0.4, 0.4, 0.65), "shelf": (0.8, 0.3, 1.8), "bed": (1.6, 2.1, 0.9),
    "sofa": (2.0, 0.9, 0.85), "cabinet": (0.8, 0.45, 0.9), "lamp": (0.4, 0.4, 1.6)}


def _block(bm, low, high, soft=False):
    """A box from corner low to corner high in bm; soft ones get the second material."""
    import bmesh
    low, high = Vector(low), Vector(high)
    made = bmesh.ops.create_cube(bm, size=1.0)
    for vert in made["verts"]:
        vert.co = Vector([lo + (c + 0.5) * (hi - lo) for c, lo, hi in zip(vert.co, low, high)])
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = 1 if soft else 0


def _round(bm, bottom, radius, height, top_radius=None, soft=False, segments=24):
    """A cylinder (a cone part with top_radius) standing on the point bottom in bm."""
    import bmesh
    top_radius = radius if top_radius is None else top_radius
    made = bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                                 radius2=top_radius, depth=height)
    for vert in made["verts"]:
        vert.co += Vector(bottom) + Vector((0.0, 0.0, height / 2))
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = 1 if soft else 0
        face.smooth = len(face.verts) == 4


def _legs(bm, w, d, top, size, inset):
    """Four square legs from the floor up to top, inset from the corners."""
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset - size / 2), sy * (d / 2 - inset - size / 2)
            _block(bm, (x - size / 2, y - size / 2, 0), (x + size / 2, y + size / 2, top))


def _furniture_parts(bm, kind, w, d, h):
    """The parts of a piece of furniture, its floor at z 0, its front toward -y."""
    if kind == "table":
        _block(bm, (-w / 2, -d / 2, h - 0.04), (w / 2, d / 2, h))
        _legs(bm, w, d, h - 0.04, 0.06, 0.05)
        for sy in (-1, 1):
            y = sy * (d / 2 - 0.08)
            _block(bm, (-w / 2 + 0.11, y - 0.01, h - 0.12), (w / 2 - 0.11, y + 0.01, h - 0.04))
    elif kind == "desk":
        _block(bm, (-w / 2, -d / 2, h - 0.03), (w / 2, d / 2, h))
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.0125)
            _block(bm, (x - 0.0125, -d / 2 + 0.02, 0), (x + 0.0125, d / 2 - 0.02, h - 0.03))
        _block(bm, (-w / 2 + 0.025, d / 2 - 0.06, h * 0.35), (w / 2 - 0.025, d / 2 - 0.04,
                                                             h - 0.03))
    elif kind == "chair":
        seat = min(0.45, h * 0.5)
        _block(bm, (-w / 2, -d / 2, seat - 0.04), (w / 2, d / 2, seat))
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.04)
            _block(bm, (x - 0.02, -d / 2 + 0.02, 0), (x + 0.02, -d / 2 + 0.06, seat - 0.04))
            _block(bm, (x - 0.02, d / 2 - 0.06, 0), (x + 0.02, d / 2 - 0.02, h))
        _block(bm, (-w / 2 + 0.06, d / 2 - 0.05, seat + (h - seat) * 0.45),
               (w / 2 - 0.06, d / 2 - 0.03, h - 0.02))
    elif kind == "stool":
        _round(bm, (0, 0, h - 0.04), min(w, d) / 2, 0.04)
        _legs(bm, w * 0.8, d * 0.8, h - 0.04, 0.035, 0.0)
        span = min(w, d) * 0.8 - 0.035
        for sx in (-1, 1):
            x = sx * (span / 2)
            _block(bm, (x - 0.01, -span / 2, h * 0.3), (x + 0.01, span / 2, h * 0.3 + 0.025))
    elif kind == "shelf":
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.01)
            _block(bm, (x - 0.01, -d / 2, 0), (x + 0.01, d / 2, h))
        boards = 5
        for i in range(boards):
            z = 0.06 + (h - 0.08) * i / (boards - 1)
            _block(bm, (-w / 2 + 0.02, -d / 2, z), (w / 2 - 0.02, d / 2 - 0.006, z + 0.02))
        _block(bm, (-w / 2 + 0.02, -d / 2 + 0.01, 0), (w / 2 - 0.02, -d / 2 + 0.03, 0.06))
        _block(bm, (-w / 2 + 0.02, d / 2 - 0.006, 0.06), (w / 2 - 0.02, d / 2, h))
    elif kind == "bed":
        _legs(bm, w, d, 0.15, 0.06, 0.02)
        _block(bm, (-w / 2, -d / 2, 0.15), (w / 2, d / 2 - 0.06, 0.32))
        _block(bm, (-w / 2 + 0.02, -d / 2 + 0.02, 0.32), (w / 2 - 0.02, d / 2 - 0.08, 0.52),
               soft=True)
        _block(bm, (-w / 2, d / 2 - 0.06, 0), (w / 2, d / 2, h))
        for sx in ((-1, 1) if w > 1.2 else (0,)):
            x = sx * w / 4 if sx else 0.0
            size = w / 2 - 0.12 if sx else w - 0.2
            _block(bm, (x - size / 2, d / 2 - 0.5, 0.52), (x + size / 2, d / 2 - 0.12, 0.62),
                   soft=True)
    elif kind == "sofa":
        _legs(bm, w, d, 0.08, 0.05, 0.05)
        _block(bm, (-w / 2, -d / 2, 0.08), (w / 2, d / 2, 0.38))
        for sx in (-1, 1):
            _block(bm, (sx * w / 2 - (0.18 if sx > 0 else 0), -d / 2, 0.38),
                   (sx * w / 2 + (0.18 if sx < 0 else 0), d / 2, 0.62), soft=True)
        inner = w - 0.36
        for i in range(2):
            x0 = -inner / 2 + i * inner / 2
            _block(bm, (x0 + 0.005, -d / 2 + 0.02, 0.38), (x0 + inner / 2 - 0.005, d / 2 - 0.22,
                                                            0.52), soft=True)
        _block(bm, (-inner / 2, d / 2 - 0.22, 0.38), (inner / 2, d / 2, h), soft=True)
    elif kind == "cabinet":
        front = -d / 2 + 0.045
        _block(bm, (-w / 2 + 0.03, front + 0.03, 0), (w / 2 - 0.03, d / 2 - 0.02, 0.08))
        _block(bm, (-w / 2, front, 0.08), (w / 2, d / 2, h))
        for sx in (-1, 1):
            x0, x1 = (0.0015, w / 2) if sx > 0 else (-w / 2, -0.0015)
            _block(bm, (x0, front - 0.02, 0.085), (x1, front, h - 0.005))
            x = sx * 0.05
            _block(bm, (x - 0.006, -d / 2, h * 0.55), (x + 0.006, front - 0.02, h * 0.75))
    elif kind == "lamp":
        _round(bm, (0, 0, 0), min(w, d) * 0.45, 0.03)
        _round(bm, (0, 0, 0.03), 0.012, h - 0.03 - 0.25, segments=12)
        _round(bm, (0, 0, h - 0.28), min(w, d) / 2, 0.28, min(w, d) * 0.3, soft=True)


def furniture(kind=None, mat=None, soft=None, name=None, loc=(0, 0, 0), rot_z=0, width=None,
              depth=None, height=None):
    """A piece of furniture of its usual size (width x, depth y, height z: FURNITURE), its
    front toward -y, standing on loc, turned by rot_z degrees. kind: table desk chair stool
    shelf bed sofa cabinet lamp; furniture() alone: {kind: size}. width, depth, height: other
    sizes. mat: the hard parts (None: wood), soft: cushions, mattress, shade (None: fabric).
    One object of closed boxes, edges rounded a little. Returns it."""
    if kind is None:
        return dict(FURNITURE)
    if kind not in FURNITURE:
        import difflib
        close = difflib.get_close_matches(str(kind), FURNITURE, 1)
        raise ValueError("furniture: no kind {!r}{:s}; kinds: {:s}".format(
            kind, " (" + close[0] + "?)" if close else "", " ".join(FURNITURE)))
    import bmesh
    w, d, h = (given if given is not None else usual for given, usual in zip(
        (width, depth, height), FURNITURE[kind]))
    if min(w, d, h) <= 0.1:
        raise ValueError("furniture: width, depth and height are meters over 0.1")
    mat = _mat(mat) if mat is not None else pbr("Wood", "#8a5a35", roughness=0.55)
    soft = _mat(soft) if soft is not None else pbr("Fabric", "#8c96a3", roughness=1.0)
    bm = bmesh.new()
    _furniture_parts(bm, kind, w, d, h)
    name = name or kind.capitalize()
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(mat)
    data.materials.append(soft)
    ob = _shape_object(name, data, None, loc, (0, 0, rot_z))
    bevel(ob, width=0.004, segments=2)
    return ob


def _hex(color):
    """#rrggbb of a linear color (as Blender keeps them)."""
    def srgb(value):
        value = min(max(value, 0.0), 1.0)
        return value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
    return "#" + "".join("{:02x}".format(round(255 * srgb(c))) for c in color[:3])


def from_svg(path, depth=0.05, size=1.0, mat=None, name=None, mesh=False, loc=(0, 0, 0),
             rot=(90, 0, 0)):
    """A logo or drawing from an SVG file: its filled shapes as one curve object, size meters
    across its longer side, depth thick, centered on loc and standing like text() (rot, read
    from -Y). Its colors become materials "SVG #rrggbb" unless mat gives one for all. mesh:
    a mesh object. Returns it."""
    import addon_utils
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.isfile(path):
        raise ValueError("from_svg: no file {:s}".format(path))
    if size <= 0 or depth < 0:
        raise ValueError("from_svg: size over 0, depth 0 or more")
    mat = _mat(mat)
    _object_mode()
    if not addon_utils.check("io_curve_svg")[1]:
        addon_utils.enable("io_curve_svg", default_set=False)
    before = set(bpy.data.objects)
    materials, collections = set(bpy.data.materials), set(bpy.data.collections)
    bpy.ops.import_curve.svg(filepath=path)
    made = [ob for ob in bpy.data.objects if ob not in before]
    shapes = [ob for ob in made if ob.type == 'CURVE' and ob.data.splines]
    # By name: join removes the objects it joins, reading one of them then fails.
    made = [ob.name for ob in made]
    new_materials = [m.name for m in bpy.data.materials if m not in materials]
    try:
        if not shapes:
            raise ValueError("from_svg: no filled shapes in {:s}".format(path))
        # One material per color, the same one when the logo comes again.
        for ob in shapes:
            for slot in ob.material_slots:
                if slot.material is None:
                    continue
                if mat is not None:
                    slot.material = mat
                    continue
                wanted = "SVG " + _hex(slot.material.diffuse_color)
                found = bpy.data.materials.get(wanted)
                if found is None:
                    slot.material.name = wanted
                else:
                    slot.material = found
        # Joined curves keep the materials of the first one only: each gets all of them, its
        # splines the index of their own, before.
        palette = list(dict.fromkeys(slot.material for ob in shapes for slot in ob.material_slots
                                     if slot.material is not None))
        for ob in shapes:
            own = [slot.material for slot in ob.material_slots]
            indices = [palette.index(own[spline.material_index])
                       if spline.material_index < len(own) and own[spline.material_index] in
                       palette else 0 for spline in ob.data.splines]
            ob.data.materials.clear()
            for material in palette:
                ob.data.materials.append(material)
            # After the materials: an index past the slots there are falls back to 0.
            for spline, index in zip(ob.data.splines, indices):
                spline.material_index = index
            ob.data.transform(ob.matrix_world)
            ob.matrix_world = Matrix()
        ob = join(shapes) if len(shapes) > 1 else shapes[0]
        made.remove(ob.name)
        data = ob.data
        points = [point.co for spline in data.splines for point in spline.bezier_points]
        points += [point.co.xyz for spline in data.splines for point in spline.points]
        low = Vector([min(p[i] for p in points) for i in range(2)])
        high = Vector([max(p[i] for p in points) for i in range(2)])
        middle, longest = (low + high) / 2, max(high - low)
        if longest <= 0:
            raise ValueError("from_svg: the shapes in {:s} have no size".format(path))
        data.transform(Matrix.Scale(size / longest, 4) @ Matrix.Translation(
            (-middle.x, -middle.y, 0.0)))
        # transform scales the radius of the points too, which scales the depth.
        for spline in data.splines:
            for point in list(spline.bezier_points) + list(spline.points):
                point.radius = 1.0
        data.dimensions = '2D'
        data.fill_mode = 'BOTH'
        data.extrude = depth / 2
        for collection in list(ob.users_collection):
            collection.objects.unlink(ob)
        bpy.context.collection.objects.link(ob)
        _replace(name or os.path.splitext(os.path.basename(path))[0], ob)
        ob.location = loc
        ob.rotation_euler = _radians(rot)
        if mesh:
            ob = _as_mesh(ob)
        return ob
    finally:
        _remove([bpy.data.objects[item] for item in made if item in bpy.data.objects])
        bpy.data.batch_remove([bpy.data.materials[m] for m in new_materials
                               if m in bpy.data.materials and bpy.data.materials[m].users == 0])
        bpy.data.batch_remove([c for c in bpy.data.collections if c not in collections and
                               not c.objects and not c.children])


def from_heightmap(image, size=20.0, height=2.0, detail=128, mat=None, name="Heightmap",
                   loc=(0, 0, 0)):
    """Ground from a picture: white high, black low. A grid size meters along the longer side
    of the picture (the other side as the picture is), detail squares along it, z 0 to height
    by the brightness there; UVs over the picture. image: a file or a loaded image. Returns
    it."""
    import numpy as np
    if not isinstance(detail, int) or not 1 <= detail <= 1024:
        raise ValueError("from_heightmap: detail is 1 to 1024 squares, not {!r}".format(detail))
    if size <= 0:
        raise ValueError("from_heightmap: size is meters over 0, not {!r}".format(size))
    loaded = None
    if isinstance(image, bpy.types.Image):
        picture = image
    else:
        path = os.path.abspath(os.path.expanduser(str(image)))
        if not os.path.isfile(path):
            raise ValueError("from_heightmap: no image file {:s}".format(path))
        picture = loaded = bpy.data.images.load(path, check_existing=False)
    try:
        width, tall = picture.size
        if not width or not tall:
            raise ValueError("from_heightmap: {:s} has no pixels".format(picture.name))
        pixels = np.empty(width * tall * 4, dtype=np.float32)
        picture.pixels.foreach_get(pixels)
    finally:
        if loaded is not None:
            bpy.data.images.remove(loaded)
    pixels = pixels.reshape(tall, width, 4)
    bright = pixels[:, :, 0] * 0.2126 + pixels[:, :, 1] * 0.7152 + pixels[:, :, 2] * 0.0722
    across = (detail, max(1, round(detail * tall / width))) if width >= tall else \
        (max(1, round(detail * width / tall)), detail)
    span = (size, size * tall / width) if width >= tall else (size * width / tall, size)
    us, vs = np.linspace(0.0, 1.0, across[0] + 1), np.linspace(0.0, 1.0, across[1] + 1)
    # Bilinear between the pixels: (0, 0) the middle of the first one, (1, 1) of the last.
    px, py = us * (width - 1), vs * (tall - 1)
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
    x1, y1 = np.minimum(x0 + 1, width - 1), np.minimum(y0 + 1, tall - 1)
    fx, fy = px - x0, py - y0
    top = bright[np.ix_(y0, x0)] * (1 - fx) + bright[np.ix_(y0, x1)] * fx
    bottom = bright[np.ix_(y1, x0)] * (1 - fx) + bright[np.ix_(y1, x1)] * fx
    values = top * (1 - fy)[:, None] + bottom * fy[:, None]
    count = across[0] + 1
    verts = [(span[0] * (u - 0.5), span[1] * (v - 0.5), height * float(values[j, i]))
             for j, v in enumerate(vs) for i, u in enumerate(us)]
    faces = [(j * count + i, j * count + i + 1, (j + 1) * count + i + 1, (j + 1) * count + i)
             for j in range(across[1]) for i in range(across[0])]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    layer = data.uv_layers.new(name="UVMap")
    corners = [0] * len(data.loops)
    data.loops.foreach_get("vertex_index", corners)
    layer.data.foreach_set("uv", [c for index in corners for c in (
        us[index % count], vs[index // count])])
    data.update()
    data.shade_smooth()
    return _shape_object(name, data, mat, loc)


# The node groups Blender ships with its data files (datafiles/assets), by file: {path: names}.
# Read once, when they are asked for.
_SHAPE_ASSETS = {}
# By the type of a group: the node that holds it in a tree, and the targets it goes on.
_SHAPE_GROUP_NODES = {
    "GeometryNodeTree": ("GeometryNodeGroup", "an object or a geometry node tree"),
    "ShaderNodeTree": ("ShaderNodeGroup", "a material, world or shader node tree"),
    "CompositorNodeTree": ("CompositorNodeGroup", "a scene or a compositor node tree")}


def _shape_assets():
    """{path: names of the node groups marked as assets} of the .blend files Blender ships."""
    if not _SHAPE_ASSETS:
        import glob
        root = bpy.utils.system_resource('DATAFILES', path="assets")
        for path in sorted(glob.glob(os.path.join(root, "**", "*.blend"), recursive=True)):
            with bpy.data.libraries.load(path, assets_only=True) as (source, _target):
                names = list(source.node_groups)
            if names:
                _SHAPE_ASSETS[path] = sorted(names)
    return _SHAPE_ASSETS


def _shape_kind(path):
    """The tree type of the groups of an asset file, by its name: geometry_nodes_essentials ...
    The groups say it themselves once loaded; this picks the file before."""
    stem = os.path.basename(path).lower()
    if "composit" in stem:
        return 'CompositorNodeTree'
    return 'ShaderNodeTree' if "shad" in stem else 'GeometryNodeTree'


def _shape_label(path):
    """The name of an asset file in the list: geometry_nodes_essentials.blend -> geometry."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return re.sub(r"_(nodes?|node_assets|assets|essentials)(?=_|$)", "", stem) or stem


def _shape_load(path, name):
    """Append the node group from the file. What comes with it (its inner groups) loses the
    asset mark and the fake user, so that it goes with the objects that use it (clear())."""
    before, libraries = set(bpy.data.node_groups), set(bpy.data.libraries)
    # recursive: an asset file can link groups of another one (the dynamics use Edge Length of
    # the essentials), those are appended too instead of staying linked to Blender's install.
    # reuse_local_id: the inner groups that two assets share are appended once.
    try:
        loading = bpy.data.libraries.load(path, assets_only=True, recursive=True,
                                          reuse_local_id=True)
    except TypeError:
        # Blender 4.x: neither. A group linked from another file of the install stays linked.
        loading = bpy.data.libraries.load(path, assets_only=True)
    with loading as (_source, target):
        target.node_groups = [name]
    group = target.node_groups[0]
    for new in set(bpy.data.node_groups) - before:
        if new.asset_data is not None:
            new.asset_clear()
        new.use_fake_user = False
    group["aif_essential"] = name
    # Appending leaves the files it read as libraries that nothing is linked from: entries in
    # the file that point into Blender's install.
    linked = {block.library for prop in bpy.data.bl_rna.properties if prop.type == 'COLLECTION'
              for block in getattr(bpy.data, prop.identifier) if getattr(block, "library", None)}
    for library in set(bpy.data.libraries) - libraries - linked:
        bpy.data.libraries.remove(library)
    return group


def _shape_inputs(group):
    """[(key, socket)] of the inputs of a group that take a value: key is its name in lower case
    with _ for spaces, as a keyword argument writes it. The geometry is what the group works on."""
    return [(item.name.lower().replace(" ", "_"), item) for item in group.interface.items_tree
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and
            item.socket_type != 'NodeSocketGeometry']


def _shape_fits(socket, value):
    """Whether the value is of the kind of the socket: two inputs of a group can have one name
    (Scale as a number and as a vector)."""
    kind = socket.socket_type.replace("NodeSocket", "")
    if isinstance(value, bpy.types.ID):
        # Object, Collection, Material, Image: the socket has the name of the type.
        return isinstance(value, getattr(bpy.types, kind, ()))
    if isinstance(value, str):
        return kind in ("String", "Menu", "Color")
    if isinstance(value, (int, float)):
        return kind in ("Float", "Int", "Bool")
    return kind in ("Vector", "Color", "Rotation")


def _shape_set(holder, group, inputs):
    """Set the inputs of a group by socket name on its modifier or group node."""
    import difflib
    sockets = _shape_inputs(group)
    for key, value in inputs.items():
        wanted = key.lower().replace(" ", "_")
        found = [socket for name, socket in sockets if name == wanted]
        if not found:
            close = difflib.get_close_matches(wanted, [name for name, _socket in sockets], 3)
            raise ValueError("{:s} has no input {:s}{:s}; inputs: {:s}".format(
                group.name, key, ", close: " + " ".join(close) if close else "",
                " ".join(dict.fromkeys(name for name, _socket in sockets))))
        socket = next((s for s in found if _shape_fits(s, value)), found[0])
        if socket.socket_type == 'NodeSocketColor' and (
                isinstance(value, str) or isinstance(value, (tuple, list)) and len(value) == 3):
            # Colors as everywhere in the kit: "#rrggbb" or sRGB (r, g, b).
            value = (*col(value), 1.0)
        if isinstance(holder, bpy.types.Node):
            found = next(s for s in holder.inputs if s.identifier == socket.identifier)
            found.default_value = value
        elif hasattr(holder, "properties"):
            # Blender 5.x: an input of a modifier is a property of its own.
            getattr(holder.properties.inputs, socket.identifier).value = value
        else:
            holder[socket.identifier] = value
            holder.id_data.update_tag()


def _shape_tree(target):
    """The node tree of a target that takes a group node: a node tree, material, world, or the
    compositor of a scene."""
    if isinstance(target, bpy.types.NodeTree):
        return target
    if isinstance(target, (bpy.types.Material, bpy.types.World)):
        return _nodes(target)
    if isinstance(target, bpy.types.Scene):
        effects = getattr(target, "compositor_effects", None)
        if effects is not None:
            # Blender 5.3: the compositor is a list of effects, each a node group of its own.
            active = effects.active or (effects[0] if len(effects) else None)
            tree = active.node_group if active is not None else None
        else:
            tree = getattr(target, "compositing_node_group", None) or \
                getattr(target, "node_tree", None)
        if tree is None:
            raise ValueError("the scene has no compositor nodes yet")
        return tree
    raise TypeError("target is an object (a modifier) or a node tree, material, world or scene "
                    "(a node), not {:s}".format(type(target).__name__))


def essentials(name=None, target=None, **inputs):
    """A node group of the ones Blender ships (Curve to Tube, Scatter on Surface, Bloom ...),
    appended once and then reused. On an object (or its name) a geometry nodes group is a
    modifier of that name; on a node tree, material, world or scene it is a group node there.
    inputs are set by socket name, as keywords: profile_resolution=12. Returns the modifier, the
    node, or without a target the group. No name: prints the groups there are."""
    import difflib
    files = _shape_assets()
    if not files:
        raise RuntimeError("this Blender ships no node groups (datafiles/assets)")
    if name is None:
        for path, names in files.items():
            line = _shape_label(path) + ":"
            for item in names:
                if len(line) + len(item) + 2 > 96:
                    print(line.rstrip(","))
                    line = " "
                line += " " + item + ","
            print(line.rstrip(","))
        return None
    if isinstance(target, str):
        target = bpy.data.objects[target]
    known = {item.lower(): item for names in files.values() for item in names}
    if name.lower() not in known:
        close = difflib.get_close_matches(name, list(dict.fromkeys(known.values())), 3)
        raise ValueError("no node group {:s} in Blender's essentials{:s}; essentials() lists "
                         "them".format(name, ", close: " + ", ".join(close) if close else ""))
    name = known[name.lower()]
    if isinstance(target, bpy.types.Object):
        wanted = 'GeometryNodeTree'
    elif target is not None:
        wanted = _shape_tree(target).bl_idname
    else:
        wanted = None
    paths = sorted((path for path, names in files.items() if name in names),
                   key=lambda path: _shape_kind(path) != (wanted or 'GeometryNodeTree'))
    if wanted is not None and _shape_kind(paths[0]) != wanted:
        raise ValueError("{:s} goes on {:s}".format(
            name, _SHAPE_GROUP_NODES[_shape_kind(paths[0])][1]))
    group = next((g for g in bpy.data.node_groups if g.get("aif_essential") == name and
                  g.bl_idname == _shape_kind(paths[0])), None) or _shape_load(paths[0], name)
    if target is None:
        if inputs:
            raise ValueError("inputs need a target: an object or a node tree")
        return group
    if isinstance(target, bpy.types.Object):
        if not getattr(group, "is_modifier", True):
            raise ValueError("{:s} is a node for node trees, no modifier: essentials({!r}) "
                             "gives the group".format(name, name))
        holder = target.modifiers.get(name)
        if holder is not None and holder.type != 'NODES':
            target.modifiers.remove(holder)
            holder = None
        holder = holder or target.modifiers.new(name, 'NODES')
        holder.node_group = group
    else:
        tree = _shape_tree(target)
        holder = next((node for node in tree.nodes if getattr(node, "node_tree", None) == group),
                      None)
        if holder is None:
            holder = tree.nodes.new(_SHAPE_GROUP_NODES[tree.bl_idname][0])
            holder.node_tree = group
    _shape_set(holder, group, inputs)
    return holder


# -----------------------------------------------------------------------------
# Wave 7b, textures and world light: an image file or a pattern into an input of a material,
# and a world that lights the scene, from an HDRI Blender ships or from a physical sky. Each
# saves the agent a page of node code that it gets wrong first: data maps read as sRGB, a normal
# map without its Normal Map node, patterns that stretch, the Sky Texture renamed in 5.x.

# The inputs of a shader that a texture goes to, by `into`, as the shaders name them.
_TEX_INPUTS = {"color": ("Base Color", "Color"), "roughness": ("Roughness",),
               "metal": ("Metallic",), "normal": ("Normal",), "bump": ("Normal",),
               "alpha": ("Alpha",)}
# Other names an agent gives an input.
_TEX_ALIASES = {"base color": "color", "base_color": "color", "metallic": "metal",
                "height": "bump", "opacity": "alpha"}
# Maps of numbers, not colors: read as stored (Non-Color). Through sRGB a roughness of 0.5
# would come out as 0.21, and a normal map would bend every normal. Alpha too: the alpha of an
# image is the same in every color space, and a mask without alpha is a gray to read as is.
_TEX_DATA = ("roughness", "metal", "normal", "bump", "alpha")
# Bump node: (distance, strength). A height of 0 to 1 is a relief this deep, in units of the
# mesh. Blender's default of 1 mm hardly shows on a pattern of 5 per unit.
_TEX_BUMP = (0.02, 1.0)
# The ramp of noise() spans this part of its value: the noise is rarely below 0.3 or above 0.7,
# a ramp from 0 to 1 would show the two colors mixed to a gray.
_TEX_NOISE_SPAN = (0.3, 0.7)
# The mean color of an image for look --fast is read only from images up to this many pixels:
# a bigger one costs more time than the hint is worth.
_TEX_MEAN_PIXELS = 1 << 20
# The physical sky, by its name in Blender 5 and in 4.x (Nishita).
_SKY_TYPES = ('MULTIPLE_SCATTERING', 'NISHITA')
# The physical sky is as bright as real daylight: at strength 1 the Standard view that
# render_setup() sets shows it white, and every lit thing too. It is multiplied by this first,
# so that strength 1 is a blue sky over a lit ground, in Standard as in AgX.
_SKY_EXPOSURE = 0.03


def _tex_into(into):
    """The input a texture goes to: color roughness metal normal bump alpha."""
    name = str(into).lower().strip()
    name = _TEX_ALIASES.get(name, name)
    if name not in _TEX_INPUTS:
        raise ValueError("no input {!r} for a texture, use: {:s}".format(
            into, " ".join(_TEX_INPUTS)))
    return name


def _tex_slot(into):
    """The input a texture takes: a normal map and a bump both feed Normal, one replaces the
    other."""
    return "normal" if into in ("normal", "bump") else into


def _tex_material(target):
    """The material itself, the active one of an object, or the one of a name: a new white
    pbr() if there is none, so that add("plane", texture("Wood", "wood.jpg")) works."""
    if isinstance(target, bpy.types.Material):
        return target
    if isinstance(target, bpy.types.Object):
        if target.active_material is None:
            raise ValueError("{:s} has no material to put a texture into".format(target.name))
        return target.active_material
    if isinstance(target, str):
        return bpy.data.materials.get(target) or pbr(target, "#ffffff")
    raise TypeError("{!r} is no material, object or name of a material".format(target))


def _tex_socket(sockets, identifier):
    """A socket by its identifier: the inputs of a Mix node share their names (three A)."""
    return next(socket for socket in sockets if socket.identifier == identifier)


def _tex_node(tree, kind, slot, **settings):
    """A new node of the texture of an input, marked with it: the next texture of that input
    removes it first, so a step that runs again stacks no nodes."""
    node = tree.nodes.new(kind)
    node["aif_into"] = slot
    for name, value in settings.items():
        setattr(node, name, value)
    return node


def _tex_toon(emission):
    """(ramp, diffuse BSDF) when the Emission node ends a toon() material, else None. toon():
    diffuse light -> Shader to RGB -> a ramp of the shadow and the lit color -> Emission, with
    the Multiply node of a texture before the Emission once it has one."""
    socket = emission.inputs["Color"]
    node = socket.links[0].from_node if socket.is_linked else None
    if node is not None and node.type == 'MIX' and node.get("aif_into") == "color":
        socket = _tex_socket(node.inputs, "A_Color")
        node = socket.links[0].from_node if socket.is_linked else None
    if node is None or node.type != 'VALTORGB' or not node.inputs[0].is_linked:
        return None
    to_rgb = node.inputs[0].links[0].from_node
    if to_rgb.type != 'SHADERTORGB' or not to_rgb.inputs[0].is_linked:
        return None
    return node, to_rgb.inputs[0].links[0].from_node


def _tex_toon_color(tree, ramp, emission):
    """The input for the color of a toon() material. The texture is its lit color, the shadow
    keeps the share of the lit color it had: the ramp gives white and that share, a Multiply
    node mixes in the texture. Run again, the ramp gives the same."""
    elements = ramp.color_ramp.elements
    shadow, lit = elements[0], elements[-1]
    share = [min(1.0, dark / light) if light > 1e-6 else 1.0
             for dark, light in zip(shadow.color[:3], lit.color[:3])]
    shadow.color = (*share, 1.0)
    lit.color = (1.0, 1.0, 1.0, 1.0)
    mix = _tex_node(tree, "ShaderNodeMix", "color", data_type='RGBA', blend_type='MULTIPLY')
    _tex_socket(mix.inputs, "Factor_Float").default_value = 1.0
    tree.links.new(ramp.outputs[0], _tex_socket(mix.inputs, "A_Color"))
    tree.links.new(_tex_socket(mix.outputs, "Result_Color"), emission.inputs["Color"])
    return _tex_socket(mix.inputs, "B_Color")


def _tex_target(mat, into, drop=True):
    """(node tree, input socket) that a texture of `into` goes to, once the nodes of the texture
    that went there before are removed. The input is on the first shader behind the Material
    Output that has it: a Principled BSDF, the Emission of flat(), a BSDF in a Mix Shader.
    drop=False: the nodes stay (rust() goes over them)."""
    tree = _nodes(mat)
    outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL']
    out = next((node for node in outputs if node.is_active_output),
               outputs[0] if outputs else None)
    if out is None or not out.inputs["Surface"].is_linked:
        raise ValueError("material {:s} has no shader at its Material Output: make it with "
                         "pbr(), toon() or flat()".format(mat.name))
    first = out.inputs["Surface"].links[0].from_node
    toon = _tex_toon(first) if first.type == 'EMISSION' else None
    slot = _tex_slot(into)
    if toon is not None and into == "color":
        if drop:
            _tex_drop(tree, slot)
        return tree, _tex_toon_color(tree, toon[0], first)
    # The shaders behind the output, the nearest first; of toon() its diffuse BSDF (a bump
    # there shades the steps of light).
    shaders, todo = [], [toon[1]] if toon else []
    todo.append(first)
    while todo:
        node = todo.pop(0)
        if node not in shaders:
            shaders.append(node)
            todo += [link.from_node for socket in node.inputs if socket.type == 'SHADER'
                     for link in socket.links]
    for node in shaders:
        socket = next((s for s in node.inputs if s.name in _TEX_INPUTS[into] and s.enabled),
                      None)
        if socket is not None:
            if drop:
                _tex_drop(tree, slot)
            return tree, socket
    raise ValueError("material {:s}: {:s} has no input for {:s}".format(
        mat.name, first.name, into) + (", flat() is unlit: color only"
                                       if first.type == 'EMISSION' and not toon else ""))


def _tex_drop(tree, slot):
    """Remove the nodes of the texture that fed the input before."""
    for node in [node for node in tree.nodes if node.get("aif_into") == slot]:
        tree.nodes.remove(node)


def _tex_scale(scale):
    """(x, y, z) of a scale given as a number or as (x, y) or (x, y, z)."""
    if isinstance(scale, (int, float)):
        return (float(scale),) * 3
    values = [float(value) for value in scale]
    if len(values) not in (2, 3):
        raise ValueError("scale is a number, (x, y) or (x, y, z), not {!r}".format(scale))
    return tuple(values + [1.0] * (3 - len(values)))


def _tex_coords(tree, slot, source, scale=1.0):
    """The output of a Texture Coordinate node (UV, Object ...), scaled by a Mapping node."""
    coords = _tex_node(tree, "ShaderNodeTexCoord", slot)
    vector = coords.outputs[source]
    if _tex_scale(scale) != (1.0, 1.0, 1.0):
        mapping = _tex_node(tree, "ShaderNodeMapping", slot)
        mapping.inputs["Scale"].default_value = _tex_scale(scale)
        tree.links.new(vector, mapping.inputs["Vector"])
        vector = mapping.outputs["Vector"]
    return vector


def _tex_feed(tree, value, socket, into, invert=False):
    """Link the texture to the input: a normal map through a Normal Map node, a height through
    a Bump node, the rest as it is."""
    slot = _tex_slot(into)
    if into == "normal":
        node = _tex_node(tree, "ShaderNodeNormalMap", slot)
        tree.links.new(value, node.inputs["Color"])
        value = node.outputs["Normal"]
    elif into == "bump":
        node = _tex_node(tree, "ShaderNodeBump", slot, invert=invert)
        node.inputs["Distance"].default_value, node.inputs["Strength"].default_value = _TEX_BUMP
        tree.links.new(value, node.inputs["Height"])
        value = node.outputs["Normal"]
    tree.links.new(value, socket)


def _principled(mat):
    """The Principled BSDF of a material pbr() made."""
    return next(node for node in _nodes(mat).nodes if node.type == 'BSDF_PRINCIPLED')


def glass(name, color="#ffffff", roughness=0.0, ior=1.45):
    """Clear glass, tinted by color, frosted by roughness. EEVEE needs ray tracing for it: it
    is turned on. Returns the material."""
    mat = pbr(name, color, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = ior
    if hasattr(mat, "use_raytrace_refraction"):
        mat.use_raytrace_refraction = True
    eevee = bpy.context.scene.eevee
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = True
    # Workbench (look --fast) shows it see-through too.
    mat.diffuse_color = (*col(color), 0.3)
    return mat


# Base colors of metals (linear), as measured: metal("Ring", "gold").
METALS = {"silver": (0.972, 0.960, 0.915), "gold": (1.0, 0.766, 0.336),
          "copper": (0.955, 0.638, 0.538), "brass": (0.910, 0.778, 0.423),
          "iron": (0.560, 0.570, 0.580), "steel": (0.630, 0.620, 0.600),
          "aluminium": (0.913, 0.922, 0.924), "aluminum": (0.913, 0.922, 0.924),
          "chrome": (0.550, 0.556, 0.554)}


def metal(name, color="silver", roughness=0.25):
    """Metal: color one of METALS (silver gold copper brass iron steel aluminium chrome) or any
    color; roughness 0 a mirror, 0.5 brushed. Returns the material."""
    if isinstance(color, str) and color.lower() in METALS:
        color = _hex(METALS[color.lower()])
    return pbr(name, color, roughness, metallic=1.0)


def plastic(name, color, roughness=0.35, coat=0.0):
    """Plastic: a lit color with a soft shine; coat 0 to 1: a clear lacquer on top. Returns the
    material."""
    mat = pbr(name, color, roughness)
    _principled(mat).inputs["Coat Weight"].default_value = coat
    return mat


def fabric(name, color, roughness=1.0):
    """Cloth: no shine, a soft sheen at grazing angles. Returns the material."""
    mat = pbr(name, color, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Sheen Weight"].default_value = 1.0
    bsdf.inputs["Sheen Roughness"].default_value = 0.5
    return mat


def skin(name, tone="#e0ac8a", roughness=0.45):
    """Skin: light goes in under the surface and comes out red (subsurface scattering, a few
    millimeters). Returns the material."""
    mat = pbr(name, tone, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Subsurface Weight"].default_value = 1.0
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.1)
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    return mat


def cel(ob, color, shadow=None, outline=0.02, split=0.35):
    """The cartoon look on an object: toon() colors (shadow None: the color darker) as its only
    material "Cel Name", and an ink() outline that wide (0: none). Returns it."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("cel: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if shadow is None:
        shadow = _hex([c * 0.3 for c in col(color)])
    mat = toon("Cel " + ob.name, color, shadow, split)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    if outline:
        ink(ob, outline)
    elif ob.modifiers.get("Ink") is not None:
        ob.modifiers.remove(ob.modifiers["Ink"])
    return ob


def wood(mat, scale=3, colors=("#c8996b", "#8a5a35"), distortion=4, into="color"):
    """Wood: growth rings (scale of them per unit of the mesh) along its X, light to dark,
    distortion bends them. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexWave", into, scale)
    node.wave_type = 'RINGS'
    node.rings_direction = 'X'
    node.inputs["Distortion"].default_value = distortion
    node.inputs["Detail"].default_value = 3
    node.inputs["Detail Scale"].default_value = 1.5
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Fac"], colors, 0.0, 1.0), socket, into)
    return mat


def marble(mat, scale=1, colors=("#f2efe9", "#4e4943"), veins=0.5, into="color"):
    """Marble: the first color with veins of the second, veins 0 thin to 1 wide. Returns the
    material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("marble: two colors, the stone and its veins")
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexWave", into,
                                                       0.9 * scale)
    node.wave_type = 'BANDS'
    node.bands_direction = 'DIAGONAL'
    # Bands bent so far that they wander and branch like veins.
    node.inputs["Distortion"].default_value = 22
    node.inputs["Detail"].default_value = 10
    node.inputs["Detail Scale"].default_value = 0.7
    node.inputs["Detail Roughness"].default_value = 0.6
    width = 0.015 + 0.1 * min(max(veins, 0.0), 1.0)
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Fac"], colors[::-1], 0.0, width),
              socket, into)
    return mat


def _mix(tree, kind, factor, a, b, slot):
    """A Mix node of RGBA or FLOAT from a (socket or value) to b by factor. Its output."""
    node = _tex_node(tree, "ShaderNodeMix", slot)
    node.data_type = kind
    sockets = {s.identifier: s for s in node.inputs if s.enabled}
    suffix = "Color" if kind == 'RGBA' else "Float"
    tree.links.new(factor, sockets["Factor_Float"])
    for name, value in (("A_" + suffix, a), ("B_" + suffix, b)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, sockets[name])
        else:
            sockets[name].default_value = value
    return next(s for s in node.outputs if s.enabled)


def rust(mat, amount=0.5, color="#8b4a2b", scale=3):
    """Rust over what the material is: patches of the color (and darker) covering about amount
    of it (0 to 1; 0 takes the rust away), rough where they are. Returns the material."""
    mat = _tex_material(mat)
    tree, base = _tex_target(mat, "color", drop=False)
    try:
        _tree, rough = _tex_target(mat, "roughness", drop=False)
    except ValueError:
        # toon() and flat() have no roughness: the color alone.
        rough = None
    # Rust that is there: what it covered goes back to its input.
    for node in [n for n in tree.nodes if n.get("aif_into") == "rust"]:
        target = {"color": base, "roughness": rough}.get(node.get("aif_rust_of"))
        if target is not None:
            first = next(s for s in node.inputs if s.enabled and s.identifier.startswith("A_"))
            if first.is_linked:
                tree.links.new(first.links[0].from_socket, target)
            else:
                target.default_value = first.default_value
    _tex_drop(tree, "rust")
    if amount <= 0:
        return mat
    slot = "rust"
    pattern = _tex_node(tree, "ShaderNodeTexNoise", slot)
    pattern.inputs["Scale"].default_value = scale
    pattern.inputs["Detail"].default_value = 8
    pattern.inputs["Roughness"].default_value = 0.65
    tree.links.new(_tex_coords(tree, slot, "Object"), pattern.inputs["Vector"])
    # Noise is mostly 0.3 to 0.7: amount moves where rust begins across that.
    edge = 0.7 - 0.4 * min(amount, 1.0)
    mask = _tex_ramp(tree, slot, pattern.outputs["Fac"], [(0, 0, 0, 1), (1, 1, 1, 1)],
                     edge - 0.02, edge + 0.02)
    dark = [c * 0.45 for c in col(color)]
    tint = _tex_ramp(tree, slot, pattern.outputs["Fac"], [(*dark, 1), (*col(color), 1)],
                     0.35, 0.75)
    for socket, kind, value, of in ((base, 'RGBA', tint, "color"),
                                    (rough, 'FLOAT', 0.9, "roughness")):
        if socket is None:
            continue
        source = socket.links[0].from_socket if socket.is_linked else \
            (tuple(socket.default_value) if kind == 'RGBA' else socket.default_value)
        out = _mix(tree, kind, mask, source, value, slot)
        out.node["aif_rust_of"] = of
        tree.links.new(out, socket)
    return mat


def decal(target, image, at, size=0.5, name="Decal"):
    """A picture stuck on the surface of target at the point nearest to `at` (x, y, z in the
    world): a plane size meters across its longer side, turned to the surface with the top of
    the picture up, 0.5 mm off it, its alpha see-through, casting no shadow. A child of
    target: it moves with it. image: a file or a loaded image. Returns it."""
    target = _object_of(target, "target")
    if target.type != 'MESH':
        raise ValueError("decal: {:s} is a {:s}, not a mesh".format(target.name, target.type))
    picture = image if isinstance(image, bpy.types.Image) else _tex_image(image)
    bpy.context.view_layer.update()
    shown = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world = shown.matrix_world.copy()
    found, where, normal, _index = shown.closest_point_on_mesh(world.inverted() @ Vector(at))
    if not found:
        raise ValueError("decal: {:s} has no surface".format(target.name))
    point = world @ where
    normal = (world.inverted().transposed().to_3x3() @ normal).normalized()
    # The top of the picture: up in the world laid onto the surface; +Y on a floor or ceiling.
    up = Vector((0.0, 0.0, 1.0)) if abs(normal.z) < 0.99 else Vector((0.0, 1.0, 0.0))
    up = (up - normal * up.dot(normal)).normalized()
    side = up.cross(normal)
    width, height = picture.size
    aspect = height / width if width and height else 1.0
    w, h = (size, size * aspect) if aspect <= 1 else (size / aspect, size)
    data = bpy.data.meshes.new(name)
    data.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0),
                      (-w / 2, h / 2, 0)], [], [(0, 1, 2, 3)])
    data.uv_layers.new(name="UVMap").data.foreach_set("uv", (0, 0, 1, 0, 1, 1, 0, 1))
    mat, tree = material("Decal " + picture.name)
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = picture
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
    tree.links.new(bsdf.outputs[0], out.inputs[0])
    mean = _tex_mean(picture)
    if mean is not None:
        mat.diffuse_color = (*mean, 1.0)
    ob = _shape_object(name, data, mat)
    ob.matrix_world = Matrix.Translation(point + normal * 0.0005) @ \
        Matrix((side, up, normal)).transposed().to_4x4()
    ob.visible_shadow = False
    parent(ob, target)
    return ob


# bake_textures(): what each kind bakes, (type, pass filter, as data).
BAKE_KINDS = {"color": ('DIFFUSE', {'COLOR'}, False), "roughness": ('ROUGHNESS', set(), True),
              "normal": ('NORMAL', set(), True), "emission": ('EMIT', set(), False)}


def bake_textures(ob, folder="out/textures", size=1024, kinds=("color", "roughness", "normal")):
    """The materials of ob (nodes, patterns) baked into image files: folder/Name_color.png ...
    (kinds: color roughness normal emission), size pixels a side, by Cycles, with a UV map
    made when it has none. Makes the material "Name baked" of these files, for export and
    game engines. Returns {kind: path}."""
    import io
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("bake_textures: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    materials = [slot.material for slot in ob.material_slots if slot.material is not None]
    if not materials:
        raise ValueError("bake_textures: {:s} has no material to bake".format(ob.name))
    kinds = [kinds] if isinstance(kinds, str) else list(kinds)
    unknown = [kind for kind in kinds if kind not in BAKE_KINDS]
    if unknown or not kinds:
        raise ValueError("bake_textures: kinds are {:s}, not {!r}".format(
            " ".join(BAKE_KINDS), unknown or kinds))
    if not isinstance(size, int) or not 16 <= size <= 8192:
        raise ValueError("bake_textures: size is 16 to 8192 pixels, not {!r}".format(size))
    if not ob.data.uv_layers:
        uv(ob, "smart")
    folder = os.path.abspath(str(folder))
    os.makedirs(folder, exist_ok=True)
    scene = bpy.context.scene
    saved = (scene.render.engine, scene.cycles.samples)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 4
    paths, made = {}, []
    try:
        for kind in kinds:
            bake_type, passes, data = BAKE_KINDS[kind]
            image = bpy.data.images.new("{:s} {:s}".format(ob.name, kind), size, size,
                                        is_data=data)
            made.append(image)
            nodes = []
            for mat in materials:
                tree = _nodes(mat)
                node = tree.nodes.new("ShaderNodeTexImage")
                node.image = image
                tree.nodes.active = node
                nodes.append((tree, node))
            try:
                params = dict(type=bake_type, margin=8, use_clear=True)
                if passes:
                    params["pass_filter"] = passes
                # Its "Info: Baking map saved to internal image" goes to stdout, into the
                # agent's output: not about the files, which are saved below.
                with contextlib.redirect_stdout(io.StringIO()):
                    op("object.bake", ob, **params)
            finally:
                for tree, node in nodes:
                    tree.nodes.remove(node)
            path = os.path.join(folder, "{:s}_{:s}.png".format(bpy.path.clean_name(ob.name),
                                                                kind))
            image.filepath_raw = path
            image.file_format = 'PNG'
            image.save()
            paths[kind] = path
    finally:
        scene.render.engine, scene.cycles.samples = saved
        bpy.data.batch_remove(made)
    baked = pbr(ob.name + " baked", "#ffffff")
    for kind, path in paths.items():
        if kind != "emission":
            texture(baked, path, kind)
    return paths

# -----------------------------------------------------------------------------
# Wave 30: colors by temperature and palettes that go together. An agent writes "#ffaa55" for
# a warm lamp and five colors at random for a scene; these give the physical color of a light
# and colors spread evenly as the eye sees them (Oklab).

def _kelvin_linear(k):
    """Linear RGB of a black body at k Kelvin (the Planckian locus by Kim et al.), its largest
    channel 1."""
    t = min(max(float(k), 1667.0), 25000.0)
    if t <= 4000:
        x = -0.2661239e9 / t ** 3 - 0.2343589e6 / t ** 2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t ** 3 + 2.1070379e6 / t ** 2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - 0.37001483
    big_x, big_z = x / y, (1.0 - x - y) / y
    rgb = [max(0.0, 3.2404542 * big_x - 1.5371385 - 0.4985314 * big_z),
           max(0.0, -0.9692660 * big_x + 1.8760108 + 0.0415560 * big_z),
           max(0.0, 0.0556434 * big_x - 0.2040259 + 1.0572252 * big_z)]
    top = max(rgb)
    return tuple(c / top for c in rgb)


def _kelvin_of(value):
    """The temperature of a color given as one: 3200 or "3200K". None for any other color."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        k = float(value)
    elif isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[kK]\s*", value)
        if not match:
            return None
        k = float(match.group(1))
    else:
        return None
    if not 1000 <= k <= 40000:
        raise ValueError("a color temperature is 1000 to 40000 Kelvin, not {!r}".format(value))
    return k


def kelvin(k):
    """The color of light at k Kelvin, as "#rrggbb": 1900 a candle, 2700 a bulb, 3200 studio,
    5500 the sun at noon, 6500 white daylight, 10000 blue sky. Anything that takes a color
    takes 3200 or "3200K" as well."""
    value = _kelvin_of(k)
    if value is None:
        raise ValueError("kelvin: a number of Kelvin, 1000 to 40000, not {!r}".format(k))
    return _hex(_kelvin_linear(value))


def _oklab(rgb):
    """Oklab (L, a, b) of linear RGB."""
    r, g, b = rgb
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def _oklab_rgb(lab):
    """Linear RGB of Oklab, maybe outside 0 to 1."""
    big_l, a, b = lab
    l_ = (big_l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (big_l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (big_l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _oklch_hex(lightness, chroma, hue):
    """"#rrggbb" of OkLCh, its chroma lowered until the color is one a screen shows."""
    lightness = min(max(lightness, 0.0), 1.0)
    angle = math.radians(hue)
    low, high = 0.0, chroma
    for _step in range(24):
        rgb = _oklab_rgb((lightness, high * math.cos(angle), high * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            break
        middle = (low + high) / 2
        rgb = _oklab_rgb((lightness, middle * math.cos(angle), middle * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            low = middle
        else:
            high = middle
    else:
        rgb = _oklab_rgb((lightness, low * math.cos(angle), low * math.sin(angle)))
    return _hex([min(max(c, 0.0), 1.0) for c in rgb])


# palette(): named palettes, dark to light or around the wheel, as anchors spread to n.
PALETTES = {
    "warm": ("#5c1a1b", "#b33f2d", "#e07a3f", "#f2b84b", "#f7e3a1"),
    "cool": ("#0b2545", "#1d4e89", "#2a7f9e", "#61a5c2", "#c6e2f0"),
    "pastel": ("#f4b6c2", "#f9d5a7", "#fdf1b8", "#b8e0d2", "#b5c7ed", "#d6b8e8"),
    "earth": ("#3b2a20", "#6b4f3a", "#9c7a54", "#c2a878", "#7d8b5a"),
    "neon": ("#ff2bd6", "#8f2bff", "#2b6bff", "#00f0ff", "#39ff14"),
    "ocean": ("#03256c", "#1768ac", "#06bee1", "#7fd8e6", "#e0f7f4"),
    "forest": ("#1b2f1e", "#2f5233", "#4f7942", "#94b49f", "#d6c9a5"),
    "sunset": ("#2d1b4e", "#7b2d6b", "#d1495b", "#f08a4b", "#f9c56b"),
    "gray": ("#1a1a1a", "#555555", "#8c8c8c", "#c4c4c4", "#f0f0f0"),
}
# Harmonies of one color: turns of its hue, degrees, used in turn; lightness shifts per round.
_HARMONIES = {"analogous": None, "complementary": (0, 180), "triadic": (0, 120, 240),
              "split": (0, 150, 210), "shades": None}


def palette(name="warm", n=5, harmony="analogous"):
    """n colors that go together, as "#rrggbb": a named palette (warm cool pastel earth neon
    ocean forest sunset gray) spread to n colors, or around a color "#rrggbb" by harmony:
    analogous (neighbor hues), complementary (and the opposite hue), triadic (three hues apart),
    split (the two beside the opposite), shades (one hue, light to dark). Returns a list."""
    if not isinstance(n, int) or not 1 <= n <= 64:
        raise ValueError("palette: n is 1 to 64 colors, not {!r}".format(n))
    key = str(name).lower().strip()
    if key in PALETTES:
        anchors = [_oklab(col(c)) for c in PALETTES[key]]
        colors = []
        for i in range(n):
            place = (len(anchors) - 1) * (i / (n - 1) if n > 1 else 0.5)
            low = min(int(place), len(anchors) - 2)
            share = place - low
            lab = [a + (b - a) * share for a, b in zip(anchors[low], anchors[low + 1])]
            colors.append(_hex([min(max(c, 0.0), 1.0) for c in _oklab_rgb(lab)]))
        return colors
    try:
        base = col(name)
    except ValueError:
        raise ValueError("palette: no palette {!r}, use {:s} or a color \"#rrggbb\"".format(
            name, " ".join(PALETTES))) from None
    if harmony not in _HARMONIES:
        raise ValueError("palette: harmony is {:s}, not {!r}".format(" ".join(_HARMONIES),
                                                                    harmony))
    lightness, a, b = _oklab(base)
    chroma, hue = math.hypot(a, b), math.degrees(math.atan2(b, a))
    if harmony == "shades":
        top, bottom = 0.93, 0.25
        return [_oklch_hex(top - (top - bottom) * (i / (n - 1) if n > 1 else 0.5), chroma, hue)
                for i in range(n)]
    if harmony == "analogous":
        return [_oklch_hex(lightness, chroma, hue + 20.0 * (i - (n - 1) / 2)) for i in range(n)]
    turns = _HARMONIES[harmony]
    colors = []
    for i in range(n):
        rounds = i // len(turns)
        # Later rounds: lighter, darker, lighter ...: the same hues, told apart.
        shift = 0.0 if rounds == 0 else 0.12 * ((rounds + 1) // 2) * (1 if rounds % 2 else -1)
        colors.append(_oklch_hex(lightness + shift, chroma, hue + turns[i % len(turns)]))
    return colors


# -----------------------------------------------------------------------------
# Wave 30: node trees from text. Built by hand, a node tree is twenty lines of nodes.new,
# inputs by index and links that break when a socket is renamed. nodes() reads lines that name
# each node and what goes into it, parsed (not run) as Python, with errors by line.

# The words before the short name of a node type: ShaderNodeTexNoise is Noise and TexNoise.
_NODE_PREFIXES = ("ShaderNode", "GeometryNode", "FunctionNode", "CompositorNode", "TextureNode",
                  "Node")
# Which of the types of one short name a tree takes first.
_NODE_ORDER = {"ShaderNodeTree": ("ShaderNode", "Node"),
               "GeometryNodeTree": ("GeometryNode", "FunctionNode", "ShaderNode", "Node"),
               "CompositorNodeTree": ("CompositorNode", "Node"),
               "TextureNodeTree": ("TextureNode", "Node")}
# Short names that are not the class name cut short.
_NODE_ALIASES = {"principled": "ShaderNodeBsdfPrincipled", "colorramp": "ShaderNodeValToRGB",
                 "ramp": "ShaderNodeValToRGB", "coords": "ShaderNodeTexCoord",
                 "texcoord": "ShaderNodeTexCoord", "input": "NodeGroupInput",
                 "groupinput": "NodeGroupInput", "groupoutput": "NodeGroupOutput",
                 "volume": "ShaderNodeVolumePrincipled",
                 "principledvolume": "ShaderNodeVolumePrincipled"}
# The output of a tree, by what owns it.
_NODE_OUTPUTS = {"material": "ShaderNodeOutputMaterial", "world": "ShaderNodeOutputWorld",
                 "light": "ShaderNodeOutputLight", "group": "NodeGroupOutput"}
# Inputs that take a data-block, by name in the text.
_NODE_IDS = {'OBJECT': "objects", 'COLLECTION': "collections", 'MATERIAL': "materials",
             'IMAGE': "images", 'TEXTURE': "textures"}
# Keywords that are neither an input nor a property of the node.
_NODE_SPECIAL = ("stops", "data")
_node_types = {}


def _node_index():
    """{short name: [bl_idname, ...]} of every node type, built once."""
    if not _node_types:
        for name in dir(bpy.types):
            cls = getattr(bpy.types, name, None)
            try:
                if cls is None or not issubclass(cls, bpy.types.Node):
                    continue
            except TypeError:
                continue
            keys = {name.lower()}
            for prefix in _NODE_PREFIXES:
                rest = name[len(prefix):]
                if name.startswith(prefix) and rest[:1].isupper():
                    keys.add(rest.lower())
                    for sub in ("Tex", "Bsdf"):
                        if prefix == "ShaderNode" and rest.startswith(sub) and \
                                rest[len(sub):len(sub) + 1].isupper():
                            keys.add(rest[len(sub):].lower())
                    break
            for key in keys:
                _node_types.setdefault(key, []).append(name)
    return _node_types


def _node_type(tree, owner, word, line):
    """The bl_idname of the node type a word names in this tree."""
    key = word.replace("_", "").lower()
    if key == "output":
        return _NODE_OUTPUTS[owner] if owner in _NODE_OUTPUTS else (
            "CompositorNodeComposite" if tree.bl_idname == "CompositorNodeTree" else
            "NodeGroupOutput")
    if key in _NODE_ALIASES:
        return _NODE_ALIASES[key]
    index = _node_index()
    found = index.get(key)
    if not found:
        import difflib
        close = difflib.get_close_matches(key, list(index), 4)
        raise ValueError("nodes: line {:d}: no node type {!r}{:s}".format(
            line, word, ", close: " + ", ".join(close) if close else ""))
    order = _NODE_ORDER.get(tree.bl_idname, ("Node",))

    def rank(name):
        prefix = next((p for p in _NODE_PREFIXES if name.startswith(p)), "")
        return order.index(prefix) if prefix in order else len(order)
    return min(found, key=lambda name: (rank(name), name != word, len(name)))


def _node_tree_of(target):
    """(node tree, owner kind, material or None) for nodes(): a material (or its name, made if
    new), a world, an object's active material, a node group."""
    if isinstance(target, str):
        target = bpy.data.materials.get(target) or bpy.data.materials.new(target)
    if isinstance(target, bpy.types.Object):
        if target.active_material is None:
            raise ValueError("nodes: {:s} has no material".format(target.name))
        target = target.active_material
    if isinstance(target, bpy.types.Material):
        return _nodes(target), "material", target
    if isinstance(target, bpy.types.World):
        return _nodes(target), "world", None
    if isinstance(target, bpy.types.Light):
        return _nodes(target), "light", None
    if isinstance(target, bpy.types.NodeTree):
        return target, "group", None
    raise TypeError("nodes: {!r} is no material, world, object or node group".format(target))


def _node_socket(sockets, key, line, node, side):
    """The enabled socket of a name (spaces as _, any case) or identifier."""
    want = key.replace("_", " ").lower()
    for socket in sockets:
        if socket.enabled and (socket.name.lower() == want or socket.identifier.lower() ==
                               key.lower()):
            return socket
    shown = [s.name for s in sockets if s.enabled]
    raise ValueError("nodes: line {:d}: {:s} has no {:s} {!r}{:s}; it has: {:s}".format(
        line, node.name, side, key, " with these settings" if any(
            s.name.lower() == want for s in sockets) else "", ", ".join(
            dict.fromkeys(name.replace(" ", "_") for name in shown))))


def _node_ref(expr, made, line):
    """The output socket an expression names (noise, noise.Fac, noise[1], noise["Fac"]), or
    None when it names no node."""
    import ast
    if isinstance(expr, ast.Name):
        name, pick = expr.id, None
    elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        name, pick = expr.value.id, expr.attr
    elif isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
        index = expr.slice.value if isinstance(expr.slice, ast.Constant) else None
        name, pick = expr.value.id, index
    else:
        return None
    if name not in made:
        if isinstance(expr, ast.Name) and name in ("True", "False", "None"):
            return None
        raise ValueError("nodes: line {:d}: no node {!r} above this line{:s}".format(
            line, name, "; nodes so far: " + ", ".join(made) if made else ""))
    node = made[name]
    outputs = [s for s in node.outputs if s.enabled]
    if pick is None:
        if not outputs:
            raise ValueError("nodes: line {:d}: {:s} has no output".format(line, name))
        return outputs[0]
    if isinstance(pick, int):
        if not 0 <= pick < len(outputs):
            raise ValueError("nodes: line {:d}: {:s} has {:d} outputs, not [{:d}]".format(
                line, name, len(outputs), pick))
        return outputs[pick]
    return _node_socket(node.outputs, str(pick), line, node, "output")


def _node_value(expr, made, line):
    """("link", socket or [sockets]) or ("value", Python value) of an argument."""
    import ast
    socket = _node_ref(expr, made, line)
    if socket is not None:
        return "link", socket
    if isinstance(expr, (ast.List, ast.Tuple)):
        refs = [_node_ref(item, made, line) for item in expr.elts]
        if refs and all(refs):
            return "link", refs
    try:
        return "value", ast.literal_eval(expr)
    except ValueError:
        raise ValueError("nodes: line {:d}: {:s} is no value: numbers, (x, y, z), \"#rrggbb\", "
                         "\"text\" or a node above".format(line, ast.unparse(expr))) from None


def _node_gray(value):
    """True for a number that is a gray (linear, as it is), not a temperature of 1000 K up."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and \
        not 1000 <= value <= 40000


def _node_set_input(tree, socket, kind, value, line, node):
    """Link or set an input."""
    if kind == "link":
        sources = value if isinstance(value, list) else [value]
        if len(sources) > 1 and not socket.is_multi_input:
            raise ValueError("nodes: line {:d}: {:s}.{:s} takes one link, not {:d}".format(
                line, node.name, socket.name, len(sources)))
        for source in sources:
            if source.type == 'SHADER' and socket.type != 'SHADER':
                raise ValueError("nodes: line {:d}: a shader ({:s}.{:s}) can not go into "
                                 "{:s}.{:s}, a {:s}".format(
                                     line, source.node.name, source.name, node.name,
                                     socket.name, socket.type.lower()))
            tree.links.new(source, socket)
        return
    if not hasattr(socket, "default_value"):
        raise ValueError("nodes: line {:d}: {:s}.{:s} takes a link, not a value".format(
            line, node.name, socket.name))
    try:
        if socket.type == 'RGBA':
            if _node_gray(value):
                value = (float(value),) * 3 + (1.0,)
            elif isinstance(value, (tuple, list)) and len(value) == 4:
                value = (*col(value[:3]), float(value[3]))
            else:
                value = (*col(value), 1.0)
        elif socket.type == 'VECTOR' and isinstance(value, (int, float)):
            value = (float(value),) * len(socket.default_value)
        elif socket.type in _NODE_IDS and isinstance(value, str):
            found = getattr(bpy.data, _NODE_IDS[socket.type]).get(value)
            if found is None:
                raise ValueError("no {:s} {!r}".format(socket.type.lower(), value))
            value = found
        socket.default_value = value
    except (TypeError, ValueError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} ({:s}) can not be {!r}: {}".format(
            line, node.name, socket.name, socket.type.lower(), value, error)) from None


def _node_set_property(node, key, value, line):
    """Set a property of the node: operation="multiply", image="file.png", node_tree="Name"."""
    prop = node.bl_rna.properties[key]
    if prop.type == 'ENUM' and isinstance(value, str):
        items = prop.enum_items.keys()
        match = next((item for item in items if item.lower() == value.lower().replace(" ", "_")),
                     None)
        if match is None:
            import difflib
            close = difflib.get_close_matches(value.upper(), items, 3, 0.5)
            raise ValueError("nodes: line {:d}: {:s}.{:s} is not {!r}: {:s}".format(
                line, node.name, key, value, "close: " + " ".join(close) if close else
                "one of " + " ".join(items[:12]) + (" ..." if len(items) > 12 else "")))
        value = match
    elif prop.type == 'POINTER' and isinstance(value, str):
        kind = prop.fixed_type.identifier
        if kind == "Image":
            value = _tex_image(value, False) if os.path.isfile(
                os.path.abspath(bpy.path.abspath(value))) or not bpy.data.images.get(value) \
                else bpy.data.images[value]
        else:
            data = {"Object": bpy.data.objects, "NodeTree": bpy.data.node_groups,
                    "Material": bpy.data.materials, "Collection": bpy.data.collections,
                    "Text": bpy.data.texts}.get(kind)
            if data is None or data.get(value) is None:
                raise ValueError("nodes: line {:d}: no {:s} {!r} for {:s}.{:s}".format(
                    line, kind, value, node.name, key))
            value = data[value]
    try:
        setattr(node, key, value)
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} can not be {!r}: {}".format(
            line, node.name, key, value, error)) from None


def _node_ramp(node, stops, line):
    """The stops of a Color Ramp: [(position, color), ...]."""
    try:
        stops = sorted(((float(p), c) for p, c in stops), key=lambda stop: stop[0])
    except (TypeError, ValueError):
        raise ValueError("nodes: line {:d}: stops are [(position, color), ...]".format(
            line)) from None
    elements = node.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    while len(elements) > len(stops) > 0:
        elements.remove(elements[-1])
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (float(color),) * 3 + (1.0,) if _node_gray(color) else \
            (*col(color), 1.0)


# The name of a node made inside another's arguments: no name of the text starts so.
_NODE_INNER = "_aif_"


def _node_flat(body):
    """The statements of nodes(), each node made inside the arguments of another made first,
    as on a line of its own: Output(Principled(Base_Color="#c00")) is two nodes."""
    import ast
    flat, count = [], [0]

    def hoist(expr, line):
        if isinstance(expr, ast.Call) and isinstance(expr.func, (ast.Name, ast.Attribute)):
            inside(expr, line)
            count[0] += 1
            name = "{:s}{:d}".format(_NODE_INNER, count[0])
            made = ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=expr)
            made.lineno = line
            flat.append(made)
            return ast.Name(id=name, ctx=ast.Load())
        if isinstance(expr, (ast.Attribute, ast.Subscript)) and isinstance(expr.value, ast.Call):
            expr.value = hoist(expr.value, line)
        elif isinstance(expr, (ast.List, ast.Tuple)):
            expr.elts = [hoist(item, line) for item in expr.elts]
        return expr

    def inside(call, line):
        call.args = [hoist(arg, line) for arg in call.args]
        for keyword in call.keywords:
            if keyword.arg != "stops":
                keyword.value = hoist(keyword.value, line)

    for statement in body:
        if isinstance(getattr(statement, "value", None), ast.Call):
            inside(statement.value, statement.lineno)
        flat.append(statement)
    return flat


def nodes(target, text, clear=True):
    """Build a node tree from text, one node a line:  name = Type(input=value, ...).
    Type: a short name (Noise, Principled, ColorRamp, Mix, Math, Bump, Output ...) or the
    bl_idname. Inputs by name (spaces as _) or in order; a value is a number, (x, y, z), a color
    "#rrggbb" or "3200K", or a node above: noise (its first output), noise.Fac, noise[1].
    Lowercase keywords set properties: operation="multiply", data_type="RGBA", image="file".
    ColorRamp takes stops=[(0, "#000000"), (1, "#ffffff")], an image data=True (not color).
    target: a material or its name, a world, an object (its material), a node group. clear:
    the tree is emptied first. Returns {name: node}."""
    import ast
    import textwrap
    tree, owner, mat = _node_tree_of(target)
    try:
        body = ast.parse(textwrap.dedent(text)).body
    except SyntaxError as error:
        raise ValueError("nodes: line {:d}: {:s}".format(error.lineno or 0, error.msg)) from None
    if clear:
        tree.nodes.clear()
    made, order, depth = {}, [], {}
    common = set(bpy.types.Node.bl_rna.properties.keys()) - {"label", "hide", "mute"}
    for statement in _node_flat(body):
        line = statement.lineno
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and \
                isinstance(statement.targets[0], ast.Name) and \
                isinstance(statement.value, ast.Call):
            name, call = statement.targets[0].id, statement.value
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            name, call = None, statement.value
        else:
            raise ValueError("nodes: line {:d}: write name = Type(...) or Type(...)".format(line))
        if not isinstance(call.func, (ast.Name, ast.Attribute)):
            raise ValueError("nodes: line {:d}: a node type, as Noise(...)".format(line))
        word = call.func.id if isinstance(call.func, ast.Name) else call.func.attr
        if name in made:
            raise ValueError("nodes: line {:d}: {:s} is named twice".format(line, name))
        kind = _node_type(tree, owner, word, line)
        try:
            node = tree.nodes.new(kind)
        except RuntimeError as error:
            raise ValueError("nodes: line {:d}: {:s} does not go into a {:s}: {}".format(
                line, kind, tree.bl_idname, str(error).strip().split("\n")[-1])) from None
        if name and not name.startswith(_NODE_INNER):
            node.name = name
        own = set(node.bl_rna.properties.keys()) - common
        keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
        # Properties first: they decide which inputs there are.
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                kind_of, value = _node_value(expr, made, line)
                if kind_of == "link":
                    raise ValueError("nodes: line {:d}: {:s} is a setting, not an input".format(
                        line, key))
                if key == "image" and isinstance(value, str) and \
                        "data" in keywords and ast.literal_eval(keywords["data"]):
                    value = _tex_image(value, True)
                _node_set_property(node, key, value, line)
        inputs = [s for s in node.inputs if s.enabled]
        for i, expr in enumerate(call.args):
            if i >= len(inputs):
                raise ValueError("nodes: line {:d}: {:s} has {:d} inputs, not {:d}".format(
                    line, node.name, len(inputs), len(call.args)))
            _node_set_input(tree, inputs[i], *_node_value(expr, made, line), line, node)
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                continue
            if key == "stops" and node.bl_idname in ("ShaderNodeValToRGB",
                                                     "CompositorNodeValToRGB"):
                _node_ramp(node, ast.literal_eval(expr), line)
                continue
            if key == "data" and hasattr(node, "image"):
                continue
            socket = _node_socket(node.inputs, key, line, node, "input or setting")
            _node_set_input(tree, socket, *_node_value(expr, made, line), line, node)
        depth[node.name] = 1 + max((depth.get(link.from_node.name, -1)
                                    for socket in node.inputs for link in socket.links),
                                   default=-1)
        order.append(node)
        if name:
            made[name] = node
    # In columns by how many nodes are before each, in the order of the text.
    rows = {}
    for node in order:
        column = depth[node.name]
        node.location = (300.0 * column, -260.0 * rows.get(column, 0))
        rows[column] = rows.get(column, 0) + 1
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    bsdf = next((n for n in order if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if mat is not None and bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
        mat.diffuse_color = tuple(bsdf.inputs["Base Color"].default_value)
    return {name: node for name, node in made.items() if not name.startswith(_NODE_INNER)}


# -----------------------------------------------------------------------------
# Wave 30: a downloaded set of texture maps into a material in one call. Sets from ambientCG,
# Poly Haven, Quixel or a game engine name their maps by a word at the end: Color, diff,
# BaseColor, Roughness, nor_gl, NormalDX, Displacement.

# The kind of a map by a word of its file name; skip: maps a material of Blender does not take
# as they are.
_TEXSET_WORDS = {
    "color": ("color", "col", "albedo", "basecolor", "diffuse", "diff", "basecol"),
    "roughness": ("roughness", "rough", "rgh"),
    "metal": ("metallic", "metalness", "metal", "met"),
    "normal": ("normal", "nor", "nrm", "norm", "normalgl", "normaldx", "normals"),
    "bump": ("height", "disp", "displacement", "bump", "dsp"),
    "alpha": ("opacity", "alpha", "transparency"),
    "skip": ("ao", "occlusion", "ambientocclusion", "arm", "orm", "spec", "specular", "gloss",
             "glossiness", "emission", "emissive", "emit", "cavity", "curvature", "preview",
             "translucency", "idmap", "sphere", "thumb", "thumbnail"),
}
_TEXSET_FILES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".tga", ".bmp", ".webp",
                 ".hdr")
_TEXSET_WHY = {"ao": "ambient occlusion, the renderer makes its own",
               "ambientocclusion": "ambient occlusion, the renderer makes its own",
               "occlusion": "ambient occlusion, the renderer makes its own",
               "arm": "packed maps, use the single ones", "orm": "packed maps, use the single ones"}


def _texset_words(filename):
    """The words of a file name, lowercase: CamelCase, _ - . and spaces split it, two words in a
    row joined too (Base Color is basecolor)."""
    stem = os.path.splitext(filename)[0]
    words = [w.lower() for part in re.split(r"[_\-.\s]+", stem)
             for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+[a-zA-Z]*", part)]
    return words, [a + b for a, b in zip(words, words[1:])]


def _texset_kind(filename):
    """(kind, size) of a map by the last word of its name that names a kind; kind None:
    unknown. size: the number of a word like 2K, 0 without."""
    words, pairs = _texset_words(filename)
    kind = None
    for word in words + pairs:
        for name, known in _TEXSET_WORDS.items():
            if word in known:
                kind = name if name != "skip" else "skip:" + word
    size = max((int(m.group(1)) for w in words for m in [re.fullmatch(r"(\d+)k", w)] if m),
               default=0)
    return kind, size


def texture_set(mat, files, projection="UV", scale=1.0):
    """The maps of a texture set into a material: files is a folder, or a path and the start of
    the names ("tex/Wood049_2K"). Each map by the word at the end of its name: color albedo
    diff, roughness, metalness, normal (OpenGL; DirectX ones get their green flipped), height
    disp (bump, when there is no normal map), opacity. Of several sizes the largest. Says which
    files it left out (ao, packed arm/orm). Returns {kind: path}."""
    path = os.path.abspath(bpy.path.abspath(str(files)))
    folder, start = (path, "") if os.path.isdir(path) else os.path.split(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("texture_set: no folder {:s}".format(folder))
    names = sorted(name for name in os.listdir(folder)
                   if name.lower().endswith(_TEXSET_FILES) and name.startswith(start))
    if not names:
        raise FileNotFoundError("texture_set: no image files {:s}{:s}".format(
            os.path.join(folder, start), "*" if start else ""))
    chosen, left = {}, []
    for name in names:
        kind, size = _texset_kind(name)
        if kind is None or kind.startswith("skip:"):
            word = kind[5:] if kind else None
            left.append("{:s} ({:s})".format(name, _TEXSET_WHY.get(word, word or "unknown")))
            continue
        dx = kind == "normal" and any(w in ("dx", "directx", "normaldx")
                                      for w in sum(_texset_words(name), []))
        # Of one kind: OpenGL normals over DirectX ones, then the largest.
        rank = (not dx, size, os.path.getsize(os.path.join(folder, name)))
        if kind not in chosen or rank > chosen[kind][0]:
            if kind in chosen:
                left.append("{:s} (another {:s})".format(chosen[kind][1], kind))
            chosen[kind] = (rank, name, dx)
        else:
            left.append("{:s} (another {:s})".format(name, kind))
    if "normal" in chosen and "bump" in chosen:
        left.append("{:s} (the normal map gives the relief; displace() for real height)".format(
            chosen.pop("bump")[1]))
    if not chosen:
        raise ValueError("texture_set: no map found by its name in {:s}: {:s}".format(
            folder, ", ".join(names[:6])))
    mat = _tex_material(mat)
    paths = {}
    for kind in ("color", "roughness", "metal", "normal", "bump", "alpha"):
        if kind not in chosen:
            continue
        _rank, name, dx = chosen[kind]
        paths[kind] = os.path.join(folder, name)
        texture(mat, paths[kind], kind, projection, scale)
        if dx:
            _texset_flip_green(mat)
    if left:
        print("texture_set: not used: " + ", ".join(left))
    return paths


def _texset_flip_green(mat):
    """A DirectX normal map read as OpenGL: its green turned over between the image and the
    Normal Map node."""
    tree = _nodes(mat)
    normal_map = next(node for node in tree.nodes
                      if node.get("aif_into") == "normal" and node.type == 'NORMAL_MAP')
    link = normal_map.inputs["Color"].links[0]
    source = link.from_socket
    split = _tex_node(tree, "ShaderNodeSeparateColor", "normal")
    flip = _tex_node(tree, "ShaderNodeMath", "normal", operation='SUBTRACT')
    join = _tex_node(tree, "ShaderNodeCombineColor", "normal")
    flip.inputs[0].default_value = 1.0
    tree.links.new(source, split.inputs[0])
    tree.links.new(split.outputs[0], join.inputs[0])
    tree.links.new(split.outputs[1], flip.inputs[1])
    tree.links.new(flip.outputs[0], join.inputs[1])
    tree.links.new(split.outputs[2], join.inputs[2])
    tree.links.new(join.outputs[0], normal_map.inputs["Color"])


def _tex_image(path, data=False):
    """The image of a file, loaded once per file and color space: the next texture of it reuses
    the image (read again from the file, which may have changed). A file used as color and as
    data is two images. A relative path is one in the agent's directory, where steps run."""
    import difflib
    full = os.path.abspath(bpy.path.abspath(str(path)))
    if not os.path.isfile(full):
        folder = os.path.dirname(full)
        names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        close = difflib.get_close_matches(os.path.basename(full), names, 3)
        raise FileNotFoundError("no image file {:s}{:s}".format(
            str(path), ", close: " + ", ".join(close) if close else ""))
    for image in bpy.data.images:
        if image.source == 'FILE' and image.library is None and \
                (image.colorspace_settings.name == 'Non-Color') == data and \
                os.path.normcase(os.path.abspath(bpy.path.abspath(image.filepath))) == \
                os.path.normcase(full):
            image.reload()
            return image
    image = bpy.data.images.load(full, check_existing=False)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    return image


def _tex_mean(image):
    """The median color of the image, linear, for Workbench (look --fast) that shows a material
    or world in one color. None for a big image. The median: the sun of an HDRI is a few pixels
    a thousand times brighter than the rest."""
    import numpy as np
    width, height = image.size
    if not width or not height or width * height > _TEX_MEAN_PIXELS:
        return None
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    middle = np.clip(np.median(pixels.reshape(-1, 4)[:, :3], axis=0), 0.0, 1.0)
    # The pixels of a byte image are its stored values, sRGB; of a float image linear.
    return tuple(float(c) for c in middle) if image.is_float else col(tuple(
        float(c) for c in middle))


def texture(mat_or_name, path, kind="color", projection="UV", scale=1.0):
    """An image file into an input of a material: its color; as data (Non-Color) its roughness,
    metal, normal (through a Normal Map node), bump (a height, through a Bump node) or alpha
    (the alpha of the image, or its gray when it has none). projection UV reads the UV map of
    the mesh, BOX projects from the sides of the object and needs none. Returns the material."""
    into = _tex_into(kind)
    projection = str(projection).upper()
    if projection not in ("UV", "BOX"):
        raise ValueError("projection is UV (the UV map of the mesh) or BOX (needs none), not "
                         "{!r}".format(projection))
    image = _tex_image(path, into in _TEX_DATA)
    # depth: bits of a pixel, 32 for 8-bit RGBA. An image without alpha: its gray is the mask.
    output = "Alpha" if into == "alpha" and image.depth in (32, 64, 128) else "Color"
    mat = _tex_material(mat_or_name)
    tree, socket = _tex_target(mat, into)
    slot = _tex_slot(into)
    node = _tex_node(tree, "ShaderNodeTexImage", slot, image=image)
    if projection == "BOX":
        node.projection = 'BOX'
        node.projection_blend = 0.2
        tree.links.new(_tex_coords(tree, slot, "Object", scale), node.inputs["Vector"])
    elif _tex_scale(scale) != (1.0, 1.0, 1.0):
        tree.links.new(_tex_coords(tree, slot, "UV", scale), node.inputs["Vector"])
    _tex_feed(tree, node.outputs[output], socket, into)
    if into == "color":
        mean = _tex_mean(image)
        if mean is not None:
            mat.diffuse_color = (*mean, 1.0)
    return mat


def _tex_colors(colors):
    """RGBA of the colors of a pattern: "#rrggbb", sRGB (r, g, b), or numbers, which are gray
    as they are (linear): a roughness of 0.4 is 0.4."""
    if isinstance(colors, str) or len(colors) < 2:
        raise ValueError("colors: two or more, as ('#ffffff', '#000000'), or numbers (0.2, 0.8)")
    return [(float(c),) * 3 + (1.0,) if isinstance(c, (int, float)) else (*col(c), 1.0)
            for c in colors]


def _tex_start(mat, into):
    """(material, node tree, input socket, into, slot) for a pattern."""
    into = _tex_into(into)
    mat = _tex_material(mat)
    tree, socket = _tex_target(mat, into)
    return mat, tree, socket, into, _tex_slot(into)


def _tex_ramp(tree, slot, value, colors, low=0.0, high=1.0, steps=False):
    """A Color Ramp from the value to the colors, spread from low to high; steps: each color a
    band of its own, without blending."""
    ramp = _tex_node(tree, "ShaderNodeValToRGB", slot)
    elements = ramp.color_ramp.elements
    if steps:
        ramp.color_ramp.interpolation = 'CONSTANT'
    while len(elements) < len(colors):
        elements.new(1.0)
    # In this order: positions that grow, so no element moves past another.
    for i, (element, color) in enumerate(zip(elements, colors)):
        element.position = i / len(colors) if steps else \
            low + (high - low) * i / (len(colors) - 1)
        element.color = color
    tree.links.new(value, ramp.inputs[0])
    return ramp.outputs[0]


def _tex_pattern(mat, kind, into, scale, coords="Object"):
    """Start a pattern: (material, tree, input, into, slot, the node of the pattern), the node
    at the coordinates of the object, `scale` per unit of its mesh."""
    mat, tree, socket, into, slot = _tex_start(mat, into)
    node = _tex_node(tree, kind, slot)
    node.inputs["Scale"].default_value = scale
    if coords == "Object":
        tree.links.new(_tex_coords(tree, slot, "Object"), node.inputs["Vector"])
    else:
        tree.links.new(coords(tree, slot), node.inputs["Vector"])
    return mat, tree, socket, into, slot, node


def noise(mat, scale=5, detail=2, colors=("#ffffff", "#000000"), into="color"):
    """Cloudy noise: dirt, rock, clouds, uneven roughness. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexNoise", into, scale)
    node.inputs["Detail"].default_value = detail
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs[0], colors, *_TEX_NOISE_SPAN), socket,
              into)
    return mat


def voronoi(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """Cells: the first color in the middle of each, the last at its edge. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexVoronoi", into, scale)
    # Distance: 0 in the middle of a cell, about 0.7 at its corners.
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Distance"], colors, 0.0, 0.7), socket,
              into)
    return mat


def checker(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """A checkerboard in 3D, `scale` squares per unit of the mesh. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("checker: two colors")
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexChecker", into, scale)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def _tex_brick_coords(tree, slot):
    """Coordinates for bricks, a flat pattern: on a wall (x + y, z), so that the rows lie level
    whichever way the wall faces; where the mesh faces up or down, a floor, (x, y)."""
    coords = _tex_node(tree, "ShaderNodeTexCoord", slot)
    split = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Object"], split.inputs[0])
    along = _tex_node(tree, "ShaderNodeMath", slot, operation='ADD')
    tree.links.new(split.outputs["X"], along.inputs[0])
    tree.links.new(split.outputs["Y"], along.inputs[1])
    wall = _tex_node(tree, "ShaderNodeCombineXYZ", slot)
    tree.links.new(along.outputs[0], wall.inputs["X"])
    tree.links.new(split.outputs["Z"], wall.inputs["Y"])
    normal = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Normal"], normal.inputs[0])
    level = _tex_node(tree, "ShaderNodeMath", slot, operation='ABSOLUTE')
    tree.links.new(normal.outputs["Z"], level.inputs[0])
    floor = _tex_node(tree, "ShaderNodeMath", slot, operation='GREATER_THAN')
    tree.links.new(level.outputs[0], floor.inputs[0])
    floor.inputs[1].default_value = 0.7
    pick = _tex_node(tree, "ShaderNodeMix", slot, data_type='VECTOR')
    tree.links.new(floor.outputs[0], _tex_socket(pick.inputs, "Factor_Float"))
    tree.links.new(wall.outputs[0], _tex_socket(pick.inputs, "A_Vector"))
    tree.links.new(coords.outputs["Object"], _tex_socket(pick.inputs, "B_Vector"))
    return _tex_socket(pick.outputs, "Result_Vector")


def bricks(mat, scale=2.5, colors=("#a04a32", "#7c3a2a"), mortar="#c8c0b0", into="color"):
    """Bricks in rows, on walls that face any way and on floors; the bricks vary between the
    colors. As a bump the mortar is sunk. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("bricks: two colors, the bricks vary between them")
    mortar = _tex_colors([mortar, mortar])[0]
    mat, tree, socket, into, slot, node = _tex_pattern(
        mat, "ShaderNodeTexBrick", into, scale, _tex_brick_coords)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    node.inputs["Mortar"].default_value = mortar
    if into == "bump":
        # Its factor is 1 in the mortar: inverted, the mortar is low.
        _tex_feed(tree, node.outputs[1], socket, into, invert=True)
    else:
        _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def stripes(mat, scale=5, colors=("#ffffff", "#000000"), into="color", axis="Z"):
    """Bands of the colors in turn along the axis: "Z" level stripes on every side, "X", "XY"
    (diagonal) or a direction (x, y, z). `scale` rounds of all colors per unit of the mesh.
    Returns the material."""
    colors = _tex_colors(colors)
    if isinstance(axis, str):
        letters = axis.upper()
        if not letters or any(letter not in "XYZ" for letter in letters):
            raise ValueError("axis is X, Y, Z, a few of them (XZ) or (x, y, z)")
        direction = Vector([float(letter in letters) for letter in "XYZ"])
    else:
        direction = Vector(axis)
    if direction.length < 1e-9:
        raise ValueError("axis has no direction")
    mat, tree, socket, into, slot = _tex_start(mat, into)
    along = _tex_node(tree, "ShaderNodeVectorMath", slot, operation='DOT_PRODUCT')
    tree.links.new(_tex_coords(tree, slot, "Object"), along.inputs[0])
    along.inputs[1].default_value = direction.normalized() * scale
    rounds = _tex_node(tree, "ShaderNodeMath", slot, operation='FRACT')
    tree.links.new(along.outputs["Value"], rounds.inputs[0])
    _tex_feed(tree, _tex_ramp(tree, slot, rounds.outputs[0], colors, steps=True), socket, into)
    return mat


def _sky_world():
    """(world, its node tree, a Background node at its output): the world of the scene with
    its nodes replaced, made if the scene has none."""
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    tree.nodes.clear()
    background = tree.nodes.new("ShaderNodeBackground")
    out = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(background.outputs[0], out.inputs["Surface"])
    return scene.world, tree, background


def _sky_hdri_file(name):
    """The file of an HDRI: one of those Blender ships (datafiles/studiolights/world) by its
    name, or a file of the agent."""
    folder = bpy.utils.system_resource('DATAFILES', path=os.path.join(
        "studiolights", "world")) or ""
    files = {os.path.splitext(item)[0].lower(): os.path.join(folder, item)
             for item in (sorted(os.listdir(folder)) if os.path.isdir(folder) else [])
             if item.lower().endswith((".exr", ".hdr"))}
    text = str(name)
    if text.lower() in files:
        return files[text.lower()]
    if os.path.splitext(text)[1] or "/" in text or os.sep in text:
        return text
    raise ValueError("no HDRI {!r}: {:s}, or an image file".format(name, " ".join(files)))


def _hdri_sun(image):
    """(azimuth, elevation) in degrees of the brightest spot of an equirectangular image: the
    sun. Azimuth clockwise from +Y seen from above, as sky() has it, before any turn."""
    import numpy as np
    width, height = image.size
    if not width or not height:
        raise ValueError("the image {:s} has no pixels".format(image.name))
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    luma = pixels.reshape(height, width, 4)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722],
                                                                  np.float32)
    # The light of blocks of pixels, not one pixel: a small, very bright sun wins over a big
    # bright sky; at most 256 blocks across.
    size = max(1, width // 256)
    rows, cols = height // size, width // size
    blocks = luma[:rows * size, :cols * size].reshape(rows, size, cols, size).sum(axis=(1, 3))
    row, column = np.unravel_index(int(blocks.argmax()), blocks.shape)
    u = (column + 0.5) / cols
    v = (row + 0.5) / rows
    # Blender's equirectangular lookup: u = 0.5 - atan2(y, x) / 2 pi, v = 0.5 + asin(z) / pi;
    # the first row of pixels is the bottom.
    longitude, latitude = (0.5 - u) * 2 * math.pi, (v - 0.5) * math.pi
    x = math.cos(longitude) * math.cos(latitude)
    y = math.sin(longitude) * math.cos(latitude)
    return math.degrees(math.atan2(x, y)) % 360.0, math.degrees(latitude)


def _sun_azimuth(sun):
    """Azimuth in degrees, clockwise from +Y, of where the sun is: a number as it is, or a sun
    light (or its name): the side it shines from."""
    if isinstance(sun, (int, float)) and not isinstance(sun, bool):
        return float(sun) % 360.0
    ob = _object_of(sun, "sun")
    bpy.context.view_layer.update()
    # A light shines along its -Z: the sun is on its +Z.
    towards = ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
    if Vector((towards.x, towards.y)).length < 1e-6:
        raise ValueError("sun: {:s} shines straight down, it has no side".format(ob.name))
    return math.degrees(math.atan2(towards.x, towards.y)) % 360.0


def hdri(name="studio", strength=1.0, rot=0, sun=None):
    """The world lit by an HDRI: one that ships with Blender, by name, or an image file. rot
    turns it around Z, in degrees. sun: an azimuth (degrees clockwise from +Y) or a sun light:
    the HDRI turned so its sun (its brightest spot) is there, rot added. Returns the world;
    world["aif_hdri_sun"] = (azimuth, elevation) of its sun now."""
    image = _tex_image(_sky_hdri_file(name))
    found = _hdri_sun(image) if sun is not None else None
    if found is not None:
        rot = rot + _sun_azimuth(sun) - found[0]
    world, tree, background = _sky_world()
    coords = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot))
    environment = tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = image
    tree.links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    tree.links.new(mapping.outputs["Vector"], environment.inputs["Vector"])
    tree.links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    if found is not None:
        world["aif_hdri_sun"] = (round((found[0] + rot) % 360.0, 1), round(found[1], 1))
    elif "aif_hdri_sun" in world:
        del world["aif_hdri_sun"]
    # The background of Workbench (look --fast).
    mean = _tex_mean(image)
    if mean is not None:
        world.color = mean
    return world



def sky(elevation=35, rotation=0, strength=1.0):
    """A physical daylight sky with its sun as the world. The sun casts the shadows, in Cycles
    and in EEVEE (which takes it out of the world as a light): no sun light is needed. Its
    place: `elevation` degrees over the horizon, `rotation` degrees clockwise from +Y seen from
    above (90: from +X). Returns the world."""
    world, tree, background = _sky_world()
    node = tree.nodes.new("ShaderNodeTexSky")
    kinds = node.bl_rna.properties["sky_type"].enum_items.keys()
    kind = next((kind for kind in _SKY_TYPES if kind in kinds), None)
    if kind is None:
        raise RuntimeError("this Blender has no physical sky, only " + " ".join(kinds))
    node.sky_type = kind
    node.sun_elevation = math.radians(max(-90.0, min(90.0, elevation)))
    node.sun_rotation = math.radians(rotation % 360.0)
    exposure = tree.nodes.new("ShaderNodeMix")
    exposure.label = "Exposure"
    exposure.data_type = 'RGBA'
    exposure.blend_type = 'MULTIPLY'
    _tex_socket(exposure.inputs, "Factor_Float").default_value = 1.0
    _tex_socket(exposure.inputs, "B_Color").default_value = (_SKY_EXPOSURE,) * 3 + (1.0,)
    tree.links.new(node.outputs["Color"], _tex_socket(exposure.inputs, "A_Color"))
    tree.links.new(_tex_socket(exposure.outputs, "Result_Color"), background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast): a clear sky.
    world.color = col("#8fb0dc")
    return world


# -----------------------------------------------------------------------------
# Wave 30: the sun by the clock and fog in meters. An agent guesses the sun's angles for "late
# afternoon" and a volume density for "light mist"; these take the hour and the distance at
# which things fade.

# Below this elevation of the sun (degrees) the sky is dark: civil twilight ends.
_NIGHT = -6.0
# The world at night: a dark blue that lights a little.
_NIGHT_SKY = ("#0b1430", 0.08)


def time_of_day(hour, latitude=48.0, day=172, north=0.0, strength=1.0):
    """The sky of an hour of the day (0 to 24, solar time): the sun where it stands at that
    latitude (degrees, north +) on that day of the year (172: midsummer, 355: midwinter);
    north: degrees north is turned clockwise from +Y. After dusk a dark blue night sky:
    add lights("night"). Returns (elevation, rotation) of the sun in degrees, as sky() takes."""
    if not 0 <= hour <= 24:
        raise ValueError("time_of_day: hour is 0 to 24, not {!r}".format(hour))
    if not -90 <= latitude <= 90:
        raise ValueError("time_of_day: latitude is -90 to 90, not {!r}".format(latitude))
    lat = math.radians(latitude)
    tilt = math.radians(23.44) * math.sin(2 * math.pi * (day - 81) / 365.0)
    angle = math.radians(15.0 * (hour - 12.0))
    rise = math.asin(max(-1.0, min(1.0, math.sin(lat) * math.sin(tilt) +
                                   math.cos(lat) * math.cos(tilt) * math.cos(angle))))
    # Azimuth clockwise from north: 90 east, 180 south.
    azimuth = math.degrees(math.atan2(math.sin(angle), math.cos(angle) * math.sin(lat) -
                                      math.tan(tilt) * math.cos(lat))) + 180.0
    elevation = math.degrees(rise)
    rotation = (azimuth + north) % 360.0
    if elevation < _NIGHT:
        _sky_world()
        world(_NIGHT_SKY[0], _NIGHT_SKY[1] * strength)
    else:
        sky(elevation, rotation, strength)
    return round(elevation, 1), round(rotation, 1)


def _fog_remove():
    """Take away the fog that fog() made: its box, and its mesh and material once unused."""
    box = bpy.data.objects.get("Fog")
    if box is not None and box.get("aif_fog"):
        data = box.data
        bpy.data.objects.remove(box)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)


def fog(distance=50.0, color="#dde3ea", height=None):
    """Fog: what is distance meters away fades to 5 % of its color (mist 200, fog 30, thick
    10). A box "Fog" of it holds the scene and the camera; height: only a layer that many
    meters deep over the lowest point of the scene. The sky shows through, faded at the
    horizon. Again: replaced; None or 0 takes it away. Cycles and EEVEE, not look --fast.
    Returns the box."""
    scene = bpy.context.scene
    _fog_remove()
    if not distance:
        return None
    if distance < 0:
        raise ValueError("fog: distance is meters, more than 0, not {!r}".format(distance))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in scene.objects if _has_surface(ob)
              for corner in ob.evaluated_get(depsgraph).bound_box]
    if not points:
        raise ValueError("fog: the fog fills the space of the scene: add objects first")
    eye = scene.camera.matrix_world.translation.copy() if scene.camera else None
    around = points + ([eye] if eye is not None and height is None else [])
    low = Vector([min(p[i] for p in around) for i in range(3)])
    high = Vector([max(p[i] for p in around) for i in range(3)])
    pad = 0.1 * max(high.x - low.x, high.y - low.y, 1.0)
    x0, y0, x1, y1 = low.x - pad, low.y - pad, high.x + pad, high.y + pad
    z0 = min(p.z for p in points)
    z1 = z0 + float(height) if height is not None else high.z + pad
    if z1 <= z0:
        raise ValueError("fog: height is meters over the ground, more than 0, not "
                         "{!r}".format(height))
    data = bpy.data.meshes.new("Fog")
    data.from_pydata([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                      (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [],
                     [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                      (3, 0, 4, 7)])
    mat, tree = material("Fog")
    node = tree.nodes.new("ShaderNodeVolumePrincipled")
    node.inputs["Color"].default_value = (*col(color), 1.0)
    # Light that goes d meters through it keeps exp(-density d): 5 % at the distance.
    node.inputs["Density"].default_value = math.log(20.0) / distance
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], out.inputs["Volume"])
    box = bpy.data.objects.new("Fog", data)
    bpy.context.collection.objects.link(box)
    box["aif_fog"] = True
    data.materials.append(mat)
    # look --fast (Workbench) would show it as a solid box, and frame() would fit it.
    box.display_type = 'WIRE'
    box.hide_select = True
    # EEVEE draws volumes only up to volumetric_end from the camera: as far as the box goes.
    if eye is not None:
        corners = [Vector((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        far = max((corner - eye).length for corner in corners)
        eevee = scene.eevee
        if hasattr(eevee, "volumetric_end") and far > eevee.volumetric_end:
            eevee.volumetric_end = far
    return box


def _volume_only(ob):
    """True for a mesh that is only a volume, fog or smoke: its materials have no surface."""
    materials = [slot.material for slot in ob.material_slots]
    if not materials or None in materials:
        return False
    for mat in materials:
        tree = mat.node_tree
        outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'] if tree else []
        if not outputs or any(out.inputs["Surface"].is_linked for out in outputs) or \
                not any(out.inputs["Volume"].is_linked for out in outputs):
            return False
    return True


# -----------------------------------------------------------------------------
# Wave 8, light and camera: a light rig sized to its subject, aiming, depth of field, a
# turntable, following a path, and exposure from a test render. The agent guesses energies and
# Euler angles otherwise: a 500 W light is too dark for a house and burns a coin out.

# Lights of a style: (name, kind, azimuth, elevation, share of the key's irradiance, color).
# Azimuth in degrees around the subject, 0 the side the camera looks from, positive to its left.
_RIG = {
    "studio": (("Key", 'AREA', 45, 40, 1.0, "#fff4e8"), ("Fill", 'AREA', -60, 20, 0.35, "#e8f0ff"),
               ("Rim", 'AREA', 160, 45, 0.6, "#ffffff")),
    "product": (("Key", 'AREA', 30, 50, 1.0, "#ffffff"), ("Fill", 'AREA', -45, 25, 0.5, "#ffffff"),
                ("Top", 'AREA', 0, 89, 0.6, "#ffffff")),
    "outdoor": (("Sun", 'SUN', 35, 50, 1.0, "#fff1dc"), ("Sky Fill", 'AREA', -120, 60, 0.25,
                                                         "#bcd4ff")),
    "night": (("Moon", 'AREA', 60, 35, 0.35, "#9fb6ff"), ("Lamp", 'POINT', -40, 15, 0.6,
                                                          "#ffb46b")),
}
# Irradiance of the key on the subject, in W/m2: as bright as sun(3) in the Standard view.
_RIG_KEY = 3.0
# Lights stand this many radii of the subject away: far enough for even light, near for shadow.
_RIG_DISTANCE = 3.0


def _cam_bounds(objects):
    """(center, radius) of the world boxes of the objects (names too); None: the subjects that
    frame() takes."""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    points = [ob.matrix_world @ Vector(corner)
              for ob in (o.evaluated_get(depsgraph) for o in objects) for corner in ob.bound_box]
    if not points:
        raise ValueError("no objects to light or frame: add some first")
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    return (low + high) / 2, max(1e-3, (high - low).length / 2)


def aim(ob, target):
    """Turn ob (camera, light, anything) so it looks at target, a point or an object: its -Z
    axis, as cameras and lights look. A tracking constraint moves its target instead."""
    point = _aim_point(target)
    for con in ob.constraints:
        if con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute:
            if con.target.type == 'EMPTY':
                con.target.location = point
                bpy.context.view_layer.update()
                return ob
    bpy.context.view_layer.update()
    direction = point - ob.matrix_world.translation
    if direction.length < 1e-9:
        raise ValueError("{:s} is at the point it should look at".format(ob.name))
    ob.rotation_mode = 'XYZ'
    ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    # So that code right after reads the new direction in matrix_world.
    bpy.context.view_layer.update()
    return ob


def lights(style="studio", target=None, strength=1.0, ratio=None):
    """Lights for the subject: placed around it by its size, aimed at it, as bright on it
    whatever its size. style studio (key, fill, rim), product (soft, from above), outdoor (a
    sun and the blue of the sky) or night. ratio: the key that many times as bright as the
    fill (2 soft, 4 dramatic, 8 low key); None: the style's own. Lights of the names of the
    style are replaced. Returns them."""
    if style not in _RIG:
        raise ValueError("no style {!r}, use: {:s}".format(style, " ".join(_RIG)))
    if ratio is not None:
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or ratio < 1:
            raise ValueError("lights: ratio is the key to the fill, 1 or more (2 soft, 4 "
                             "dramatic, 8 low key), not {!r}".format(ratio))
        if not any("Fill" in row[0] for row in _RIG[style]):
            raise ValueError("lights: style {:s} has no fill light to set a ratio to: {:s} "
                             "have one".format(style, " ".join(
                                 name for name, rig in _RIG.items()
                                 if any("Fill" in row[0] for row in rig))))
    center, radius = _cam_bounds(target)
    scene = bpy.context.scene
    # The side the camera looks from, so the key comes from the front, not from behind.
    view = (scene.camera.matrix_world.translation - center) if scene.camera else Vector((0, -1, 0))
    front = math.atan2(view.y, view.x)
    distance = _RIG_DISTANCE * radius
    made = []
    for name, kind, azimuth, elevation, share, color in _RIG[style]:
        if ratio is not None and "Fill" in name:
            share = 1.0 / ratio
        turn, rise = front + math.radians(azimuth), math.radians(elevation)
        loc = center + distance * Vector((math.cos(turn) * math.cos(rise),
                                          math.sin(turn) * math.cos(rise), math.sin(rise)))
        irradiance = _RIG_KEY * share * strength
        if kind == 'SUN':
            # A sun is given as irradiance already.
            ob = light(kind, name, irradiance, loc=loc, color=color, target=center)
        elif kind == 'POINT':
            # A point light of P watts gives P / (4 pi d^2) at distance d.
            ob = light(kind, name, irradiance * 4 * math.pi * distance ** 2, loc=loc,
                       color=color, target=center, shadow_soft_size=0.2 * radius)
        else:
            # An area light of P watts gives about P / (pi d^2) in front of it.
            ob = light(kind, name, irradiance * math.pi * distance ** 2, loc=loc, color=color,
                       target=center, size=radius)
        made.append(ob)
    return made


def light_link(light, objects, mode="only", shadows=False):
    """Which objects a light lights: mode "only" lights the objects and nothing else, "exclude"
    everything but them. shadows=True: also only they (or all but them) cast its shadows. An
    object that glows can be the light too. objects None or []: it lights all again. Cycles
    (EEVEE from Blender 4.3 on). Returns the collection of the link, "Link Name"."""
    light = _object_of(light, "light")
    if mode not in ("only", "exclude"):
        raise ValueError("light_link: mode is \"only\" or \"exclude\", not {!r}".format(mode))
    name = "Link " + light.name
    links = light.light_linking
    if not objects:
        links.receiver_collection = None
        links.blocker_collection = None
        old = bpy.data.collections.get(name)
        if old is not None and not old.users:
            bpy.data.collections.remove(old)
        return None
    objects = [objects] if isinstance(objects, (str, bpy.types.Object)) else list(objects)
    objects = [_object_of(ob, "objects") for ob in objects]
    group = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    for ob in list(group.objects):
        group.objects.unlink(ob)
    for ob in objects:
        group.objects.link(ob)
    state = 'INCLUDE' if mode == "only" else 'EXCLUDE'
    for item in group.collection_objects:
        item.light_linking.link_state = state
    links.receiver_collection = group
    links.blocker_collection = group if shadows else None
    return group


def _lens_points(ob):
    """World points (n x 3) of an evaluated object: its vertices, else the corners of its box."""
    import numpy as np
    if ob.type == 'MESH' and len(ob.data.vertices):
        local = np.empty(len(ob.data.vertices) * 3, dtype=np.float64)
        ob.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = np.array([tuple(corner) for corner in ob.bound_box], dtype=np.float64)
    matrix = np.array(ob.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _lens_frame(cam, scene):
    """(width, height) of the camera's picture: in meters for an orthographic one, else as the
    tangent of the half angle, twice (meters per meter of depth)."""
    corners = cam.data.view_frame(scene=scene)
    width = max(c.x for c in corners) - min(c.x for c in corners)
    height = max(c.y for c in corners) - min(c.y for c in corners)
    if cam.data.type == 'ORTHO':
        return width, height
    depth = -corners[0].z
    return width / depth, height / depth


def lens_for(target=None, fill=0.6, cam=None):
    """Set the focal length at which target (an object, names, None: the subjects frame() takes)
    fills that share of the picture: of its height, or of its width where that is the tighter
    side; 1 fills it, more is a close-up past the edges. The camera is not moved nor turned:
    aim() or compose() first. An orthographic camera gets its scale. Returns the value set."""
    import numpy as np
    cam = _move_cam(cam)
    if isinstance(fill, bool) or not isinstance(fill, (int, float)) or not 0 < fill <= 4:
        raise ValueError("lens_for: fill is the share of the picture the target fills, over 0 "
                         "and at most 4, not {!r}".format(fill))
    data = cam.data
    if data.type not in {'PERSP', 'ORTHO'}:
        raise ValueError("lens_for: {:s} is panoramic, it has no lens to set".format(cam.name))
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if target is None:
        objects = _subjects(scene, depsgraph)
    else:
        objects = [target] if isinstance(target, (str, bpy.types.Object)) else list(target)
        objects = [_object_of(ob, "target") for ob in objects]
    if not objects:
        raise ValueError("lens_for: nothing to fill the picture with: add objects first")
    points = np.concatenate([_lens_points(ob.evaluated_get(depsgraph)) for ob in objects])
    to_camera = np.array(cam.evaluated_get(depsgraph).matrix_world.normalized().inverted())
    local = points @ to_camera[:3, :3].T + to_camera[:3, 3]
    width, height = _lens_frame(cam, scene)
    if data.type == 'PERSP':
        depth = -local[:, 2]
        if (depth <= data.clip_start).any():
            raise ValueError("lens_for: {:s} reaches behind the camera or around it, no lens "
                             "frames that: move the camera back".format(
                                 ", ".join(ob.name for ob in objects[:3])))
        x, y = local[:, 0] / depth, local[:, 1] / depth
    else:
        x, y = local[:, 0], local[:, 1]
    share = max((x.max() - x.min()) / width, (y.max() - y.min()) / height)
    if share <= 1e-9:
        raise ValueError("lens_for: the target has no size on the picture")
    # Seen through a lens twice as long, all is twice as big: one step is exact.
    if data.type == 'ORTHO':
        data.ortho_scale = max(1e-3, data.ortho_scale * share / fill)
        return round(data.ortho_scale, 4)
    data.lens = max(1.0, min(5000.0, data.lens * fill / share))
    return round(data.lens, 2)


def _focus_depth(cam, point):
    """How far in front of the camera a world point is, along its view: what the depth of field
    measures."""
    return -(cam.matrix_world.inverted() @ Vector(point)).z


def _focus_fstop(cam, distance, near, blur):
    """The f-stop at which what stands behind the focus distance blurs by `blur` of the
    picture's width: the nearest object whose middle is clearly farther (a fifth) and on the
    picture, not those in `near`; nothing behind: the far distance. A point at depth d, sharp at
    s, blurs on the sensor to a disk f * f / N * (d - s) / (d * (s - f)) wide."""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    width, height = _lens_frame(cam, scene)
    focal = cam.data.lens / 1000.0
    if distance <= focal * 1.01:
        raise ValueError("focus: the focus distance {:.3g} m is inside the lens".format(distance))
    to_camera = cam.matrix_world.inverted()
    behind = []
    for ob in scene.objects:
        if ob in near or ob.hide_render or not _has_surface(ob):
            continue
        evaluated = ob.evaluated_get(depsgraph)
        corners = [to_camera @ (evaluated.matrix_world @ Vector(c)) for c in evaluated.bound_box]
        middle = sum(corners, Vector()) / 8.0
        depth = -middle.z
        if depth > 1.2 * distance and abs(middle.x / depth) < 0.6 * width and \
                abs(middle.y / depth) < 0.6 * height:
            behind.append(depth)
    spread = 1.0 if not behind else (min(behind) - distance) / min(behind)
    # The sensor's width is the picture's width in tangent units times the focal length.
    fstop = focal * spread / ((distance - focal) * blur * width)
    return max(0.1, min(128.0, float("{:.2g}".format(fstop))))


def focus(cam=None, target=None, fstop=2.8, blur=0.01):
    """Depth of field: cam (the scene camera by default) is sharp at target, an object or a
    distance in meters, and blurs what is nearer or farther; smaller fstop, more blur.
    fstop=None turns it off. fstop="auto": the f-stop at which what stands behind target (the
    nearest object clearly farther, else the far distance) blurs by blur, a share of the
    picture's width (0.01 is soft, 0.03 strong); cam.data.dof.aperture_fstop has it.
    Returns the camera."""
    cam = cam or bpy.context.scene.camera
    if isinstance(cam, str):
        cam = _object_of(cam, "camera")
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)")
    dof = cam.data.dof
    if fstop is None:
        dof.use_dof = False
        return cam
    auto = isinstance(fstop, str)
    if auto and fstop != "auto":
        raise ValueError("focus: fstop is a number, \"auto\" or None, not {!r}".format(fstop))
    if auto and (isinstance(blur, bool) or not isinstance(blur, (int, float)) or
                 not 0 < blur < 1):
        raise ValueError("focus: blur is a share of the picture's width, over 0 and under 1 "
                         "(0.01 soft, 0.03 strong), not {!r}".format(blur))
    if auto and cam.data.type != 'PERSP':
        raise ValueError("focus: fstop=\"auto\" needs a perspective camera, {:s} is {:s}".format(
            cam.name, cam.data.type))
    near = []
    if isinstance(target, (bpy.types.Object, str)):
        dof.focus_object = _object_of(target, "target") if isinstance(target, str) else target
        near = [dof.focus_object]
        bpy.context.view_layer.update()
        distance = _focus_depth(cam, dof.focus_object.matrix_world.translation)
    else:
        dof.focus_object = None
        if target is None:
            center, _radius = _cam_bounds(None)
            target = (center - cam.matrix_world.translation).length
            near = _subjects(bpy.context.scene, bpy.context.evaluated_depsgraph_get())
        dof.focus_distance = float(target)
        distance = float(target)
    dof.use_dof = True
    dof.aperture_fstop = _focus_fstop(cam, distance, near, blur) if auto else fstop
    return cam



def turntable(objects=None, turns=1, cam=None, height=0.3, lens=50):
    """The camera goes around the objects (None: the subjects of frame()) once per `turns`
    over the frame range, at the same speed, with no frame twice where it loops. The camera
    rides on an empty "Turntable" at their middle; without one a camera is made that frames
    them. Returns the camera."""
    scene = bpy.context.scene
    center, radius = _cam_bounds(objects)
    if cam is None:
        cam = scene.camera
    if cam is None:
        distance = 2.5 * radius / math.tan(math.radians(25))
        cam = camera(center + Vector((0, -distance, distance * height)), center, lens=lens)
        frame(objects, cam)
    pivot = bpy.data.objects.new("Turntable", None)
    bpy.context.collection.objects.link(pivot)
    pivot = _replace("Turntable", pivot)
    pivot.location = center
    bpy.context.view_layer.update()
    world = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    cam.matrix_world = world
    frames = scene.frame_end - scene.frame_start + 1
    # The last frame stops one step before the first again: a loop shows no frame twice.
    end = 2 * math.pi * turns * (frames - 1) / max(1, frames)
    key(pivot, scene.frame_start, rotation_euler=(0, 0, 0))
    key(pivot, scene.frame_end, rotation_euler=(0, 0, end))
    return cam


def follow(ob, path, frames=None, turn=True):
    """ob goes along the curve path (an object or name) from its start to its end over the
    frames (start, end), the scene's range by default, at even speed; turn: its Y axis points
    where it goes, Z up. Returns ob."""
    scene = bpy.context.scene
    path = bpy.data.objects[path] if isinstance(path, str) else path
    if path.type != 'CURVE':
        raise ValueError("{:s} is no curve: make one with curve(...)".format(path.name))
    start, end = frames or (scene.frame_start, scene.frame_end)
    con = next((c for c in ob.constraints if c.type == 'FOLLOW_PATH'), None) or \
        ob.constraints.new('FOLLOW_PATH')
    con.target = path
    con.use_fixed_location = True
    con.use_curve_follow = turn
    con.forward_axis = 'FORWARD_Y'
    con.up_axis = 'UP_Z'
    path.data.use_path = True
    # The constraint adds the path's place to ob's own: ob starts at the origin.
    ob.location = (0, 0, 0)
    con.offset_factor = 0.0
    con.keyframe_insert("offset_factor", frame=start)
    con.offset_factor = 1.0
    con.keyframe_insert("offset_factor", frame=end)
    for fcurve in _fcurves(ob):
        if fcurve.data_path.endswith("offset_factor"):
            for point in fcurve.keyframe_points:
                point.interpolation = 'LINEAR'
    return ob


# -----------------------------------------------------------------------------
# Wave 31, camera moves: a push in, an arc around the subject, a rise, a camera in the hand,
# and the subject placed on a third of the picture. By hand each is keys of a place that the
# agent works out with trigonometry, and a shake that turns a tracked camera does nothing.

def _move_cam(cam):
    """The camera a move works on: the one given (or its name), else the scene's."""
    cam = bpy.data.objects.get(cam) if isinstance(cam, str) else (cam or bpy.context.scene.camera)
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)")
    return cam


def _move_frames(frames):
    """(start, end) of a move: the frames given, else the scene's range."""
    scene = bpy.context.scene
    start, end = frames if frames is not None else (scene.frame_start, scene.frame_end)
    if not end > start:
        raise ValueError("frames: (start, end) with end after start, not {!r}; a still has "
                         "no move: clear(N) frames first".format((start, end)))
    return int(start), int(end)


def _move_tracker(cam):
    """The object a TRACK_TO or DAMPED_TRACK constraint keeps the camera looking at, or None."""
    for con in cam.constraints:
        if con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute and \
                con.influence > 0:
            return con.target
    return None


def _move_aim(cam):
    """The point the camera looks at: its target, else the middle of the subjects as far along
    its view."""
    tracker = _move_tracker(cam)
    if tracker is not None:
        return tracker.matrix_world.translation.copy()
    eye = cam.matrix_world.translation
    forward = cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    try:
        center, _radius = _cam_bounds(None)
        distance = max(0.1, (center - eye).dot(forward.normalized()))
    except ValueError:
        distance = 10.0
    return eye + forward.normalized() * distance


def _move_key(cam, frame, place, look, interp):
    """Key the camera at a place in the world at frame; one that no constraint aims turned to
    look at the point `look`."""
    parent = cam.parent
    cam.location = place if parent is None else \
        (parent.matrix_world @ cam.matrix_parent_inverse).inverted() @ place
    key(cam, frame, "location", interp=interp)
    if _move_tracker(cam) is None:
        turn = (look - place).to_track_quat('-Z', 'Y').to_euler('XYZ', cam.rotation_euler)
        cam.rotation_mode = 'XYZ'
        cam.rotation_euler = turn
        key(cam, frame, "rotation_euler", interp=interp)


def _move_apply(cam, frames, change, ease):
    """Key the camera on every frame from the start of the move to the last frame of the scene
    or of its keys: change(place, aim, t) is its new place, t the share of the move done there
    (eased: slow at both ends), 1 after it. So a move goes on top of the motion there is, and
    one after another adds up."""
    scene = bpy.context.scene
    start, end = _move_frames(frames)
    now = scene.frame_current
    last = max([end, scene.frame_end] + [int(point.co.x) for curve in fcurves(cam, "location")
                                         for point in curve.keyframe_points])
    path = []
    try:
        for frame in range(start, last + 1):
            scene.frame_set(frame)
            path.append((frame, cam.matrix_world.translation.copy(), _move_aim(cam)))
        places = []
        for frame, place, aim in path:
            t = min(1.0, (frame - start) / (end - start))
            places.append((frame, change(place, aim, t * t * (3.0 - 2.0 * t) if ease else t),
                           aim))
        for frame, place, aim in places:
            _move_key(cam, frame, place, aim, "LINEAR")
    finally:
        scene.frame_set(now)
    return cam


def dolly(distance=2.0, frames=None, cam=None, ease=True):
    """The camera moves distance meters toward what it looks at (negative: away), over frames
    (start, end), the scene's range by default; ease: it starts and stops softly. On top of the
    motion it has. Returns it."""
    cam = _move_cam(cam)
    start, _end = _move_frames(frames)
    scene = bpy.context.scene
    now = scene.frame_current
    scene.frame_set(start)
    eye, aim = cam.matrix_world.translation.copy(), _move_aim(cam)
    scene.frame_set(now)
    if distance >= (aim - eye).length:
        raise ValueError("dolly: the camera is {:.3g} m from what it looks at, {:g} m would go "
                         "through it".format((aim - eye).length, distance))
    return _move_apply(cam, frames, lambda place, aim, t: place + (aim - place).normalized() *
                       distance * t, ease)


def orbit(degrees=90, frames=None, cam=None, target=None, ease=True):
    """The camera goes degrees around target (a point, an object; None: what it looks at) on a
    level circle, counterclockwise seen from above, over frames (start, end), the scene's range
    by default, looking at what it looks at. On top of the motion it has. Returns it."""
    cam = _move_cam(cam)
    fixed = _aim_point(target) if target is not None else None

    def change(place, aim, t):
        center = fixed if fixed is not None else aim
        turn = Matrix.Rotation(math.radians(degrees) * t, 3, 'Z')
        middle = Vector((center.x, center.y, place.z))
        return middle + turn @ (place - middle)
    return _move_apply(cam, frames, change, ease)


def crane(height=3.0, frames=None, cam=None, ease=True):
    """The camera rises height meters (negative: sinks) over frames (start, end), the scene's
    range by default, still looking at what it looks at. On top of the motion it has. Returns
    it."""
    cam = _move_cam(cam)
    return _move_apply(cam, frames, lambda place, aim, t: place + Vector((0.0, 0.0, height * t)),
                       ease)


# handheld(): a hand sways the view up to about a degree, mostly less, one and a half times a
# second; the body moves it a centimeter or two, slower.
_HANDHELD = (1.0, 1.5, 0.02, 0.7)


def handheld(strength=1.0, cam=None, seed=0):
    """The camera held in the hand: the view sways a little, slowly, on top of its motion.
    strength 1 a steady hand, 3 walking; 0 takes it away. A camera that aims at a target sways
    by its target. Returns it."""
    cam = _move_cam(cam)
    scene = bpy.context.scene
    tracker = _move_tracker(cam)
    for owner, path in ((cam, "location"), (cam, "rotation_euler"), (tracker, "location")):
        if owner is None:
            continue
        for curve in fcurves(owner, path):
            for mod in [m for m in curve.modifiers if m.type == 'NOISE']:
                curve.modifiers.remove(mod)
    if not strength:
        return cam
    fps = scene.render.fps / scene.render.fps_base
    angle, sway, drift, slow = _HANDHELD
    if tracker is not None:
        bpy.context.view_layer.update()
        distance = (tracker.matrix_world.translation - cam.matrix_world.translation).length
        shake(tracker, distance * math.tan(math.radians(angle * strength)), fps / sway,
              "location", seed)
    else:
        shake(cam, angle * strength, fps / sway, "rotation_euler", seed)
    shake(cam, drift * strength, fps / slow, "location", seed + 3)
    return cam


# compose(): where the middle of the subject goes on the picture, (x, y) from the bottom left.
_COMPOSE = {"thirds": ((1 / 3, 1 / 3), (2 / 3, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 2 / 3)),
            "golden": ((0.382, 0.382), (0.618, 0.382), (0.382, 0.618), (0.618, 0.618)),
            "center": ((0.5, 0.5),)}


def _compose_place(cam, scene, point, matrix):
    """(x, y) of a world point on the picture of the camera at the matrix, 0 to 1."""
    corners = cam.data.view_frame(scene=scene)
    xs, ys = [c.x for c in corners], [c.y for c in corners]
    depth = -corners[0].z
    local = matrix.inverted() @ point
    if cam.data.type == 'ORTHO':
        x, y = local.x, local.y
    else:
        if local.z >= -1e-6:
            return None
        x, y = local.x * depth / -local.z, local.y * depth / -local.z
    return ((x - min(xs)) / (max(xs) - min(xs)), (y - min(ys)) / (max(ys) - min(ys)))


def compose(rule="thirds", target=None, at=None, cam=None):
    """Turn the camera (no roll, the horizon stays level) so the middle of target (None: the
    subjects) lies on a point of the rule: thirds (where the lines of thirds cross), golden, or
    center. at: "left", "right", "top", "bottom", "top left" ...; None: the point nearest to
    where it is now. A camera aimed at a target gets its target moved. Returns (x, y) where the
    middle is now, from the bottom left, 0 to 1."""
    cam = _move_cam(cam)
    scene = bpy.context.scene
    if rule not in _COMPOSE:
        raise ValueError("compose: rule is {:s}, not {!r}".format(" ".join(_COMPOSE), rule))
    if target is None or isinstance(target, (str, bpy.types.Object)) or (
            isinstance(target, (list, tuple)) and target and
            isinstance(target[0], (str, bpy.types.Object))):
        center, _radius = _cam_bounds(target)
    else:
        center = Vector(target)
    bpy.context.view_layer.update()
    eye = cam.matrix_world.translation.copy()
    points = list(_COMPOSE[rule])
    if at:
        words = str(at).lower().split()
        wanted = {"left": lambda p: p[0] < 0.5, "right": lambda p: p[0] > 0.5,
                  "top": lambda p: p[1] > 0.5, "bottom": lambda p: p[1] < 0.5}
        unknown = [w for w in words if w not in wanted]
        if unknown:
            raise ValueError("compose: at is left right top bottom or two of them, not "
                             "{!r}".format(at))
        points = [p for p in points if all(wanted[w](p) for w in words)] or points
    now = _compose_place(cam, scene, center, cam.matrix_world) or (0.5, 0.5)
    goal = min(points, key=lambda p: (p[0] - now[0]) ** 2 + (p[1] - now[1]) ** 2)

    def matrix(yaw, pitch):
        forward = Vector((math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw),
                          math.sin(pitch)))
        return Matrix.Translation(eye) @ forward.to_track_quat('-Z', 'Y').to_matrix().to_4x4()

    direction = (center - eye).normalized()
    yaw, pitch = math.atan2(direction.y, direction.x), math.asin(max(-1.0, min(1.0,
                                                                             direction.z)))
    step = 1e-4
    for _round in range(30):
        place = _compose_place(cam, scene, center, matrix(yaw, pitch))
        if place is None:
            break
        error = (goal[0] - place[0], goal[1] - place[1])
        if abs(error[0]) < 1e-5 and abs(error[1]) < 1e-5:
            break
        # Newton: how far the place moves for a small turn each way.
        right = _compose_place(cam, scene, center, matrix(yaw + step, pitch))
        up = _compose_place(cam, scene, center, matrix(yaw, pitch + step))
        a, b = (right[0] - place[0]) / step, (up[0] - place[0]) / step
        c, d = (right[1] - place[1]) / step, (up[1] - place[1]) / step
        det = a * d - b * c
        if abs(det) < 1e-12:
            break
        yaw += (d * error[0] - b * error[1]) / det
        pitch += (a * error[1] - c * error[0]) / det
        pitch = max(-1.55, min(1.55, pitch))
    final = matrix(yaw, pitch)
    tracker = _move_tracker(cam)
    if tracker is not None:
        forward = final.to_3x3() @ Vector((0.0, 0.0, -1.0))
        tracker.location = eye + forward * (center - eye).length if tracker.parent is None else \
            tracker.parent.matrix_world.inverted() @ (eye + forward * (center - eye).length)
        if fcurves(tracker, "location"):
            key(tracker, scene.frame_current, "location")
    else:
        cam.rotation_mode = 'XYZ'
        cam.rotation_euler = final.to_euler('XYZ', cam.rotation_euler)
        if fcurves(cam, "rotation_euler"):
            key(cam, scene.frame_current, "rotation_euler")
    bpy.context.view_layer.update()
    place = _compose_place(cam, scene, center, cam.matrix_world) or (0.5, 0.5)
    return round(place[0], 3), round(place[1], 3)


def exposure(target=0.45, width=48, every=None):
    """Set the exposure of the view so the picture's mean brightness is about target (0 to 1):
    renders it small with the scene's engine a few times. every=N: measured on every Nth frame
    of the range (and the last) and keyed there, so the brightness stays as the light changes,
    as an eye adapts; frames too dark to measure take their neighbors'. Again: replaced.
    Returns the exposure in stops, with every a list of (frame, stops)."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    view = scene.view_settings
    keep = (render.filepath, render.resolution_percentage)
    now = scene.frame_current
    # Keys of the exposure from before would set it back at every frame.
    for curve in list(_fcurves(scene)):
        if curve.data_path == "view_settings.exposure":
            _exposure_unkey(scene, curve)
    before = view.exposure
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "exposure.png")
        try:
            render.resolution_percentage = max(1, min(100, math.ceil(
                100 * width / render.resolution_x)))
            if every is None:
                stops, mean = _exposure_find(scene, png, target, before)
                if mean < 0.5 * target:
                    # Black, or nearly: more stops only make noise bright. Put it back.
                    view.exposure = before
                    raise RuntimeError("too little light to expose: the picture stays at {:.3f} "
                                       "even at {:+g} stops, add lights".format(mean, stops))
                return stops
            if not isinstance(every, int) or every < 1:
                raise ValueError("exposure: every is a number of frames, 1 or more, not "
                                 "{!r}".format(every))
            frames = list(range(scene.frame_start, scene.frame_end + 1, every))
            if frames[-1] != scene.frame_end:
                frames.append(scene.frame_end)
            found, stops = [], before
            for frame in frames:
                scene.frame_set(frame)
                stops, mean = _exposure_find(scene, png, target, stops)
                if mean >= 0.5 * target:
                    found.append((frame, round(stops, 3)))
                else:
                    stops = found[-1][1] if found else before
            if not found:
                view.exposure = before
                raise RuntimeError("too little light to expose in any frame measured: add "
                                   "lights")
            for frame, value in found:
                view.exposure = value
                scene.keyframe_insert("view_settings.exposure", frame=frame)
            for curve in _fcurves(scene):
                if curve.data_path == "view_settings.exposure":
                    for point in curve.keyframe_points:
                        point.interpolation = 'LINEAR'
            return found
        finally:
            render.filepath, render.resolution_percentage = keep
            scene.frame_set(now)


def _exposure_unkey(scene, curve):
    """Remove an F-curve of the scene's action (in its channelbag from Blender 4.4 on)."""
    anim = scene.animation_data
    if hasattr(anim, "action_slot"):
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
        bag.fcurves.remove(curve)
    else:
        anim.action.fcurves.remove(curve)


def _exposure_find(scene, png, target, stops):
    """(stops, mean): the exposure at which the current frame's mean brightness is about target,
    from stops on, a few small renders; the mean last measured."""
    import numpy as np
    view = scene.view_settings
    render = scene.render
    mean = 0.0
    for _round in range(4):
        view.exposure = stops
        with _png(render.image_settings):
            render.filepath = png
            _render_still()
        pixels = aif_pixels(png)[:, :, :3]
        mean = float((pixels @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean())
        if abs(mean - target) < 0.02 or mean <= 0.0:
            break
        # The view's curve is about a power of 1 / 2.2: twice the light is about 1.37 times
        # the brightness. Steps are capped, a nearly black start overshoots else.
        step = 2.2 * math.log2(target / mean)
        stops = max(-10.0, min(10.0, stops + max(-3.0, min(3.0, step))))
    view.exposure = stops
    return stops, mean



# -----------------------------------------------------------------------------
# Wave 9, animation: the F-curves of Blender 5 (they live in channelbags of slotted actions, so
# ob.animation_data.action.fcurves, which LLMs write from memory, fails), repeating motion and
# shaking without key after key.

def _anim_owner(ob, path):
    """(ID that holds the property, its path there): "data.energy" is on ob.data."""
    if path and path.startswith("data."):
        return ob.data, path[5:]
    return ob, path


def fcurves(ob, path=None):
    """The F-curves of ob (and of ob.data for paths "data.x"), Blender 5 slotted actions
    included; path filters them: "location", "rotation_euler", "data.energy". Returns a list."""
    import re
    # "location[2]" is one curve: its path and its index.
    match = re.fullmatch(r"(.+)\[(\d+)\]", path or "")
    name, index = (match.group(1), int(match.group(2))) if match else (path, None)
    found = []
    for owner, prefix in ((ob, ""), (getattr(ob, "data", None), "data.")):
        if owner is None:
            continue
        for curve in _fcurves(owner):
            full = prefix + curve.data_path
            if name is None or (full == name and index in (None, curve.array_index)):
                found.append(curve)
    return found


def _anim_curves(ob, path, need_keys=True):
    curves = fcurves(ob, path)
    if not curves and need_keys:
        raise ValueError("{:s} has no keys{:s}: key it first, key(ob, frame, ...)".format(
            ob.name, "" if path is None else " on " + path))
    return curves


def loop(ob, path=None, mode="REPEAT", offset=False):
    """The keys of ob repeat before and after them for ever: mode REPEAT, or MIRROR (there and
    back); offset: each round goes on from where the last ended (a walk). Returns the curves."""
    mode = mode.upper()
    if mode not in ("REPEAT", "MIRROR"):
        raise ValueError("mode is REPEAT or MIRROR, not {!r}".format(mode))
    curves = _anim_curves(ob, path)
    for curve in curves:
        cycles = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
            curve.modifiers.new('CYCLES')
        kind = ('REPEAT_OFFSET' if offset else 'REPEAT') if mode == "REPEAT" else 'MIRROR'
        cycles.mode_before = cycles.mode_after = kind
    return curves


def shake(ob, strength=0.1, scale=8.0, path="location", seed=0):
    """Random shaking on top of ob's motion: a camera in the hand, a rumble. strength in the
    units of path (meters, or degrees for rotation_euler), scale: frames between turns. Keys
    the current value first if path has none. Again: the shake is set anew. Returns the curves."""
    curves = fcurves(ob, path)
    if not curves:
        owner, name = _anim_owner(ob, path)
        owner.keyframe_insert(name, frame=bpy.context.scene.frame_start)
        curves = fcurves(ob, path)
    amount = math.radians(strength) if path.startswith("rotation_euler") else strength
    for index, curve in enumerate(curves):
        noise = next((m for m in curve.modifiers if m.type == 'NOISE'), None) or \
            curve.modifiers.new('NOISE')
        # REPLACE adds (noise - 0.5) * strength: around the value. ADD would add noise * strength,
        # which is never below the value, and the object would drift off to one side.
        noise.blend_type = 'REPLACE'
        noise.strength = 2 * amount
        noise.scale = scale
        noise.phase = 1 + 7.3 * (seed + index)
    return curves


def keys(ob, path=None):
    """The frames ob (or ob.data) has keys at, sorted: [1, 24, 48]."""
    frames = {round(point.co.x, 3) for curve in fcurves(ob, path)
              for point in curve.keyframe_points}
    return sorted(int(f) if f == int(f) else f for f in frames)


# -----------------------------------------------------------------------------
# Wave 32, motion: easing presets, a ball that bounces, a pop in and a fade. By hand each is
# a dozen keys with interpolation and easing set on each, and a fade a shader to rewire.

# ease(): the styles, as Blender's interpolation and easing from a key to the next.
_EASE_STYLES = {"linear": ('LINEAR', 'AUTO'), "constant": ('CONSTANT', 'AUTO'),
                "smooth": ('BEZIER', 'AUTO'), "in": ('CUBIC', 'EASE_IN'),
                "out": ('CUBIC', 'EASE_OUT'), "in-out": ('CUBIC', 'EASE_IN_OUT'),
                "back": ('BACK', 'EASE_OUT'), "bounce": ('BOUNCE', 'EASE_OUT'),
                "elastic": ('ELASTIC', 'EASE_OUT')}


def ease(ob, style="in-out", path=None):
    """How every key of ob (path: only those, "location", "data.energy" ...) goes on to the
    next: linear; in (starts slow), out (ends slow), in-out; smooth (through the keys without
    stopping); back (a little past the mark and back), bounce, elastic; constant (jumps).
    Returns the curves."""
    ob = _object_of(ob)
    if style not in _EASE_STYLES:
        raise ValueError("ease: style is {:s}, not {!r}".format(" ".join(_EASE_STYLES), style))
    curves = _anim_curves(ob, path)
    kind, easing = _EASE_STYLES[style]
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = kind
            point.easing = easing
            if kind == 'BEZIER':
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
        curve.update()
    return curves


def _unkey(ob, path, first, last, index=None):
    """Remove the keys of ob's path (one index of it) from frame first to last."""
    for curve in fcurves(ob, path):
        if index is not None and curve.array_index != index:
            continue
        for point in reversed(list(curve.keyframe_points)):
            if first - 0.01 <= point.co.x <= last + 0.01:
                curve.keyframe_points.remove(point)


def _key_set(ob, path, frame, value, kind, easing='AUTO', index=None):
    """Set ob's path (one index of it) to value and key it at frame, with that interpolation to
    the next key."""
    if index is None:
        setattr(ob, path, value)
    else:
        getattr(ob, path)[index] = value
    ob.keyframe_insert(path, index=-1 if index is None else index, frame=frame)
    for curve in fcurves(ob, path):
        if index is not None and curve.array_index != index:
            continue
        for point in curve.keyframe_points:
            if abs(point.co.x - frame) < 0.01:
                point.interpolation = kind
                point.easing = easing
                if kind == 'BEZIER':
                    point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'


def _rest_of(ob, name, now):
    """What ob was before a helper of this wave keyed it, kept in ob[name]; now the first time."""
    if name in ob and fcurves(ob, "scale" if name == "aif_size" else None):
        return tuple(ob[name])
    ob[name] = tuple(now)
    return tuple(now)


def bounce(ob, height=2.0, bounces=3, frames=None, squash=0.2):
    """ob falls from height meters above where it is (its first time) onto that place and
    bounces, each bounce half as high, squashed by squash (a share of its height) where it
    lands. frames None: from the scene's start, as fast as things fall; (start, end): the fall
    and the bounces fit in. Keys location z and scale; again: replaced; move it sideways
    yourself. Returns the frames it lands at, the last where it rests."""
    ob = _object_of(ob)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or height <= 0:
        raise ValueError("bounce: height is in meters, over 0, not {!r}".format(height))
    if not isinstance(bounces, int) or isinstance(bounces, bool) or not 0 <= bounces <= 20:
        raise ValueError("bounce: bounces is a whole number, 0 to 20, not {!r}".format(bounces))
    if not 0 <= squash < 0.9:
        raise ValueError("bounce: squash is a share of the height, 0 to 0.9, not {!r}".format(
            squash))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rest = _rest_of(ob, "aif_bounce", (ob.location.z, *ob.scale))
    ground, size = rest[0], Vector(rest[1:])
    # How far its origin is above its lowest point: squashed, it must still touch the ground.
    bpy.context.view_layer.update()
    corners = [ob.matrix_world @ Vector(corner) for corner in ob.bound_box]
    lift = max(0.0, ob.matrix_world.translation.z - min(c.z for c in corners)) * \
        (size.z / ob.scale.z if ob.scale.z else 1.0)
    # The times of falling and of each bounce, as with gravity: t = sqrt(2 h / g).
    tops = [height * 0.5 ** k for k in range(bounces + 1)]
    times = [math.sqrt(2.0 * tops[0] / 9.81)]
    for top in tops[1:]:
        times += [math.sqrt(2.0 * top / 9.81)] * 2
    if frames is None:
        start, scale = scene.frame_start, fps
    else:
        start, end = _move_frames(frames)
        scale = (end - start) / sum(times)
    events, t = [start], 0.0
    for span in times:
        t += span
        events.append(start + round(t * scale))
    # Bounces too short to see (under a frame up or down) are left out: it rests there.
    for i in range(1, len(events)):
        if events[i] <= events[i - 1]:
            if i == 1:
                raise ValueError("bounce: the fall is shorter than a frame: more height or "
                                 "more frames")
            # A landing too soon: it rests at the one before; a top too soon: at its landing.
            events = events[:i - 1 if i % 2 else i]
            break
    landings = events[1::2]
    last = events[-1] + 3
    # Keys of an earlier run go, from its first to its last.
    before = tuple(ob.get("aif_bounce_frames", (start, last)))
    _unkey(ob, "location", min(start, before[0]), max(last, before[1]), index=2)
    _unkey(ob, "scale", min(start, before[0]), max(last, before[1]))
    ob["aif_bounce_frames"] = (start, last)
    for i, frame in enumerate(events):
        if i % 2 == 0:
            # A top: from here it falls faster and faster.
            _key_set(ob, "location", frame, ground + tops[i // 2], 'QUAD', 'EASE_IN', index=2)
            _key_set(ob, "scale", frame, size, 'LINEAR')
            continue
        # A landing: squashed as hard as it hits, then up, slower and slower.
        hit = squash * math.sqrt(tops[i // 2] / tops[0])
        gap = min(frame - events[i - 1], events[i + 1] - frame if i + 1 < len(events) else 9)
        if hit < 0.01 or gap < 4:
            hit = 0.0
        _key_set(ob, "location", frame, ground - lift * hit, 'QUAD', 'EASE_OUT', index=2)
        if hit:
            wide = 1.0 / math.sqrt(1.0 - hit)
            if frame - 1 > events[i - 1]:
                _key_set(ob, "scale", frame - 1, size, 'LINEAR')
            _key_set(ob, "scale", frame, Vector((size.x * wide, size.y * wide,
                                                 size.z * (1.0 - hit))), 'LINEAR')
            _key_set(ob, "scale", frame + 2, size, 'LINEAR')
            if i == len(events) - 1:
                _key_set(ob, "location", frame + 2, ground, 'LINEAR', index=2)
    ob.location.z, ob.scale = ground, size
    scene.frame_set(scene.frame_current)
    return landings


def pop(ob, frame=1, frames=8, overshoot=0.15, out=False):
    """ob grows from nothing to its size (its first time) from frame on, over frames, a little
    past it first (overshoot, a share); out=True: it swells a little and shrinks away to
    nothing. Keys scale; again at that frame: replaced. Returns ob."""
    ob = _object_of(ob)
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 2:
        raise ValueError("pop: frames is a whole number, 2 or more, not {!r}".format(frames))
    if not 0 <= overshoot <= 1:
        raise ValueError("pop: overshoot is a share of the size, 0 to 1, not {!r}".format(
            overshoot))
    size = Vector(_rest_of(ob, "aif_size", ob.scale))
    if min(abs(v) for v in size) < 1e-6:
        raise ValueError("pop: {:s} has no size, scale it first".format(ob.name))
    # Not 0: a matrix without an inverse breaks what measures the object.
    gone = size * 1e-3
    _unkey(ob, "scale", frame, frame + frames)
    over = size * (1.0 + overshoot)
    if out:
        steps = [(frame, size), (frame + round(0.4 * frames), over), (frame + frames, gone)]
    else:
        steps = [(frame, gone), (frame + round(0.6 * frames), over), (frame + frames, size)]
    if not overshoot:
        steps = [steps[0], steps[2]]
    for number, value in steps:
        _key_set(ob, "scale", number, value, 'BEZIER')
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return ob


def _fade_material(mat):
    """Put a mix with transparent, by the alpha of the object's color, before every Material
    Output of mat; once."""
    tree = mat.node_tree
    if tree is None:
        raise ValueError("fade: the material {:s} has no nodes".format(mat.name))
    for output in [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL']:
        surface = output.inputs["Surface"]
        if not surface.is_linked or surface.links[0].from_node.name.startswith("aif_fade"):
            continue
        source = surface.links[0].from_socket
        info = tree.nodes.new("ShaderNodeObjectInfo")
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        mix = tree.nodes.new("ShaderNodeMixShader")
        mix.name = "aif_fade"
        x, y = output.location
        info.location, clear.location, mix.location = (x - 400, y + 150), (x - 400, y), (x - 200, y)
        tree.links.new(info.outputs["Alpha"], mix.inputs[0])
        tree.links.new(clear.outputs[0], mix.inputs[1])
        tree.links.new(source, mix.inputs[2])
        tree.links.new(mix.outputs[0], surface)
    # EEVEE: its shadow fades too.
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True


def fade(ob, frame=1, frames=12, out=False):
    """ob fades in from frame on, over frames (out=True: away): its materials mix to transparent
    by the alpha of its object color (ob.color), keyed, so other objects with the same
    materials stay as they are. EEVEE and Cycles; Workbench (look --fast) shows it whole.
    Returns ob."""
    ob = _object_of(ob)
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 1:
        raise ValueError("fade: frames is a whole number, 1 or more, not {!r}".format(frames))
    materials = {slot.material for slot in ob.material_slots if slot.material}
    if not materials:
        raise ValueError("fade: {:s} has no material to fade, give it one first".format(ob.name))
    for mat in materials:
        _fade_material(mat)
    _unkey(ob, "color", frame, frame + frames, index=3)
    ends = (1.0, 0.0) if out else (0.0, 1.0)
    _key_set(ob, "color", frame, ends[0], 'LINEAR', index=3)
    _key_set(ob, "color", frame + frames, ends[1], 'LINEAR', index=3)
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return ob


# -----------------------------------------------------------------------------
# Wave 33, animation tools: a walk, time stretched, layers of keys, a change of shape, the
# beats of a sound, and a camera that shakes as cameras do. By hand each is many keys put
# with numbers worked out, bone axes tried, NLA strips and slots, or samples of a sound.

def _action_curves(action):
    """Every F-curve of an action: of all its slots (Blender 4.4 on), else its list."""
    layers = getattr(action, "layers", None)
    if layers is not None and len(layers):
        return [curve for layer in layers for strip in layer.strips
                for bag in strip.channelbags for curve in bag.fcurves]
    return list(getattr(action, "fcurves", ()))


def _time_owners(objects):
    """The data blocks that carry the animation of the objects: they, their data, shape keys,
    materials and their node trees."""
    owners = []
    for ob in objects:
        materials = [slot.material for slot in ob.material_slots if slot.material]
        owners += [ob, ob.data, getattr(ob.data, "shape_keys", None), *materials,
                   *(mat.node_tree for mat in materials)]
    return [owner for owner in dict.fromkeys(owners) if owner is not None]


def retime(factor=None, frames=None, to=None, objects=None):
    """Make the animation slower or faster: factor 2 takes twice as long, from the scene's start
    on; or frames (a, b) to (c, d): what happens from a to b happens from c to d, the rest
    moved alike. Keys with their handles, NLA strips, shakes; objects None: all of the scene,
    the markers and the frame range too. Returns the frame range (start, end)."""
    scene = bpy.context.scene
    if factor is not None:
        if frames is not None or to is not None:
            raise ValueError("retime: factor or frames and to, not both")
        if isinstance(factor, bool) or not isinstance(factor, (int, float)) or factor <= 0:
            raise ValueError("retime: factor is over 0, 2 twice as slow, not {!r}".format(factor))
        frames = (scene.frame_start, scene.frame_start + 1)
        to = (scene.frame_start, scene.frame_start + factor)
    elif frames is None or to is None:
        raise ValueError("retime: give factor=2, or frames=(1, 48) and to=(1, 96)")
    (a, b), (c, d) = frames, to
    if b == a or d == c:
        raise ValueError("retime: frames and to are (start, end) with end after start")
    scale = (d - c) / (b - a)

    def move(x):
        return c + (x - a) * scale

    if objects is None:
        actions = [action for action in bpy.data.actions if action.users]
        curves = [curve for action in actions for curve in _action_curves(action)]
        owners = [ob for ob in scene.objects] + [ob.data for ob in scene.objects if ob.data]
    else:
        objects = [objects] if isinstance(objects, (str, bpy.types.Object)) else objects
        owners = _time_owners([_object_of(ob) for ob in objects])
        curves = [curve for owner in owners for curve in _fcurves(owner)]
    for curve in dict.fromkeys(curves):
        # From the last key on when it grows, else from the first: no key passes another.
        points = sorted(curve.keyframe_points, key=lambda p: p.co.x, reverse=scale > 1)
        for point in points:
            for handle in (point.handle_left, point.handle_right):
                handle.x = move(handle.x)
            point.co.x = move(point.co.x)
        for mod in curve.modifiers:
            if mod.type == 'NOISE':
                mod.scale *= scale
            if mod.use_restricted_range:
                mod.frame_start, mod.frame_end = move(mod.frame_start), move(mod.frame_end)
        curve.update()
    for owner in owners:
        anim = getattr(owner, "animation_data", None)
        for track in anim.nla_tracks if anim else ():
            for strip in sorted(track.strips, key=lambda s: s.frame_start, reverse=scale > 1):
                start, end = move(strip.frame_start), move(strip.frame_end)
                strip.scale *= scale
                strip.frame_start, strip.frame_end = start, end
    if objects is None:
        for marker in scene.timeline_markers:
            marker.frame = round(move(marker.frame))
        start, end = round(move(scene.frame_start)), round(move(scene.frame_end))
        scene.frame_end = max(scene.frame_start, end)
        scene.frame_start = start
        scene.frame_end = max(start, end)
    scene.frame_set(scene.frame_current)
    return scene.frame_start, scene.frame_end


def layer(ob, name=None, blend="REPLACE"):
    """Put ob's keys now on a layer of their own (an NLA track) and start empty on top: keys made
    after go on the new layer and REPLACE what is below where they key, or ADD to it (a bob
    on top of a walk). Returns the names of its layers, the lowest first."""
    ob = _object_of(ob)
    blend = blend.upper()
    if blend not in ("REPLACE", "ADD", "SUBTRACT", "MULTIPLY", "COMBINE"):
        raise ValueError("layer: blend is REPLACE ADD SUBTRACT MULTIPLY or COMBINE, not "
                         "{!r}".format(blend))
    anim = ob.animation_data
    if anim is None or anim.action is None:
        raise ValueError("layer: {:s} has no keys to put on a layer: key() it first".format(
            ob.name))
    action = anim.action
    first = action.frame_range[0]
    track = anim.nla_tracks.new()
    track.name = name or action.name
    strip = track.strips.new(action.name, int(first), action)
    if getattr(anim, "action_slot", None) is not None and hasattr(strip, "action_slot"):
        strip.action_slot = anim.action_slot
    strip.blend_type = anim.action_blend_type
    anim.action = None
    anim.action_blend_type = blend
    return [t.name for t in anim.nla_tracks]


def morph(ob, target, frame=1, frames=24):
    """ob changes its shape into target's, a mesh with as many vertices (a copy of it reshaped),
    from frame on over frames: a shape key named after target, keyed 0 to 1; target is hidden.
    Again: replaced. Returns the shape key."""
    ob, target = _object_of(ob), _object_of(target, "target")
    if ob.type != 'MESH' or target.type != 'MESH':
        raise ValueError("morph: both are meshes, {:s} is {:s}, {:s} is {:s}".format(
            ob.name, ob.type, target.name, target.type))
    if len(ob.data.vertices) != len(target.data.vertices):
        raise ValueError("morph: {:s} has {:d} vertices, {:s} {:d}: make target from a copy of "
                         "it".format(ob.name, len(ob.data.vertices), target.name,
                                     len(target.data.vertices)))
    import numpy as np
    if ob.data.shape_keys is None:
        ob.shape_key_add(name="Basis", from_mix=False)
    keys = ob.data.shape_keys.key_blocks
    shape = keys.get(target.name) or ob.shape_key_add(name=target.name, from_mix=False)
    coords = np.empty(len(target.data.vertices) * 3, dtype=np.float32)
    target.data.vertices.foreach_get("co", coords)
    shape.data.foreach_set("co", coords)
    shape.slider_max = max(shape.slider_max, 1.0)
    _unkey(ob.data.shape_keys, "key_blocks[\"{:s}\"].value".format(target.name), frame,
           frame + frames)
    for number, value in ((frame, 0.0), (frame + frames, 1.0)):
        shape.value = value
        shape.keyframe_insert("value", frame=number)
    target.hide_render = target.hide_viewport = True
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return shape


# walk_cycle(): the words bone names are found by, per part; a side by .L _L Left, .R _R Right.
_WALK_BONES = {"thigh": ("thigh", "upper_leg", "upperleg", "upleg", "leg_upper", "hip"),
               "shin": ("shin", "lower_leg", "lowerleg", "calf", "leg_lower", "knee", "leg"),
               "arm": ("upper_arm", "upperarm", "arm_upper", "shoulder", "arm"),
               "root": ("hips", "pelvis", "root", "spine", "torso", "body")}


def _walk_side(name):
    """"L", "R" or None: the side a bone's name says."""
    import re
    lowered = name.lower()
    if re.search(r"([._\-\s]l|left)$", lowered) or re.match(r"(l[._\-]|left)", lowered):
        return "L"
    if re.search(r"([._\-\s]r|right)$", lowered) or re.match(r"(r[._\-]|right)", lowered):
        return "R"
    return None


def _walk_find(arm):
    """{(part, side): bone name} of the armature by the words of _WALK_BONES: the first word
    that names a bone wins, so "thigh" before "hip"."""
    found = {}
    names = [bone.name for bone in arm.data.bones]
    for part, words in _WALK_BONES.items():
        for side in (("L", "R") if part != "root" else (None,)):
            for word in words:
                hits = [n for n in names if word in n.lower().replace(" ", "_") and
                        _walk_side(n) == side and n not in found.values()]
                if hits:
                    found[(part, side)] = min(hits, key=len)
                    break
    return found


def _walk_base(arm, name, keep=False):
    """The rotation (XYZ Euler) the bone stands in when it does not walk: its pose the first
    time walk_cycle() keys it (an arm hanging down), kept in the bone as aif_base (keep); rest
    when other keys move it then."""
    from mathutils import Euler
    bone = arm.pose.bones[name]
    if "aif_base" in bone:
        return Euler(tuple(bone["aif_base"]), 'XYZ')
    keyed = any(curve.data_path.startswith('pose.bones["{:s}"].rotation'.format(name))
                for curve in _fcurves(arm))
    bone.rotation_mode = 'XYZ'
    base = Euler((0.0, 0.0, 0.0), 'XYZ') if keyed else bone.rotation_euler.copy()
    if keep:
        bone["aif_base"] = tuple(base)
    return base


def _walk_sign(arm, name, axis, want):
    """How far (a share of its length, signed) its tail moves along want (armature space) when
    one of its Euler angles (0 x, 1 y, 2 z) grows by 10 degrees from where it stands."""
    bone = arm.pose.bones[name]
    base = _walk_base(arm, name)
    keep = (bone.rotation_mode, bone.rotation_euler.copy())
    bone.rotation_mode = 'XYZ'
    bone.rotation_euler = base
    bpy.context.view_layer.update()
    before = bone.tail.copy()
    turn = base.copy()
    turn[axis] += math.radians(10.0)
    bone.rotation_euler = turn
    bpy.context.view_layer.update()
    moved = (bone.tail - before).dot(want)
    bone.rotation_mode, bone.rotation_euler = keep
    bpy.context.view_layer.update()
    return moved / (bone.length or 1.0)


def _walk_axis(arm, name, want):
    """(axis, sign) of the Euler angle of the bone that swings its tail most along want: X or Z
    at rest, Y too for a bone turned already (an arm hanging down)."""
    axis, moved = max(((axis, _walk_sign(arm, name, axis, want)) for axis in (0, 1, 2)),
                      key=lambda pair: abs(pair[1]))
    return (axis, 1 if moved >= 0 else -1) if abs(moved) > 0.02 else (0, 1)


def walk_cycle(arm, frames=24, stride=0.5, lift=0.15, start=None):
    """A walk on the spot for an armature facing -Y: its leg bones are found by their names
    (thigh/upper_leg, shin/lower_leg/calf, .L .R _l _r Left Right; arms and hips too if there
    are): the legs swing by stride (meters a step), the knee lifts the foot by lift on the way
    forward, the hips bob twice a cycle, the arms swing against the legs, all on top of the pose
    they stand in (arms down). One cycle of frames from start (the scene's), looped. Again:
    replaced. Returns its speed, meters a second: key
    the armature's location to go forward (or follow() a path)."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("walk_cycle: {:s} is no armature: rig() one".format(arm.name))
    bones = _walk_find(arm)
    legs = [bones.get(("thigh", side)) for side in "LR"] + \
        [bones.get(("shin", side)) for side in "LR"]
    if not all(legs):
        raise ValueError("walk_cycle: needs a thigh and a shin on each side, found {:s}; bones: "
                         "{:s}; names with thigh or upper_leg, shin or lower_leg, and .L/.R"
                         .format(", ".join(" ".join(filter(None, k)) for k in bones) or "none",
                                 " ".join(b.name for b in arm.data.bones)))
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 8:
        raise ValueError("walk_cycle: frames is a whole number, 8 or more, not {!r}".format(
            frames))
    scene = bpy.context.scene
    start = scene.frame_start if start is None else int(start)
    fps = scene.render.fps / scene.render.fps_base
    thigh, shin = arm.data.bones[legs[0]], arm.data.bones[legs[2]]
    leg = thigh.length + shin.length
    if stride <= 0 or stride >= 1.6 * leg:
        raise ValueError("walk_cycle: stride is over 0 and under {:.2g} m for legs {:.2g} m "
                         "long, not {!r}".format(1.6 * leg, leg, stride))
    swing = math.degrees(math.asin(min(0.8, stride / 2.0 / leg)))
    # The knee bends as much as it takes to lift the foot by lift, and a little at contact.
    bend = math.degrees(math.acos(max(-1.0, min(1.0, 1.0 - lift / max(1e-6, shin.length)))))
    bend = max(5.0, min(65.0, 1.6 * bend))
    forward, back = Vector((0.0, -1.0, 0.0)), Vector((0.0, 1.0, 0.0))
    # Phases of one cycle, 0 to 1, as people walk: the left foot lands forward at 0 and stays
    # down while the body passes over it, back at 0.6; it swings forward in a quarter of the
    # cycle, the knee most bent at 0.73. The knee gives a little as the foot takes the weight.
    swing_keys = [(0.0, 1.0), (0.6, -1.0), (0.87, 1.05), (1.0, 1.0)]
    knee_keys = [(0.0, 0.05), (0.15, 0.15), (0.4, 0.05), (0.6, 0.6), (0.73, 1.0), (0.9, 0.15),
                 (1.0, 0.05)]
    arm_keys = [(0.0, 1.0), (0.5, -1.0), (1.0, 1.0)]
    keyed = []

    def put(name, axis, sign, keys, amount, shift):
        bone = arm.pose.bones[name]
        path = 'pose.bones["{:s}"].rotation_euler'.format(name)
        _unkey(arm, path, start - 0.5, start + 2 * frames + 0.5)
        base = _walk_base(arm, name, keep=True)
        bone.rotation_mode = 'XYZ'
        # One whole cycle keyed from its shift on: the Cycles modifier repeats it both ways, so
        # it starts anywhere in the cycle.
        rows = [(phase + shift % 1.0, value) for phase, value in keys]
        for phase, value in rows:
            angle = base.copy()
            angle[axis] += math.radians(sign * amount * value)
            bone.rotation_euler = angle
            bone.keyframe_insert("rotation_euler", frame=start + phase * frames)
        keyed.append(path)

    for index, side in enumerate("LR"):
        shift = 0.5 * index
        axis, sign = _walk_axis(arm, legs[index], forward)
        put(legs[index], axis, sign, swing_keys, swing, shift)
        axis, sign = _walk_axis(arm, legs[2 + index], back)
        put(legs[2 + index], axis, sign, knee_keys, bend, shift)
        upper = bones.get(("arm", side))
        if upper:
            axis, sign = _walk_axis(arm, upper, forward)
            # Against the leg of its side.
            put(upper, axis, sign, arm_keys, 0.6 * swing, shift + 0.5)
    root = bones.get(("root", None))
    if root:
        bone = arm.pose.bones[root]
        path = 'pose.bones["{:s}"].location'.format(root)
        _unkey(arm, path, start - 0.5, start + frames + 0.5)
        # Where a foot lands the legs reach forward and back: the hips go down until the
        # lower foot is as low as standing, and up again as the legs pass under them.
        bone.location = (0.0, 0.0, 0.0)
        scene.frame_set(start)
        rest = min(arm.data.bones[name].tail_local.z for name in legs[2:])
        drop = max(0.0, min(arm.pose.bones[name].tail.z for name in legs[2:]) - rest)
        up = (arm.data.bones[root].matrix_local.to_3x3().inverted() @ Vector((0, 0, 1)))
        for phase, height in ((0.0, -1.0), (0.25, 0.0), (0.5, -1.0), (0.75, 0.0), (1.0, -1.0)):
            bone.location = up * drop * height
            bone.keyframe_insert("location", frame=start + phase * frames)
        keyed.append(path)
    for curve in _fcurves(arm):
        if curve.data_path in keyed:
            for point in curve.keyframe_points:
                point.interpolation = 'BEZIER'
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
            cycles = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
                curve.modifiers.new('CYCLES')
            cycles.mode_before = cycles.mode_after = 'REPEAT'
            curve.update()
    scene.frame_set(scene.frame_current)
    return round(2.0 * stride * fps / frames, 3)


def _sound_samples(path):
    """(mono samples as floats -1 to 1, sample rate) of a sound file: WAV read here, other
    formats decoded by ffmpeg when there is one."""
    import numpy as np
    import shutil
    import subprocess
    import wave
    path = bpy.path.abspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError("no sound file {:s}".format(path))
    try:
        with wave.open(path, "rb") as sound:
            width, channels = sound.getsampwidth(), sound.getnchannels()
            rate, raw = sound.getframerate(), sound.readframes(sound.getnframes())
    except (wave.Error, EOFError):
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise ValueError("beats: {:s} is no WAV file and there is no ffmpeg to read it: "
                             "make a WAV of it".format(os.path.basename(path)))
        rate = 22050
        raw = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-ac", "1", "-ar", str(rate),
                              "-f", "s16le", "-"], capture_output=True, check=True,
                             timeout=120).stdout
        return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, rate
    if width == 3:
        data = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        data = (data[:, 0].astype(np.int32) | data[:, 1].astype(np.int32) << 8 |
                data[:, 2].astype(np.int32) << 16)
        data = np.where(data >= 1 << 23, data - (1 << 24), data).astype(np.float32) / (1 << 23)
    else:
        kind = {1: np.uint8, 2: "<i2", 4: "<i4"}[width]
        data = np.frombuffer(raw, dtype=kind).astype(np.float32)
        data = (data - 128.0) / 128.0 if width == 1 else data / float(1 << (8 * width - 1))
    return data.reshape(-1, channels).mean(axis=1), rate


def beats(file, fps=None):
    """The beats of a sound file (WAV; other formats through ffmpeg): (bpm, frames). frames:
    where the sound gets loud at once (a drum, a click), as frames of the scene from its start;
    bpm: the tempo from the distances between them. Key on them: for f in beats(...)[1]."""
    import numpy as np
    scene = bpy.context.scene
    fps = fps or scene.render.fps / scene.render.fps_base
    samples, rate = _sound_samples(file)
    hop = max(1, rate // 200)
    count = len(samples) // hop
    if count < 20:
        raise ValueError("beats: the sound is too short, {:.2f} s".format(len(samples) / rate))
    # Loudness every 5 ms, and how much it rises: the start of a sound rises at once.
    energy = (samples[:count * hop].reshape(count, hop) ** 2).mean(axis=1)
    loud = np.log10(energy + 1e-10)
    rise = np.maximum(0.0, np.diff(loud, prepend=loud[0]))
    threshold = max(0.5, rise.mean() + 3.0 * rise.std())
    peaks, last = [], -10 ** 9
    for i in np.nonzero(rise > threshold)[0]:
        # One onset per sound: none closer than 100 ms to the last.
        if i - last >= 20:
            peaks.append(i)
            last = i
        elif rise[i] > rise[peaks[-1]]:
            peaks[-1] = last = i
    times = [i * hop / rate for i in peaks]
    if len(times) < 2:
        return None, [scene.frame_start + round(t * fps) for t in times]
    gaps = np.diff(times)
    gap = float(np.median(gaps))
    bpm = 60.0 / gap
    while bpm > 200:
        bpm /= 2.0
    while bpm < 60:
        bpm *= 2.0
    return round(bpm, 1), [scene.frame_start + round(t * fps) for t in times]


def on_beat(ob, file, scale=1.15, frames=4):
    """ob pulses on every beat of the sound file: scale times its size (its first time) on the
    beat, back within frames. Put the sound in the video with video --audio FILE. Returns the
    frames of the beats."""
    ob = _object_of(ob)
    _bpm, hits = beats(file)
    if not hits:
        raise ValueError("on_beat: no beats found in {:s}".format(os.path.basename(file)))
    size = Vector(_rest_of(ob, "aif_size", ob.scale))
    _unkey(ob, "scale", hits[0] - frames, hits[-1] + frames)
    gaps = [b - a for a, b in zip(hits, hits[1:])] or [frames + 2]
    back = max(1, min(frames, min(gaps) - 1))
    for hit in hits:
        _key_set(ob, "scale", hit - 1, size, 'BEZIER')
        _key_set(ob, "scale", hit, size * scale, 'BEZIER')
        _key_set(ob, "scale", hit + back, size, 'BEZIER')
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return hits


# camera_shake(): presets, as layers (degrees of turn, Hz) and a sway of the place (meters,
# Hz); seconds it dies away in (None: it goes on). A hand sways slowly and trembles a little,
# steps shake twice a second, an engine fast, the ground in a quake in between.
_SHAKES = {"handheld": ([(0.6, 1.2), (0.12, 6.0)], (0.01, 0.5), None),
           "walk": ([(1.0, 2.0), (0.25, 8.0)], (0.02, 2.0), None),
           "run": ([(2.2, 3.0), (0.5, 10.0)], (0.04, 3.0), None),
           "car": ([(0.25, 1.0), (0.2, 10.0)], (0.01, 10.0), None),
           "quake": ([(1.5, 3.0), (0.6, 9.0)], (0.06, 3.0), None),
           "hit": ([(3.0, 10.0), (1.0, 18.0)], (0.03, 10.0), 0.5)}
# Blender's NOISE modifier turns about 0.75 times per `scale` frames.
_NOISE_TURNS = 0.75


def _shake_layer(curve, amount, hertz, fps, seed, span=None):
    """A NOISE layer on the curve: about amount each way, hertz turns a second; span (first,
    last, fade): only then, dying away over the last `fade` frames."""
    noise = curve.modifiers.new('NOISE')
    noise.blend_type = 'REPLACE'
    noise.strength = 3.0 * amount
    # Faster than 0.4 times the frame rate the frames can not show it: it would alias.
    noise.scale = _NOISE_TURNS * fps / min(hertz, 0.4 * fps)
    noise.phase = 1 + 7.3 * seed
    if span is not None:
        noise.use_restricted_range = True
        noise.frame_start, noise.frame_end = span[0], span[1]
        noise.blend_in, noise.blend_out = 0.0, span[2]
    return noise


def camera_shake(preset="handheld", strength=1.0, cam=None, frame=None, frames=None, seed=0):
    """Shake the camera as it shakes for real: handheld, walk, run, car, quake, hit (a blow that
    dies away in half a second); layers of a slow sway and a fast tremble at their frequencies,
    by the frame rate. strength scales it; frame (and frames): only from then on, for that
    long. Again: replaced, strength 0 takes it away. A camera aimed at a target shakes by its
    target. Returns the camera."""
    cam = _move_cam(cam)
    if preset not in _SHAKES:
        raise ValueError("camera_shake: preset is {:s}, not {!r}".format(" ".join(_SHAKES),
                                                                        preset))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    tracker = _move_tracker(cam)
    owners = [(cam, "location"), (cam, "rotation_euler")] + \
        ([(tracker, "location")] if tracker is not None else [])
    for owner, path in owners:
        for curve in fcurves(owner, path):
            for mod in [m for m in curve.modifiers if m.type == 'NOISE']:
                curve.modifiers.remove(mod)
    if not strength:
        return cam
    turns, sway, fade = _SHAKES[preset]
    span = None
    if frame is not None or fade is not None:
        first = scene.frame_start if frame is None else int(frame)
        length = frames if frames is not None else (round(fade * fps) if fade else
                                                    scene.frame_end - first + 1)
        span = (first, first + length, round(fade * fps) if fade else min(6, length // 4))

    def curves_of(owner, path):
        found = fcurves(owner, path)
        if not found:
            owner.keyframe_insert(path, frame=scene.frame_start)
            found = fcurves(owner, path)
        return found

    if tracker is not None:
        bpy.context.view_layer.update()
        distance = (tracker.matrix_world.translation - cam.matrix_world.translation).length
        targets = curves_of(tracker, "location")
        scale = distance * math.tan(math.radians(1.0)) * strength
    else:
        cam.rotation_mode = 'XYZ'
        targets = curves_of(cam, "rotation_euler")
        scale = math.radians(1.0) * strength
    for index, curve in enumerate(targets):
        for layer, (degrees, hertz) in enumerate(turns):
            # Roll a third of the rest: a hand turns the view more than it tilts the horizon.
            share = 0.35 if tracker is None and index == 1 else 1.0
            _shake_layer(curve, degrees * scale * share, hertz, fps, seed + 3 * index + layer,
                         span)
    meters, hertz = sway
    for index, curve in enumerate(curves_of(cam, "location")):
        _shake_layer(curve, meters * strength, hertz, fps, seed + 11 + index, span)
    return cam


# -----------------------------------------------------------------------------
# Wave 34, characters and effects: a person to animate (figure, its face, expressions,
# lip sync), rigs for other bodies (auto_rig, ik), motion capture (retarget), and smoke,
# fire, water and particles that need no simulation to bake (or a quick one).

# figure(): joints of a person 1.8 m tall facing -Y, arms out (a T-pose: automatic weights
# work best so), and the radii of the body around them (sideways, front to back).
_FIGURE_JOINTS = {"pelvis": (0, 0, 0.95), "spine": (0, 0, 1.12), "chest": (0, 0, 1.3),
                  "neck": (0, 0, 1.49), "head": (0, 0, 1.6), "top": (0, 0, 1.7)}
_FIGURE_SIDE = {"hip": (0.1, 0, 0.92), "knee": (0.1, -0.01, 0.5), "ankle": (0.1, 0.01, 0.08),
                "toe": (0.1, -0.13, 0.03), "shoulder": (0.19, 0, 1.43),
                "elbow": (0.45, 0, 1.43), "wrist": (0.7, 0, 1.43), "tip": (0.8, 0, 1.43)}
_FIGURE_RADII = {"pelvis": (0.15, 0.1), "spine": (0.13, 0.09), "chest": (0.16, 0.1),
                 "neck": (0.045, 0.045), "head": (0.088, 0.098), "top": (0.07, 0.075),
                 "hip": (0.085, 0.085), "knee": (0.058, 0.058), "ankle": (0.042, 0.042),
                 "toe": (0.035, 0.025), "shoulder": (0.062, 0.062), "elbow": (0.042, 0.042),
                 "wrist": (0.032, 0.03), "tip": (0.035, 0.015)}
_FIGURE_LIMBS = (("pelvis", "spine"), ("spine", "chest"), ("chest", "neck"), ("neck", "head"),
                 ("head", "top"), ("pelvis", "hip"), ("hip", "knee"), ("knee", "ankle"),
                 ("ankle", "toe"), ("chest", "shoulder"), ("shoulder", "elbow"),
                 ("elbow", "wrist"), ("wrist", "tip"))
# Bones: name, from joint, to joint, parent; .L and .R for the sides.
_FIGURE_BONES = (("hips", "pelvis", "spine", None), ("spine", "spine", "chest", "hips"),
                 ("chest", "chest", "neck", "spine"), ("neck", "neck", "head", "chest"),
                 ("head", "head", "top", "neck"), ("thigh", "hip", "knee", "hips"),
                 ("shin", "knee", "ankle", "thigh"), ("foot", "ankle", "toe", "shin"),
                 ("upper_arm", "shoulder", "elbow", "chest"),
                 ("forearm", "elbow", "wrist", "upper_arm"), ("hand", "wrist", "tip", "forearm"))


def _figure_joints(height, build):
    """{joint name: (x, y, z)} and {joint name: (radius across, radius front to back)}, both
    sides of the body named .L (+X) and .R."""
    size = height / 1.76
    joints = {name: Vector(at) * size for name, at in _FIGURE_JOINTS.items()}
    radii = {name: tuple(r * size * build for r in _FIGURE_RADII[name]) for name in joints}
    for side, x in (("L", 1.0), ("R", -1.0)):
        for name, (a, b, c) in _FIGURE_SIDE.items():
            # A stouter body stands wider at the hips and the shoulders.
            spread = build if name in ("hip", "knee", "ankle", "toe", "shoulder") else 1.0
            joints[name + "." + side] = Vector((a * x * spread, b, c)) * size
            radii[name + "." + side] = tuple(r * size * build for r in _FIGURE_RADII[name])
    return joints, radii


def figure(name="Figure", height=1.8, build=1.0, color="#d9a27a", loc=(0, 0, 0),
           face=True):
    """A simple person standing on loc, facing -Y: one smooth mesh grown around a skeleton
    (a Skin modifier, applied) and an armature from the same joints (hips spine chest neck
    head; upper_arm forearm hand, thigh shin foot .L .R), bound with automatic weights in a
    T-pose (its rest), posed with the arms down; walk_cycle(), ik() and pose() work on it.
    face: eyes, brows and a mouth on the head for expression() and lipsync(). build: 0.8
    slim, 1.3 stout. Again: replaced. Returns (mesh, armature)."""
    if not 0.3 <= height <= 5.0 or not 0.5 <= build <= 2.0:
        raise ValueError("figure: height 0.3 to 5 m and build 0.5 to 2, not {!r}, {!r}".format(
            height, build))
    joints, radii = _figure_joints(height, build)
    names = list(joints)
    edges = []
    for a, b in _FIGURE_LIMBS:
        for side in ((None,) if a in _FIGURE_JOINTS and b in _FIGURE_JOINTS else ("L", "R")):
            first = a if a in _FIGURE_JOINTS else a + "." + side
            second = b if b in _FIGURE_JOINTS else b + "." + side
            edges.append((names.index(first), names.index(second)))
    _remove([ob for ob in (bpy.data.objects.get(name), bpy.data.objects.get(name + " Rig"))
             if ob is not None])
    skeleton = bpy.data.meshes.new(name + " Skeleton")
    skeleton.from_pydata([tuple(joints[n]) for n in names], edges, [])
    ob = bpy.data.objects.new(name, skeleton)
    bpy.context.scene.collection.objects.link(ob)
    skin = ob.modifiers.new("Skin", 'SKIN')
    skin.use_smooth_shade = True
    layer = skeleton.skin_vertices[0].data
    for i, joint in enumerate(names):
        layer[i].radius = radii[joint]
    layer[names.index("pelvis")].use_root = True
    smooth = ob.modifiers.new("Smooth", 'SUBSURF')
    smooth.levels = smooth.render_levels = 1
    depsgraph = bpy.context.evaluated_depsgraph_get()
    body = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph))
    ob.modifiers.clear()
    ob.data = body
    bpy.data.meshes.remove(skeleton)
    body.name = name
    for polygon in body.polygons:
        polygon.use_smooth = True
    # The skin rounds the ends off: scaled to be height tall, the joints with it.
    low = min(v.co.z for v in body.vertices)
    factor = height / max(1e-6, max(v.co.z for v in body.vertices) - low)
    body.transform(Matrix.Scale(factor, 4))
    joints = {joint: at * factor for joint, at in joints.items()}
    # Standing on loc: the lowest point of the soles there.
    low = min(v.co.z for v in body.vertices)
    ob.location = Vector(loc) - Vector((0.0, 0.0, low))
    ob.data.materials.append(pbr(name + " Skin", color, roughness=0.6))
    bpy.context.view_layer.update()
    lift = ob.location.copy()
    bones = []
    for bone, start, end, parent in _FIGURE_BONES:
        for side in ((None,) if start in _FIGURE_JOINTS else ("L", "R")):
            suffix = "" if side is None else "." + side
            head = joints[start if side is None else start + suffix] + lift
            tail = joints[end if end in _FIGURE_JOINTS else end + suffix] + lift
            row = (bone + suffix, tuple(head), tuple(tail))
            if parent:
                row += (parent + ("" if parent in ("hips", "spine", "chest", "neck")
                                  else suffix),)
            bones.append(row)
    arm = rig(ob, bones, name=name + " Rig")
    # Bound in the T-pose (rest); it stands with its arms down, turned about the front axis.
    for side, sign in (("L", 1.0), ("R", -1.0)):
        pb = arm.pose.bones["upper_arm." + side]
        rest = pb.bone.matrix_local.to_3x3()
        turn = Matrix.Rotation(math.radians(72.0) * sign, 3, 'Y')
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (rest.inverted() @ turn @ rest).to_euler('XYZ')
    bpy.context.view_layer.update()
    if face:
        _figure_face(ob, arm, name, height / 1.76 * factor, joints["head"])
    return ob, arm


def _face_surface(body, x, z):
    """The y of the front of body (its own coordinates) at x, z: a ray from the front."""
    hit, where, _normal, _index = body.ray_cast(Vector((x, -10.0, z)), Vector((0.0, 1.0, 0.0)))
    return where.y if hit else None


def _figure_face(body, arm, name, size, head):
    """Eyes, brows and a mouth on the head of body (made by figure()), riding on the bone
    head: objects "<name> Eye.L" ..., the mouth a strip with the shape keys smile, frown,
    open. Returns the objects."""
    import bmesh
    parts = []
    eye_mat = pbr(name + " Eyes", "#151515", roughness=0.15)
    brow_mat = pbr(name + " Brows", "#3a2a20", roughness=0.7)
    mouth_mat = pbr(name + " Mouth", "#6e2a2a", roughness=0.5)
    scene = bpy.context.scene

    def made(part, mesh, mat):
        _remove([ob for ob in (bpy.data.objects.get(part),) if ob is not None])
        ob = bpy.data.objects.new(part, mesh)
        scene.collection.objects.link(ob)
        mesh.materials.append(mat)
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        parts.append(ob)
        return ob

    for side, x in (("L", 1.0), ("R", -1.0)):
        # Eyes: small spheres sunk half into the face.
        at = Vector((0.036 * x * size, 0.0, head.z + 0.012 * size))
        front = _face_surface(body, at.x, at.z)
        radius = 0.013 * size
        mesh = bpy.data.meshes.new(name + " Eye." + side)
        sphere = bmesh.new()
        bmesh.ops.create_uvsphere(sphere, u_segments=12, v_segments=8, radius=radius)
        sphere.to_mesh(mesh)
        sphere.free()
        eye = made(name + " Eye." + side, mesh, eye_mat)
        eye.location = (at.x, (front if front is not None else -0.1 * size) + 0.45 * radius,
                        at.z)
        # Brows: thin bars above them, the inner end at x * 0.015.
        at = Vector((0.038 * x * size, 0.0, head.z + 0.04 * size))
        front = _face_surface(body, at.x, at.z)
        mesh = bpy.data.meshes.new(name + " Brow." + side)
        bar = bmesh.new()
        bmesh.ops.create_cube(bar, size=1.0)
        bmesh.ops.scale(bar, vec=(0.032 * size, 0.006 * size, 0.0065 * size), verts=bar.verts)
        bar.to_mesh(mesh)
        bar.free()
        brow = made(name + " Brow." + side, mesh, brow_mat)
        brow.location = (at.x, (front if front is not None else -0.1 * size) + 0.001 * size,
                         at.z)
    # The mouth: a strip of two rows, following the face, with its shape keys.
    columns, width, high = 9, 0.05 * size, 0.007 * size
    z0 = head.z - 0.042 * size
    verts = []
    for row in (1.0, -1.0):
        for i in range(columns):
            x = width * (i / (columns - 1) - 0.5)
            y = _face_surface(body, x, z0)
            verts.append((x, (y if y is not None else -0.1 * size) - 0.002 * size,
                          z0 + 0.5 * high * row))
    faces = [(i, i + 1, columns + i + 1, columns + i) for i in range(columns - 1)]
    mesh = bpy.data.meshes.new(name + " Mouth")
    mesh.from_pydata(verts, [], faces)
    mouth = made(name + " Mouth", mesh, mouth_mat)
    mouth.shape_key_add(name="Basis")
    for key_name in ("smile", "frown", "open"):
        key = mouth.shape_key_add(name=key_name, from_mix=False)
        for index, point in enumerate(key.data):
            x, y, z = verts[index]
            across = 2.0 * x / width
            upper = index < columns
            if key_name == "smile":
                point.co = (x * 1.05, y, z + 0.018 * size * across ** 2)
            elif key_name == "frown":
                point.co = (x * 0.95, y, z - 0.014 * size * across ** 2)
            else:
                drop = 0.022 * size * math.cos(0.5 * math.pi * across) ** 0.7
                point.co = (x * 0.9, y, z + (0.2 * drop if upper else -drop))
    for ob in parts:
        world = Matrix.Translation(ob.location + body.location)
        ob.parent = arm
        ob.parent_type = 'BONE'
        ob.parent_bone = "head"
        ob.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        # The head bone's axes are turned (its Y runs up): with its inverse as the parent
        # inverse, a part's location, rotation and scale are in world axes while the head rests.
        ob.matrix_parent_inverse = ob.matrix_world.inverted()
        ob.matrix_basis = world
        ob["aif_face"] = name
    bpy.context.view_layer.update()
    for ob in parts:
        ob["aif_rest"] = [tuple(ob.location), tuple(ob.rotation_euler), tuple(ob.scale)]
    return parts


# expression(): per part (brow, eye, mouth) what it does: brows by (raise meters, inner end
# up degrees), eyes by how open (1 open, 0 shut), the mouth by its shape keys.
_EXPRESSIONS = {"neutral": ((0.0, 0.0), 1.0, {}),
                "happy": ((0.004, 0.0), 0.9, {"smile": 1.0}),
                "sad": ((0.002, 14.0), 0.85, {"frown": 1.0}),
                "angry": ((-0.006, -16.0), 1.0, {"frown": 0.6}),
                "surprised": ((0.012, 0.0), 1.25, {"open": 1.0}),
                "blink": (None, 0.08, None)}


def expression(fig, name="neutral", frame=None, amount=1.0):
    """A face of a figure(): neutral happy sad angry surprised blink, by its brows, eyes and
    mouth; amount 0 to 1 (half a smile: 0.5). With frame, keyed there (blink: shut there,
    open 3 frames before and after). fig: the figure, its armature or its name. Returns the
    parts moved."""
    if name not in _EXPRESSIONS:
        raise ValueError("expression: one of {:s}, not {!r}".format(
            " ".join(_EXPRESSIONS), name))
    fig = _object_of(fig, "figure")
    owner = fig.get("aif_face") or fig.name.replace(" Rig", "")
    parts = {ob.name[len(owner) + 1:]: ob for ob in bpy.data.objects
             if ob.get("aif_face") == owner}
    if not parts:
        raise ValueError("expression: {:s} has no face: figure(..., face=True) makes one".format(
            fig.name))
    brows, eyes, mouth = _EXPRESSIONS[name]
    done = []

    def keyed(ob, path):
        if frame is not None:
            ob.keyframe_insert(path, frame=frame)

    if name == "blink":
        for side in "LR":
            eye = parts.get("Eye." + side)
            if eye is None:
                continue
            rest = eye["aif_rest"]
            # Shut at frame, open 3 frames before and after; without a frame: shut.
            rows = ((frame - 3, 1.0), (frame + 3, 1.0), (frame, eyes)) if frame is not None \
                else ((None, eyes),)
            for at, open_ in rows:
                eye.scale = (rest[2][0], rest[2][1], rest[2][2] * open_)
                if at is not None:
                    eye.keyframe_insert("scale", frame=at)
            done.append(eye)
        return done
    for side, x in (("L", 1.0), ("R", -1.0)):
        brow = parts.get("Brow." + side)
        if brow is not None:
            rest = brow["aif_rest"]
            brow.location = Vector(rest[0]) + Vector((0.0, 0.0, brows[0] * amount))
            # The inner end up: the left brow turns clockwise seen from the front.
            brow.rotation_euler = (rest[1][0], rest[1][1] + math.radians(
                brows[1] * amount) * x, rest[1][2])
            keyed(brow, "location")
            keyed(brow, "rotation_euler")
            done.append(brow)
        eye = parts.get("Eye." + side)
        if eye is not None:
            rest = eye["aif_rest"]
            open_ = 1.0 + (eyes - 1.0) * amount
            eye.scale = (rest[2][0] * max(1.0, open_), rest[2][1], rest[2][2] * open_)
            keyed(eye, "scale")
            done.append(eye)
    mouth_ob = parts.get("Mouth")
    if mouth_ob is not None and mouth_ob.data.shape_keys:
        for block in mouth_ob.data.shape_keys.key_blocks[1:]:
            block.value = mouth.get(block.name, 0.0) * amount
            keyed(block, "value")
        done.append(mouth_ob)
    return done


def _bone_of(arm, bone, what="bone"):
    """The pose bone `bone` of the armature arm; the error names close ones."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("{:s} is no armature: rig() or figure() one".format(arm.name))
    if bone not in arm.pose.bones:
        import difflib
        close = difflib.get_close_matches(bone, arm.pose.bones.keys(), 3)
        raise ValueError("no {:s} {!r} in {:s}{:s}".format(what, bone, arm.name, (
            ", close: " + ", ".join(close)) if close else ", bones: " + " ".join(
                arm.pose.bones.keys())))
    return arm, arm.pose.bones[bone]


def ik(arm, bone, chain=2, pole=None):
    """Inverse kinematics: the chain of `chain` bones up to bone (a shin, a forearm) bends so
    its tail reaches an empty "IK <bone>", made where the tail is now: move or key the empty,
    the hand or foot follows. pole: a point or object the knee or elbow points to. Again:
    replaced; chain=0 takes it away. Returns the empty."""
    arm, pb = _bone_of(arm, bone)
    name = "IK " + bone
    old = pb.constraints.get("IK")
    if old is not None:
        pb.constraints.remove(old)
    if not chain:
        _remove([ob for ob in (bpy.data.objects.get(name), bpy.data.objects.get("Pole " + bone))
                 if ob is not None])
        return None
    bpy.context.view_layer.update()
    target = bpy.data.objects.get(name)
    if target is None:
        target = bpy.data.objects.new(name, None)
        target.empty_display_type = 'SPHERE'
        bpy.context.scene.collection.objects.link(target)
    target.empty_display_size = max(0.02, 0.15 * pb.length)
    target.location = arm.matrix_world @ pb.tail
    con = pb.constraints.new('IK')
    con.name = "IK"
    con.target = target
    con.chain_count = int(chain)
    if pole is not None:
        if isinstance(pole, (str, bpy.types.Object)):
            pole_ob = _object_of(pole, "pole")
        else:
            pole_ob = bpy.data.objects.get("Pole " + bone)
            if pole_ob is None:
                pole_ob = bpy.data.objects.new("Pole " + bone, None)
                pole_ob.empty_display_type = 'CONE'
                bpy.context.scene.collection.objects.link(pole_ob)
            pole_ob.location = pole
        bpy.context.view_layer.update()
        _ik_prebend(arm, pb, pole_ob.matrix_world.translation)
        con.pole_target = pole_ob
        # The pole angle depends on the roll of the bones: bend the chain a little (the target
        # nearer its root) and keep the one of four angles that brings the joint nearest the pole.
        joint = pb.parent
        if joint is not None:
            bpy.context.view_layer.update()
            place = target.location.copy()
            root = arm.matrix_world @ joint.head
            target.location = place.lerp(root, 0.3)
            to_pole = arm.matrix_world.inverted() @ pole_ob.matrix_world.translation
            best = None
            for degrees in (0, 90, -90, 180):
                con.pole_angle = math.radians(degrees)
                bpy.context.view_layer.update()
                away = (joint.tail - to_pole).length
                if best is None or away < best[0]:
                    best = (away, degrees)
            con.pole_angle = math.radians(best[1])
            target.location = place
    bpy.context.view_layer.update()
    return target


def _ik_prebend(arm, pb, pole):
    """A chain straight at rest gives a pole nothing to turn: the solver leaves it straight
    and the hand short of its target. Its joint (the head of pb) moves 2 % of the chain's
    length toward the pole at rest; the skin does not move, it is bound to the rest."""
    joint = pb.parent
    if joint is None:
        return
    bones = arm.data.bones
    upper = bones[joint.name].tail_local - bones[joint.name].head_local
    lower = bones[pb.name].tail_local - bones[pb.name].head_local
    if upper.length < 1e-6 or lower.length < 1e-6 or upper.angle(lower) > math.radians(1.0):
        return
    axis = (bones[pb.name].tail_local - bones[joint.name].head_local).normalized()
    side = arm.matrix_world.inverted() @ Vector(pole) - bones[joint.name].tail_local
    side -= axis * side.dot(axis)
    if side.length < 1e-6:
        return
    shift = side.normalized() * 0.02 * (upper.length + lower.length)
    with ctx(arm, "EDIT"):
        edit = arm.data.edit_bones
        edit[joint.name].tail = edit[joint.name].tail + shift
        if not edit[pb.name].use_connect:
            edit[pb.name].head = edit[pb.name].head + shift
    bpy.context.view_layer.update()


# retarget(): the part of the body a bone name stands for, by words in it, in this order (so
# "forearm" before "arm", "upleg" before "leg"). Names of Mixamo, of BVH files (CMU), of
# Rigify-like rigs and of figure().
_RETARGET_PARTS = (("hand", ("hand", "wrist")),
                   ("forearm", ("forearm", "lowerarm", "lower_arm", "elbow")),
                   ("upper_arm", ("upperarm", "upper_arm", "arm")),
                   ("shoulder", ("shoulder", "clavicle", "collar")),
                   ("foot", ("foot", "ankle")),
                   ("toe", ("toe",)),
                   ("thigh", ("upleg", "upperleg", "upper_leg", "thigh", "femur")),
                   ("shin", ("lowerleg", "lower_leg", "shin", "calf", "knee", "leg")),
                   ("head", ("head",)),
                   ("neck", ("neck",)),
                   ("chest", ("chest", "spine2", "spine3", "upperchest", "thorax")),
                   ("spine", ("spine", "abdomen", "torso")),
                   ("hips", ("hips", "pelvis", "root", "hip")))


def _retarget_part(name):
    """(part, side) a bone name stands for, side "L", "R" or None; None when it names none."""
    plain = name.lower()
    for prefix in ("mixamorig:", "mixamorig_", "mixamorig", "bip01", "bip001", "def-", "org-"):
        if plain.startswith(prefix):
            plain = plain[len(prefix):]
    plain = plain.strip(" _.:")
    side = _walk_side(plain)
    words = plain
    for word in ("left", "right"):
        words = words.replace(word, " ")
    words = re.sub(r"([._\-\s]|^)[lr]([._\-\s]|$)", " ", words)
    words = re.sub(r"[.\-\s]+", "_", words).strip("_")
    squeezed = words.replace("_", "")
    for part, names in _RETARGET_PARTS:
        if any(n.replace("_", "") in squeezed for n in names):
            if part in ("hips", "spine", "chest", "neck", "head"):
                return part, None
            return (part, side) if side else None
    return None


def _armature_of(item, what):
    """The armature of item: itself, the armature a mesh is bound to, or the one under an
    empty (load() puts a BVH file under one)."""
    ob = _object_of(item, what)
    if ob.type == 'ARMATURE':
        return ob
    for mod in getattr(ob, "modifiers", ()):
        if mod.type == 'ARMATURE' and mod.object is not None:
            return mod.object
    found = [c for c in ob.children_recursive if c.type == 'ARMATURE']
    if len(found) == 1:
        return found[0]
    raise ValueError("{:s}: {:s} is no armature and has none{:s}".format(
        what, ob.name, ", it has {:d} under it".format(len(found)) if found else ""))


def retarget(source, target, names=None, frames=None, move=True):
    """The motion of the armature source (load("walk.bvh"), a Mixamo FBX) onto the armature
    target (figure(), rig()): each bone of target turns as the bone of source for the same
    part of the body turns from its rest, found by the words of their names (mixamorig:
    LeftUpLeg, thigh.L, upper_leg_l ...) or given as names {target bone: source bone}; with
    move, the hips go where the source's hips go, scaled to the legs. Baked as keys over
    frames (start, end: the scene's). Both should stand alike at rest (a T-pose). Returns
    {target bone: source bone}."""
    from mathutils import Euler
    src = _armature_of(source, "retarget source")
    tgt = _armature_of(target, "retarget target")
    scene = bpy.context.scene
    first, last = frames or (scene.frame_start, scene.frame_end)
    if names:
        pairs = dict(names)
        for bone, other in pairs.items():
            _bone_of(tgt, bone)
            _bone_of(src, other)
    else:
        found = {}
        for bone in src.data.bones:
            part = _retarget_part(bone.name)
            # The bone nearest the root stands for the part (Spine before Spine1).
            if part and part not in found:
                found[part] = bone.name
        pairs = {}
        for bone in tgt.data.bones:
            part = _retarget_part(bone.name)
            if part in found and found[part] not in pairs.values():
                pairs[bone.name] = found[part]
    if not pairs:
        raise ValueError("retarget: no bone of {:s} matches one of {:s} by name; give "
                         "names={{target bone: source bone}}; bones: {:s} | {:s}".format(
                             tgt.name, src.name, " ".join(b.name for b in tgt.data.bones[:12]),
                             " ".join(b.name for b in src.data.bones[:12])))
    order = [bone.name for bone in tgt.data.bones if bone.name in pairs]
    order.sort(key=lambda n: len(tgt.data.bones[n].parent_recursive))
    src_world = src.matrix_world.to_3x3().normalized()
    tgt_world = tgt.matrix_world.to_3x3().normalized()
    root = next((n for n in order if _retarget_part(n) == ("hips", None)), None)
    scale, start = 1.0, None
    now = scene.frame_current
    if root and move:
        # The hips go from where they are in the first frame (a BVH file keeps its rest at
        # the floor and lifts it by the motion); the steps scale with the height of the hips.
        scene.frame_set(first)
        start = src.matrix_world @ src.pose.bones[pairs[root]].head
        floor = min((src.matrix_world @ bone.tail).z for bone in src.pose.bones)
        scale = ((tgt.matrix_world @ tgt.data.bones[root].head_local).z - min(
            (tgt.matrix_world @ bone.tail_local).z for bone in tgt.data.bones)) / max(
                1e-6, start.z - floor)
    for name in order:
        bone = tgt.pose.bones[name]
        bone.rotation_mode = 'XYZ'
        for path in ("rotation_euler", "location"):
            _unkey(tgt, 'pose.bones["{:s}"].{:s}'.format(name, path), first - 0.5, last + 0.5)
    try:
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            want = {}
            for name in order:
                theirs = src.pose.bones[pairs[name]]
                # How the source bone is turned from its rest, in the world.
                turn = (src_world @ theirs.matrix.to_3x3().normalized()) @ (
                    src_world @ theirs.bone.matrix_local.to_3x3().normalized()).inverted()
                rest = tgt_world @ tgt.data.bones[name].matrix_local.to_3x3().normalized()
                want[name] = tgt_world.inverted() @ turn @ rest
            for name in order:
                bone = tgt.pose.bones[name]
                data = bone.bone
                parent = data.parent
                if parent is None:
                    above = Matrix.Identity(3)
                    rest_rel = data.matrix_local.to_3x3().normalized()
                else:
                    above = want.get(parent.name)
                    if above is None:
                        above = tgt.pose.bones[parent.name].matrix.to_3x3().normalized()
                    rest_rel = parent.matrix_local.to_3x3().normalized().inverted() @ \
                        data.matrix_local.to_3x3().normalized()
                local = rest_rel.inverted() @ above.inverted() @ want[name]
                bone.rotation_euler = local.to_euler('XYZ', bone.rotation_euler)
                bone.keyframe_insert("rotation_euler", frame=frame)
                if name == root and move:
                    theirs = src.pose.bones[pairs[name]]
                    shift = tgt_world.inverted() @ ((src.matrix_world @ theirs.head - start) *
                                                    scale)
                    bone.location = data.matrix_local.to_3x3().normalized().inverted() @ shift
                    bone.keyframe_insert("location", frame=frame)
    finally:
        scene.frame_set(now)
    return {name: pairs[name] for name in order}


def _skin_points(ob, count=20000, seed=0):
    """count points spread evenly over the evaluated surface of ob, world coordinates (n x 3)."""
    import numpy as np
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = ob.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        corners = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", corners)
        corners = corners.reshape(-1, 3)
        tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
        mesh.loop_triangles.foreach_get("vertices", tris)
        tris = tris.reshape(-1, 3)
    finally:
        evaluated.to_mesh_clear()
    if not len(tris):
        raise ValueError("{:s} has no faces".format(ob.name))
    world = np.array(ob.matrix_world)
    corners = corners @ world[:3, :3].T + world[:3, 3]
    a, b, c = corners[tris[:, 0]], corners[tris[:, 1]], corners[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tris), size=count, p=area / area.sum())
    u, v = rng.random(count), rng.random(count)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[pick] + u[:, None] * (b[pick] - a[pick]) + v[:, None] * (c[pick] - a[pick])


def _runs(values, gap):
    """Runs (low, high) of sorted values that no gap over `gap` breaks."""
    values = sorted(values)
    if not values:
        return []
    runs, low = [], values[0]
    for before, after in zip(values, values[1:]):
        if after - before > gap:
            runs.append((low, before))
            low = after
    runs.append((low, values[-1]))
    return runs


def auto_rig(ob, name=None):
    """An armature for a humanoid mesh standing facing -Y with its arms out to the sides (a
    T-pose): its joints found by slicing it across (where the legs part, where the arms
    leave the body, the thinnest neck), its bones named as figure() names them, bound with
    automatic weights; walk_cycle(), ik() and retarget() work on it. Returns the armature."""
    import numpy as np
    ob = _object_of(ob, "mesh")
    if ob.type != 'MESH':
        raise ValueError("auto_rig: {:s} is no mesh".format(ob.name))
    points = _skin_points(ob)
    low, high = points.min(axis=0), points.max(axis=0)
    tall = float(high[2] - low[2])
    middle = float(np.median(points[:, 0]))
    gap = 0.02 * tall
    levels = 100
    step = tall / levels

    def level(z, width=1.0):
        near = np.abs(points[:, 2] - z) < 0.5 * step * width
        return points[near]

    def run_at(z, x):
        """The run of the slice at z that holds x (or is nearest it)."""
        runs = _runs(level(z)[:, 0], gap)
        if not runs:
            return None
        return min(runs, key=lambda r: 0.0 if r[0] <= x <= r[1] else min(abs(r[0] - x),
                                                                       abs(r[1] - x)))

    # Arms out: the arm span is far wider than the body. The outer fifth of the span is the
    # hands; the arms run level at their height.
    span = np.abs(points[:, 0] - middle)
    reach = float(span.max())
    hip_width = 0.5 * (float(np.percentile(level(low[2] + 0.5 * tall, 6)[:, 0], 98)) -
                       float(np.percentile(level(low[2] + 0.5 * tall, 6)[:, 0], 2)))
    if reach < 2.2 * hip_width:
        raise ValueError("auto_rig: {:s} does not hold its arms out (reach {:.2f} m, hips "
                         "{:.2f} m wide): it wants a T-pose, facing -Y".format(
                             ob.name, reach, 2 * hip_width))
    hands = points[span > 0.8 * reach]
    arm_z = float(np.median(hands[:, 2]))

    def column(x):
        """How tall the body is at x, within a quarter of the height of the arms."""
        near = points[(np.abs(points[:, 0] - x) < 0.5 * step) &
                      (np.abs(points[:, 2] - arm_z) < 0.25 * tall)]
        return float(np.ptp(near[:, 2])) if len(near) > 2 else 0.0

    # Where the arms leave the body: coming in from the hand, the body grows taller than the
    # arm at once.
    shoulders = {}
    for sign in (1.0, -1.0):
        xs = [middle + sign * reach * (0.75 - 0.01 * i) for i in range(75)]
        thick = float(np.median([column(x) for x in xs[:20]]))
        found = next((x for x in xs if column(x) > 2.5 * max(thick, 0.01 * tall)), xs[-1])
        shoulders[sign] = found
    armpit = arm_z - 0.06 * tall
    # The legs part: from the ankles up, the slices of two runs end at the crotch.
    crotch = None
    for i in range(int(0.15 * levels), int(0.7 * levels)):
        z = low[2] + i * step
        runs = [r for r in _runs(level(z)[:, 0], gap) if r[0] < middle + hip_width and
                r[1] > middle - hip_width]
        if len(runs) >= 2:
            crotch = z
        elif crotch is not None:
            break
    if crotch is None:
        raise ValueError("auto_rig: {:s} has no legs apart: it wants a person standing with "
                         "a gap between the legs".format(ob.name))
    # The neck: the thinnest slice between the shoulders and the top.
    widths = []
    for i in range(levels):
        z = arm_z + 2 * step + i * step
        if z > high[2] - 0.05 * tall:
            break
        run = run_at(z, middle)
        if run:
            widths.append((run[1] - run[0], z))
    neck_z = min(widths)[1] if widths else arm_z + 0.1 * tall
    y_mid = float(np.median(level(0.5 * (crotch + armpit), 4)[:, 1]))
    joints = {}
    # The hip joints sit about 7 % of the height above the crotch, the pelvis a little higher.
    pelvis = crotch + 0.09 * tall
    trunk = neck_z - pelvis
    joints["pelvis"] = Vector((middle, y_mid, pelvis))
    joints["spine"] = Vector((middle, y_mid, pelvis + 0.31 * trunk))
    joints["chest"] = Vector((middle, y_mid, pelvis + 0.65 * trunk))
    joints["neck"] = Vector((middle, y_mid, neck_z))
    joints["head"] = Vector((middle, y_mid, neck_z + 0.35 * (high[2] - neck_z)))
    joints["top"] = Vector((middle, y_mid, float(high[2])))
    ankle_z = low[2] + 0.045 * tall
    for side, sign in (("L", 1.0), ("R", -1.0)):
        # Legs: the middle of each leg's slice below the crotch and at the ankle.
        def leg_x(z):
            runs = [r for r in _runs(level(z)[:, 0], gap) if (0.5 * (r[0] + r[1]) - middle) *
                    sign > 0]
            return 0.5 * sum(min(runs, key=lambda r: abs(0.5 * (r[0] + r[1]) - middle))) \
                if runs else middle + sign * 0.5 * hip_width
        hip_x = leg_x(crotch - 3 * step)
        hip_z = crotch + 0.07 * tall
        ankle_x = leg_x(ankle_z)
        foot = points[(points[:, 2] < ankle_z) & ((points[:, 0] - middle) * sign > 0)]
        toe_y = float(foot[:, 1].min()) if len(foot) else y_mid - 0.07 * tall
        joints["hip." + side] = Vector((hip_x, y_mid, hip_z))
        joints["ankle." + side] = Vector((ankle_x, y_mid + 0.005 * tall, ankle_z))
        knee = joints["hip." + side].lerp(joints["ankle." + side], 0.5)
        # A little forward: a chain bent at rest bends that way (ik()).
        joints["knee." + side] = knee + Vector((0.0, -0.006 * tall, 0.0))
        joints["toe." + side] = Vector((ankle_x, toe_y + 0.02 * tall, low[2] + 0.015 * tall))
        # Arms: from the shoulder (a little in from the side of the chest) to the fingertips.
        side_hands = hands[(hands[:, 0] - middle) * sign > 0]
        tip_x = middle + sign * reach
        tip_z = float(np.median(side_hands[:, 2])) if len(side_hands) else arm_z
        shoulder = Vector((shoulders[sign], y_mid, arm_z))
        tip = Vector((tip_x, y_mid, tip_z))
        joints["shoulder." + side] = shoulder
        joints["elbow." + side] = shoulder.lerp(tip, 0.43) + Vector((0.0, 0.006 * tall, 0.0))
        joints["wrist." + side] = shoulder.lerp(tip, 0.85)
        joints["tip." + side] = tip
    bones = []
    for bone, start, end, parent in _FIGURE_BONES:
        for side in ((None,) if start in _FIGURE_JOINTS else ("L", "R")):
            suffix = "" if side is None else "." + side
            head = joints[start if side is None else start + suffix]
            tail = joints[end if end in _FIGURE_JOINTS else end + suffix]
            row = (bone + suffix, tuple(head), tuple(tail))
            if parent:
                row += (parent + ("" if parent in ("hips", "spine", "chest", "neck")
                                  else suffix),)
            bones.append(row)
    return rig(ob, bones, name=name or ob.name + " Rig")


def lipsync(ob, file, shape="open", strength=1.0, start=None):
    """The mouth opens with the loudness of the speech in file (WAV; others through ffmpeg),
    frame by frame from start (the scene's), shut in its pauses: the shape key `shape` of ob,
    or the mouth of a figure() (ob: the figure or its armature). Keyed every frame, again:
    replaced. Returns the frames it is open on (over a fifth)."""
    import numpy as np
    ob = _object_of(ob, "mouth")
    owner = ob.get("aif_face") or ob.name.replace(" Rig", "")
    mouth = ob
    keys = ob.data.shape_keys if ob.type == 'MESH' else None
    if keys is None or shape not in keys.key_blocks:
        mouth = bpy.data.objects.get(owner + " Mouth")
        keys = mouth.data.shape_keys if mouth is not None else None
    if keys is None or shape not in keys.key_blocks:
        there = [block.name for block in keys.key_blocks[1:]] if keys else []
        raise ValueError("lipsync: no shape key {!r} on {:s}{:s}".format(
            shape, (mouth or ob).name, ", it has: " + " ".join(there) if there else
            ": add one (ob.shape_key_add(name=\"open\")) or use figure()'s mouth"))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start if start is None else int(start)
    samples, rate = _sound_samples(file)
    per = rate / fps
    count = max(1, int(math.ceil(len(samples) / per)))
    loud = np.zeros(count)
    for i in range(count):
        # The loudness over a frame, from half a frame before to half a frame after.
        part = samples[max(0, int((i - 0.5) * per)):int((i + 0.5) * per)]
        loud[i] = math.sqrt(float((part ** 2).mean())) if len(part) else 0.0
    level = 20.0 * np.log10(loud + 1e-9)
    top = float(np.percentile(level, 95))
    # 30 dB under the loud parts is a pause; open wide 6 dB under them.
    opened = np.clip((level - (top - 30.0)) / 24.0, 0.0, 1.0)
    # The mouth opens at once and shuts over a few frames.
    for i in range(1, count):
        opened[i] = max(opened[i], 0.55 * opened[i - 1])
    block = keys.key_blocks[shape]
    path = 'key_blocks["{:s}"].value'.format(shape)
    _unkey(keys, path, start - 0.5, start + count + 0.5)
    for i, value in enumerate(opened):
        block.value = float(value) * strength
        block.keyframe_insert("value", frame=start + i)
    block.value = 0.0
    for curve in fcurves(keys, path):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
    scene.frame_set(scene.frame_current)
    return [start + i for i in range(count) if opened[i] > 0.2]


def smoke(name="Smoke", at=(0, 0, 0), size=1.0, color="#9a9a9a", density=1.0, rise=0.5,
          fire=False):
    """A column of smoke standing on at, size meters wide and twice as high: a volume whose
    density comes from noise that drifts up rise meters a second (keyed over the frame range),
    in wisps, thinning to nothing at its edges; fire=True: it glows hot at the bottom (flames).
    No simulation: Cycles and EEVEE render it (EEVEE in finer volume tiles), any frame on its
    own. Again: replaced. Returns the object."""
    if size <= 0 or density <= 0:
        raise ValueError("smoke: size and density are over 0, not {!r}, {!r}".format(
            size, density))
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(at[0], at[1], at[2] + size))
    ob = bpy.context.object
    ob.name = name
    ob.scale = (size, size, 2.0 * size)
    ob["aif_volume"] = True
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    # Object space is -1 to 1 across the box: the plume is thick at the bottom middle, thins
    # upward and to nothing well inside the sides, so the box never shows.
    found = nodes(mat, '''
coords = Coords()
drift = Mapping(coords.Object, Scale=(1, 1, 0.6))
big = Noise(drift, Scale=1.6, Detail=3, Roughness=0.5)
fine = Noise(drift, Scale=4.5, Detail=8, Roughness=0.7)
shape = Mapping(coords.Object, Location=(0, 0, 0.45), Scale=(1.4, 1.4, 0.75))
wobble = VectorMath(big.Color, (0.5, 0.5, 0.5), operation="SUBTRACT")
push = VectorMath(wobble, operation="SCALE", Scale=1.1)
bent = VectorMath(shape, push, operation="ADD")
far = VectorMath(bent, operation="LENGTH")
edge = MapRange(far.Value, From_Min=1.0, From_Max=0.25)
puff = Math(edge, fine.Fac, operation="MULTIPLY")
thick = MapRange(puff, From_Min=0.22, From_Max=0.5)
amount = Math(thick, {density}, operation="MULTIPLY")
up = SeparateXYZ(coords.Object)
low = MapRange(up.Z, From_Min=0.1, From_Max=-1.0)
burn = Math(low, thick, operation="MULTIPLY")
core = Math(burn, burn, operation="MULTIPLY")
glow = Math(core, {glow}, operation="MULTIPLY")
heat = MapRange(burn, To_Min=900, To_Max=2800)
hot = Blackbody(heat)
volume = VolumePrincipled(Color="{color}", Density=amount, Emission_Color=hot,
                          Emission_Strength=glow)
Output(Volume=volume)
'''.format(density=8.0 * density, glow=10.0 if fire else 0.0, color=color))
    # The noise drifts down in the box: the smoke rises.
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    drift = found["drift"]
    span = max(1, scene.frame_end - scene.frame_start)
    for frame, place in ((scene.frame_start, 0.0),
                         (scene.frame_end, -rise * span / fps / size)):
        drift.inputs["Location"].default_value = (0.0, 0.0, place)
        drift.inputs["Location"].keyframe_insert("default_value", frame=frame)
    for curve in _fcurves(mat.node_tree):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        mod = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
            curve.modifiers.new('CYCLES')
        mod.mode_before = mod.mode_after = 'REPEAT_OFFSET'
    ob.display_type = 'WIRE'
    # EEVEE's volume tiles of 8 pixels blur the wisps away.
    if scene.eevee.volumetric_tile_size == '8':
        scene.eevee.volumetric_tile_size = '4'
    return ob


def water(name="Water", size=20.0, waves=1.0, choppy=1.0, color="#1d4f6e", at=(0, 0, 0),
          speed=1.0):
    """A sea size meters square at at: an Ocean modifier (no simulation to bake, any frame on
    its own), waves meters high about, choppy 0 round to 2 sharp crests, moving speed times
    real time (keyed over the frame range, on past it), and a clear blue-green water
    material. Again: replaced. Returns the object."""
    if size <= 0 or waves < 0 or not 0 <= choppy <= 3 or speed < 0:
        raise ValueError("water: size over 0, waves 0 or more, choppy 0 to 3, speed 0 or more, "
                         "not {!r}, {!r}, {!r}, {!r}".format(size, waves, choppy, speed))
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    mesh = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = at
    mod = ob.modifiers.new("Ocean", 'OCEAN')
    mod.geometry_mode = 'GENERATE'
    mod.spatial_size = max(1, int(round(size)))
    mod.repeat_x = mod.repeat_y = 1
    mod.resolution = 10 if size <= 60 else 14
    if hasattr(mod, "viewport_resolution"):
        mod.viewport_resolution = 6
    # wave_scale 1 at a wind of 30 m/s: about 2 m from trough to crest.
    mod.wave_scale = 0.5 * waves
    mod.choppiness = choppy
    mod.wind_velocity = 30.0
    mod.use_normals = True
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nodes(mat, '''
surface = Principled(Base_Color="{color}", Roughness=0.04, IOR=1.33, Transmission_Weight=0.9)
Output(Surface=surface)
'''.format(color=color))
    ob.data.materials.append(mat)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    span = max(1, scene.frame_end - scene.frame_start)
    for frame, time in ((scene.frame_start, 0.0), (scene.frame_end, speed * span / fps)):
        mod.time = time
        mod.keyframe_insert("time", frame=frame)
    for curve in _fcurves(ob):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.extrapolation = 'LINEAR'
    for polygon in ob.data.polygons:
        polygon.use_smooth = True
    bpy.context.view_layer.update()
    return ob


def emit(ob, count=200, frames=None, lifetime=48, speed=2.0, size=0.05, shape=None,
         gravity=True, bounce=(), seed=0):
    """Particles from the surface of ob: count of them over frames (start, end; the scene's
    range), each living lifetime frames, leaving at speed m/s along the surface, falling
    with gravity; shown as shape (an object; None: a small sphere "<ob> Bit", hidden) size
    meters wide; they bounce off the objects of bounce (the ground). bake() keeps them for
    render --every. Again: replaced. Returns the particle settings."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("emit: {:s} is no mesh, particles leave a surface".format(ob.name))
    if count < 1 or lifetime < 1 or size <= 0:
        raise ValueError("emit: count and lifetime 1 or more, size over 0, not {!r}, {!r}, "
                         "{!r}".format(count, lifetime, size))
    scene = bpy.context.scene
    first, last = frames or (scene.frame_start, scene.frame_end)
    name = ob.name + " Particles"
    for mod in [m for m in ob.modifiers if m.type == 'PARTICLE_SYSTEM' and m.name == name]:
        ob.modifiers.remove(mod)
    if shape is None:
        shape = bpy.data.objects.get(ob.name + " Bit")
        if shape is None:
            bit = bpy.data.meshes.new(ob.name + " Bit")
            shape = bpy.data.objects.new(ob.name + " Bit", bit)
            scene.collection.objects.link(shape)
            import bmesh
            made = bmesh.new()
            bmesh.ops.create_icosphere(made, subdivisions=2, radius=0.5)
            made.to_mesh(bit)
            made.free()
            for polygon in bit.polygons:
                polygon.use_smooth = True
            if ob.active_material is not None:
                bit.materials.append(ob.active_material)
        # Far below everything and out of the render: only its copies show.
        shape.location = (0.0, 0.0, -1e4)
        shape.hide_render = True
        shape.hide_viewport = False
    else:
        shape = _object_of(shape, "shape")
    mod = ob.modifiers.new(name, 'PARTICLE_SYSTEM')
    system = mod.particle_system
    system.seed = int(seed)
    settings = system.settings
    settings.name = name
    settings.count = int(count)
    settings.frame_start, settings.frame_end = float(first), float(last)
    settings.lifetime = float(lifetime)
    settings.emit_from = 'FACE'
    settings.normal_factor = float(speed)
    settings.factor_random = 0.2 * float(speed)
    settings.effector_weights.gravity = 1.0 if gravity else 0.0
    settings.render_type = 'OBJECT'
    settings.instance_object = shape
    dims = max(shape.dimensions) or 1.0
    settings.particle_size = size / dims
    settings.size_random = 0.3
    settings.use_rotations = True
    settings.rotation_mode = 'NOR'
    for other in ([bounce] if isinstance(bounce, (str, bpy.types.Object)) else bounce):
        other = _object_of(other, "bounce")
        if not any(m.type == 'COLLISION' for m in other.modifiers):
            other.modifiers.new("Collision", 'COLLISION')
        other.collision.damping_factor = 0.4
        other.collision.friction_factor = 0.3
    system.point_cache.frame_start = scene.frame_start
    system.point_cache.frame_end = scene.frame_end
    ob.show_instancer_for_render = True
    bpy.context.view_layer.update()
    return settings


# -----------------------------------------------------------------------------
# Wave 10, rigging: an armature from a list of bones, the mesh bound to it with automatic
# weights, and poses keyed in degrees. Done by hand it takes edit mode, edit bones, a parent
# operator that needs a selection and an active object, and pose-bone rotation modes.

def rig(ob, bones, name=None, weights="AUTO"):
    """An armature for the mesh ob: bones [(name, head, tail), (name, head, tail, parent), ...]
    in world coordinates, a parent by its name; ob is bound to it, weights AUTO (bone heat;
    ENVELOPE where that fails), ENVELOPE, or NONE (vertex groups only, empty). The armature
    is named name or "<ob> Rig" and replaced when run again. Returns the armature."""
    weights = weights.upper()
    if weights not in ("AUTO", "ENVELOPE", "NONE"):
        raise ValueError("weights is AUTO, ENVELOPE or NONE, not {!r}".format(weights))
    if ob.type != 'MESH':
        raise ValueError("{:s} is no mesh: rig() binds a mesh".format(ob.name))
    rows = [tuple(row) for row in bones]
    names = [row[0] for row in rows]
    for row in rows:
        if len(row) not in (3, 4):
            raise ValueError("a bone is (name, head, tail) or (name, head, tail, parent), "
                             "not {!r}".format(row))
        if len(row) == 4 and row[3] is not None and row[3] not in names:
            raise ValueError("bone {:s}: no bone {!r} to be its parent, there are: {:s}".format(
                row[0], row[3], " ".join(names)))
    name = name or ob.name + " Rig"
    # Bound again: the old armature, its modifier and groups go first.
    for mod in [m for m in ob.modifiers if m.type == 'ARMATURE']:
        ob.modifiers.remove(mod)
    ob.vertex_groups.clear()
    world = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = world
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(arm)
    arm = _replace(name, arm)
    bpy.context.view_layer.update()
    with ctx(arm, "EDIT"):
        edit_bones = arm.data.edit_bones
        made = {}
        for row in rows:
            bone = edit_bones.new(row[0])
            bone.head, bone.tail = Vector(row[1]), Vector(row[2])
            if (bone.tail - bone.head).length < 1e-6:
                raise ValueError("bone {:s} has no length: head and tail are one point".format(
                    row[0]))
            made[row[0]] = bone
        for row in rows:
            if len(row) == 4 and row[3] is not None:
                made[row[0]].parent = made[row[3]]
                # A child that starts where its parent ends moves with it like a joint.
                made[row[0]].use_connect = (made[row[3]].tail - made[row[0]].head).length < 1e-4
    kind = {"AUTO": 'ARMATURE_AUTO', "ENVELOPE": 'ARMATURE_ENVELOPE',
            "NONE": 'ARMATURE_NAME'}[weights]
    with ctx([arm, ob]):
        bpy.ops.object.parent_set(type=kind, keep_transform=True)
    if weights == "AUTO" and not _rig_weighted(ob):
        # Bone heat finds no solution on meshes with holes or loose parts: envelopes then.
        ob.vertex_groups.clear()
        with ctx([arm, ob]):
            bpy.ops.object.parent_set(type='ARMATURE_ENVELOPE', keep_transform=True)
    if weights != "NONE":
        _rig_fill(ob, arm)
    return arm


def _rig_fill(ob, arm):
    """Vertices left without a weight (bone heat misses loose parts and the insides of pieces
    that overlap) go to the bone nearest them: else they stay behind when it moves. Returns
    how many."""
    import numpy as np
    empty = [v.index for v in ob.data.vertices if not any(g.weight > 0 for g in v.groups)]
    bones = [bone for bone in arm.data.bones if bone.use_deform]
    if not empty or not bones:
        return 0
    to_arm = arm.matrix_world.inverted() @ ob.matrix_world
    points = np.array([tuple(to_arm @ ob.data.vertices[i].co) for i in empty])
    far = []
    for bone in bones:
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        axis = tail - head
        t = np.clip((points - head) @ axis / max(1e-12, float(axis @ axis)), 0.0, 1.0)
        far.append(np.linalg.norm(points - (head + t[:, None] * axis), axis=1))
    nearest = np.argmin(np.array(far), axis=0)
    for k, bone in enumerate(bones):
        chosen = [empty[i] for i in np.nonzero(nearest == k)[0]]
        if chosen:
            group = ob.vertex_groups.get(bone.name) or ob.vertex_groups.new(name=bone.name)
            group.add(chosen, 1.0, 'REPLACE')
    return len(empty)


def _rig_weighted(ob):
    """True when some vertex has a weight in a group."""
    return any(group.weight > 0 for vertex in ob.data.vertices for group in vertex.groups)


def pose(arm, bone, frame=None, rot=None, loc=None, scale=None):
    """Pose a bone of the armature: rot in degrees (x, y, z) around the bone's own axes, loc and
    scale as in bpy; with frame, keyed there. Returns the pose bone."""
    if arm.type != 'ARMATURE':
        raise ValueError("{:s} is no armature: make one with rig(...)".format(arm.name))
    if bone not in arm.pose.bones:
        import difflib
        close = difflib.get_close_matches(bone, arm.pose.bones.keys(), 3)
        raise ValueError("no bone {!r} in {:s}{:s}".format(bone, arm.name, (
            ", close: " + ", ".join(close)) if close else ", bones: " + " ".join(
                arm.pose.bones.keys())))
    pb = arm.pose.bones[bone]
    paths = []
    if rot is not None:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = _radians(rot)
        paths.append("rotation_euler")
    if loc is not None:
        pb.location = loc
        paths.append("location")
    if scale is not None:
        pb.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
        paths.append("scale")
    if frame is not None:
        for path in paths:
            pb.keyframe_insert(path, frame=frame)
        for curve in _fcurves(arm):
            if curve.data_path.startswith('pose.bones["{:s}"]'.format(bone)):
                for point in curve.keyframe_points:
                    if abs(point.co.x - frame) < 1e-3:
                        point.interpolation = 'BEZIER'
    bpy.context.view_layer.update()
    return pb


# -----------------------------------------------------------------------------
# Wave 11, physics: rigid bodies, colliders, cloth and baking. A simulation is computed frame
# after frame; a render or look that jumps to frame 60 shows it at its start unless it is baked.

# Cloth presets: (mass kg, tension and compression stiffness, bending, air damping).
_CLOTH = {"cotton": (0.3, 15, 0.5, 1.0), "silk": (0.15, 5, 0.05, 1.0),
          "leather": (0.4, 80, 150, 1.0), "rubber": (3.0, 15, 25, 1.0),
          "denim": (1.0, 40, 10, 1.0)}


def _phys_world():
    """The rigid body world of the scene, made if there is none, its cache over the film."""
    scene = bpy.context.scene
    if scene.rigidbody_world is None:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    if world.collection is None:
        world.collection = bpy.data.collections.new("RigidBodyWorld")
    world.point_cache.frame_start = scene.frame_start
    world.point_cache.frame_end = scene.frame_end
    return world


def rigid(ob, kind="ACTIVE", mass=1.0, shape="CONVEX_HULL", friction=0.5, bounce=0.1):
    """ob takes part in the rigid body simulation: kind ACTIVE (falls, collides) or PASSIVE
    (stays, others hit it); shape CONVEX_HULL, MESH (exact, for passive ground), BOX, SPHERE.
    Again: the settings change. Returns ob."""
    kind, shape = kind.upper(), shape.upper()
    if kind not in ("ACTIVE", "PASSIVE"):
        raise ValueError("kind is ACTIVE or PASSIVE, not {!r}".format(kind))
    _phys_world()
    if ob.rigid_body is None:
        op("rigidbody.object_add", ob, type=kind)
    body = ob.rigid_body
    body.type = kind
    body.collision_shape = shape
    body.mass = mass
    body.friction = friction
    body.restitution = bounce
    return ob


def collider(ob, friction=0.5, bounce=0.0):
    """ob stays where it is and stops what falls on it: a passive rigid body (exact shape) and a
    collision for cloth. Returns ob."""
    rigid(ob, "PASSIVE", shape="MESH", friction=friction, bounce=bounce)
    if not any(mod.type == 'COLLISION' for mod in ob.modifiers):
        ob.modifiers.new("Collision", 'COLLISION')
    ob.collision.cloth_friction = 5 + 20 * friction
    return ob


def cloth(ob, preset="cotton", pin=None, quality=5):
    """ob is cloth: it falls and drapes over colliders. preset cotton silk leather rubber denim;
    pin: a vertex group (name) whose vertices stay put. The mesh needs vertices to bend: a
    plane of 4 corners can not fold, subdivide it (add('grid', ...) or modifier SUBSURF before).
    Again: the settings change. Returns the Cloth modifier."""
    if preset not in _CLOTH:
        raise ValueError("no preset {!r}, use: {:s}".format(preset, " ".join(_CLOTH)))
    if ob.type != 'MESH':
        raise ValueError("{:s} is no mesh: cloth needs one".format(ob.name))
    mod = next((m for m in ob.modifiers if m.type == 'CLOTH'), None) or \
        ob.modifiers.new("Cloth", 'CLOTH')
    mass, stiffness, bending, air = _CLOTH[preset]
    settings = mod.settings
    settings.quality = quality
    settings.mass = mass
    settings.tension_stiffness = settings.compression_stiffness = stiffness
    settings.bending_stiffness = bending
    settings.air_damping = air
    mod.collision_settings.use_self_collision = False
    if pin is not None:
        if pin not in ob.vertex_groups:
            raise ValueError("no vertex group {!r} on {:s} to pin, there are: {:s}".format(
                pin, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
        settings.vertex_group_mass = pin
    scene = bpy.context.scene
    mod.point_cache.frame_start = scene.frame_start
    mod.point_cache.frame_end = scene.frame_end
    return mod


def _phys_caches(scene):
    """(owner name, point cache) of every simulation of the scene."""
    caches = []
    if scene.rigidbody_world is not None and scene.rigidbody_world.enabled:
        caches.append(("rigid bodies", scene.rigidbody_world.point_cache))
    for ob in scene.objects:
        for mod in ob.modifiers:
            cache = getattr(mod, "point_cache", None)
            if cache is not None and mod.show_render:
                caches.append((ob.name, cache))
        for system in getattr(ob, "particle_systems", ()):
            caches.append((ob.name, system.point_cache))
    return caches


def bake():
    """Compute every simulation of the scene over its frames and keep it: then any frame, in
    any order (look --frame, render --every), shows the right state. Run again after changing
    the scene. Returns the number of simulations baked."""
    scene = bpy.context.scene
    caches = _phys_caches(scene)
    if not caches:
        raise ValueError("nothing to bake: no rigid body, cloth or particles in the scene")
    for _owner, cache in caches:
        cache.frame_start = scene.frame_start
        cache.frame_end = scene.frame_end
    world = scene.rigidbody_world
    if world is not None:
        # Its cache reset: Blender 4.2 bakes on from frames it kept after a body changed.
        world.time_scale = world.time_scale
    now = scene.frame_current
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.free_bake_all()
        bpy.ops.ptcache.bake_all(bake=True)
    scene.frame_set(now)
    return len(caches)


# -----------------------------------------------------------------------------
# Wave 12, output: film settings in one call, the GPU when there is one. The commands still,
# render --estimate and video --fps/--quality/--audio use the functions at the end of the file.

def film(transparent=None, motion_blur=None, time_limit=None, denoise=None):
    """Settings of the picture, each left as it is when None: transparent background (PNG and
    EXR keep it; an H.264 video shows black there), motion_blur, time_limit seconds a frame may
    take (0: none; Cycles, EEVEE from Blender 5.3), denoise (Cycles). Returns them as they
    are now."""
    scene = bpy.context.scene
    render = scene.render
    if transparent is not None:
        render.film_transparent = bool(transparent)
    if motion_blur is not None:
        render.use_motion_blur = bool(motion_blur)
    if time_limit is not None:
        for engine in (scene.eevee, getattr(scene, "cycles", None)):
            if engine is not None and hasattr(engine, "time_limit"):
                engine.time_limit = float(time_limit)
    if denoise is not None and hasattr(scene, "cycles"):
        scene.cycles.use_denoising = bool(denoise)
    # EEVEE has a time limit from Blender 5.3 on, Cycles before.
    limits = [engine.time_limit for engine in (scene.eevee, getattr(scene, "cycles", None))
              if engine is not None and hasattr(engine, "time_limit")]
    return {"transparent": render.film_transparent, "motion_blur": render.use_motion_blur,
            "time_limit": limits[0] if limits else None,
            "denoise": scene.cycles.use_denoising if hasattr(scene, "cycles") else None}


def use_gpu():
    """Cycles on the GPU when the machine has one (OPTIX CUDA HIP METAL ONEAPI), else on the
    CPU. Returns the kind used: "CUDA", or "CPU"."""
    scene = bpy.context.scene
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is not None:
        prefs = addon.preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            devices = [device for device in prefs.devices if device.type == kind]
            if devices:
                for device in devices:
                    device.use = True
                scene.cycles.device = 'GPU'
                return kind
        prefs.compute_device_type = 'NONE'
    if hasattr(scene, "cycles"):
        scene.cycles.device = 'CPU'
    return "CPU"


# -----------------------------------------------------------------------------
# Wave 13, compositing: effects on every rendered picture in one call, built from the node
# groups Blender ships, as a compositor effect of Blender 5 (the scene's node tree of 4.x is
# deprecated there). Done by hand: an empty node group, its interface, group nodes, links.

_POST = "AI Post"
# The effects in the order they work on the picture: (argument, node group, its input).
_POST_STEPS = (("bloom", "Bloom", "Strength"), ("aberration", "Chromatic Aberration", "Factor"),
               ("contrast", "Tune Image", "Contrast"), ("vignette", "Vignette", "Factor"),
               ("grain", "Film Grain", "Factor"))


def post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0):
    """Effects on the rendered picture, in every frame, look and still: bloom (a glow around
    bright parts, 1 is clear), vignette (darker corners, 0 to 1), grain (film grain, 0 to 1),
    contrast (-1 to 1), aberration (color fringes, 0 to 1). All 0: no effects. Again: the
    effects are set anew. Returns the compositor node tree, or None."""
    scene = bpy.context.scene
    amounts = {"bloom": bloom, "aberration": aberration, "contrast": contrast,
               "vignette": vignette, "grain": grain}
    effects = getattr(scene, "compositor_effects", None)
    # Blender 5.0 to 5.2 have no effects: the scene's compositing node group, which takes the
    # picture from a Render Layers node.
    legacy = effects is None
    if legacy and not hasattr(scene, "compositing_node_group"):
        return _post_scene_nodes(scene, amounts)
    if legacy:
        old = scene.compositing_node_group
        if old is not None and old.name != _POST:
            raise ValueError("the scene has a compositing node group of its own, {!r}: post() "
                             "would replace it; scene.compositing_node_group = None "
                             "first".format(old.name))
    else:
        old = effects.get(_POST)
    if not any(amounts.values()):
        if old is not None and legacy:
            scene.compositing_node_group = None
        elif old is not None:
            effects.remove(old)
        return None
    tree = bpy.data.node_groups.get(_POST)
    if tree is None or tree.bl_idname != 'CompositorNodeTree':
        tree = bpy.data.node_groups.new(_POST, 'CompositorNodeTree')
    tree.nodes.clear()
    tree.interface.clear()
    if not legacy:
        tree.interface.new_socket("Image", in_out='INPUT', socket_type='NodeSocketColor')
    tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    begin = tree.nodes.new("CompositorNodeRLayers" if legacy else "NodeGroupInput")
    end = tree.nodes.new("NodeGroupOutput")
    socket = begin.outputs["Image"] if legacy else begin.outputs[0]
    shipped = {item for names in _shape_assets().values() for item in names}
    for step, (argument, group, setting) in enumerate(_POST_STEPS):
        if not amounts[argument]:
            continue
        if group == "Bloom" and group not in shipped:
            # Blender 5.2 ships no Bloom group: the bloom of the Glare node is what it is made of.
            node = tree.nodes.new("CompositorNodeGlare")
            node.label = group
            node.inputs["Type"].default_value = "Bloom"
            node.inputs["Strength"].default_value = amounts[argument]
        else:
            node = essentials(group, tree, **{setting: amounts[argument]})
        node.location = (200 * (step + 1), 0)
        tree.links.new(socket, node.inputs[0])
        socket = node.outputs[0]
    end.location = (200 * (len(_POST_STEPS) + 1), 0)
    tree.links.new(socket, end.inputs[0])
    if legacy:
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        return tree
    effect = old or effects.new(name=_POST)
    effect.node_group = tree
    effect.enable_for_render = True
    return tree


def _post_scene_nodes(scene, amounts):
    """post() before Blender 5: nodes in the scene's own compositing tree, between its Render
    Layers and Composite node, all named "{_POST} ...". No grain there (no noise node)."""
    scene.use_nodes = True
    tree = scene.node_tree
    for node in [node for node in tree.nodes if node.name.startswith(_POST)]:
        tree.nodes.remove(node)

    def first(kind):
        return next((n for n in tree.nodes if n.bl_idname == kind), None) or tree.nodes.new(kind)

    layers = first("CompositorNodeRLayers")
    composite = first("CompositorNodeComposite")
    socket = layers.outputs["Image"]

    def add(kind, label):
        node = tree.nodes.new(kind)
        node.name = _POST + " " + label
        node.label = label
        node.location = (200 * (len(tree.nodes) - 2), 0)
        return node

    def chain(node, into=0):
        tree.links.new(socket, node.inputs[into])
        return node.outputs[0]

    if amounts["bloom"]:
        glare = add("CompositorNodeGlare", "Bloom")
        glare.glare_type = 'BLOOM'
        glare.quality = 'HIGH'
        glare.threshold = 1.0
        if "Strength" in glare.inputs:
            # Blender 4.4 and 4.5: the strength of Blender 5; they leave mix aside.
            glare.inputs["Strength"].default_value = amounts["bloom"]
        else:
            # 4.2: mix -1 is the picture alone, 1 the glow alone. -1 + 0.2 * bloom matches the
            # strength of 4.5 (measured from 0.5 to 3).
            glare.mix = max(-0.95, min(0.5, -1.0 + 0.2 * amounts["bloom"]))
        socket = chain(glare)
    if amounts["aberration"]:
        lens = add("CompositorNodeLensdist", "Aberration")
        lens.inputs["Dispersion"].default_value = 0.1 * min(1.0, amounts["aberration"])
        socket = chain(lens)
    if amounts["contrast"]:
        bright = add("CompositorNodeBrightContrast", "Contrast")
        bright.inputs["Contrast"].default_value = 50.0 * amounts["contrast"]
        socket = chain(bright)
    if amounts["vignette"]:
        ellipse = add("CompositorNodeEllipseMask", "Vignette Mask")
        ellipse.width = ellipse.height = 0.95
        ellipse.inputs["Value"].default_value = 1.0
        blur = add("CompositorNodeBlur", "Vignette Blur")
        blur.use_relative = True
        blur.factor_x = blur.factor_y = 30.0
        tree.links.new(ellipse.outputs[0], blur.inputs[0])
        mix = add("CompositorNodeMixRGB", "Vignette")
        mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = min(1.0, amounts["vignette"])
        tree.links.new(blur.outputs[0], mix.inputs[2])
        socket = chain(mix, 1)
    if amounts["grain"]:
        print("post(): no grain before Blender 5, the rest is set")
    tree.links.new(socket, composite.inputs["Image"])
    scene.render.use_compositing = True
    return tree if any(amounts.values()) else None


# -----------------------------------------------------------------------------
# Wave 14, assets: files in and out. Import operators of Blender 5 have new names (wm.obj_import,
# not import_scene.obj), imported models come at any scale, and an export that leaves things
# out (selection, modifiers) says nothing. load() and the commands import, export and deliver
# put each in one call that also says what came in or went out.

# Importer and exporter by the ending of a file: (operator, keywords) of bpy.ops.
_IMPORT = {".obj": ("wm.obj_import", {}), ".stl": ("wm.stl_import", {}),
           ".ply": ("wm.ply_import", {}), ".fbx": ("import_scene.fbx", {}),
           ".glb": ("import_scene.gltf", {}), ".gltf": ("import_scene.gltf", {}),
           ".usd": ("wm.usd_import", {}), ".usda": ("wm.usd_import", {}),
           ".usdc": ("wm.usd_import", {}), ".usdz": ("wm.usd_import", {}),
           ".abc": ("wm.alembic_import", {}),
           # Motion capture: an armature with its motion, the scene's frames and fps kept.
           ".bvh": ("import_anim.bvh", {"update_scene_fps": False,
                                        "update_scene_duration": False})}
_EXPORT = {".obj": ("wm.obj_export", {"export_selected_objects": True,
                                       "apply_modifiers": True}),
           ".stl": ("wm.stl_export", {"export_selected_objects": True, "apply_modifiers": True}),
           ".ply": ("wm.ply_export", {"export_selected_objects": True, "apply_modifiers": True}),
           ".fbx": ("export_scene.fbx", {"use_selection": True, "use_mesh_modifiers": True}),
           ".glb": ("export_scene.gltf", {"use_selection": True, "export_format": 'GLB',
                                          "export_apply": True}),
           ".gltf": ("export_scene.gltf", {"use_selection": True,
                                           "export_format": 'GLTF_SEPARATE', "export_apply": True}),
           ".usd": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdc": ("wm.usd_export", {"selected_objects_only": True}),
           ".usda": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdz": ("wm.usd_export", {"selected_objects_only": True}),
           ".abc": ("wm.alembic_export", {"selected": True})}


def _asset_op(name):
    module, _dot, op_name = name.partition(".")
    return getattr(getattr(bpy.ops, module), op_name)


def _asset_box(obs):
    """(low, high) corners of the world boxes of the objects as they render."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in (o.evaluated_get(depsgraph) for o in obs)
              for corner in ob.bound_box if _has_surface(ob)]
    if not points:
        return Vector(), Vector()
    return (Vector([min(p[i] for p in points) for i in range(3)]),
            Vector([max(p[i] for p in points) for i in range(3)]))


def _asset_facts(obs):
    """Objects, faces, materials and size of what came in or goes out, in one short line."""
    meshes = [ob for ob in obs if ob.type == 'MESH']
    faces = sum(len(ob.data.polygons) for ob in meshes)
    materials = {slot.material.name for ob in obs for slot in ob.material_slots if slot.material}
    low, high = _asset_box(obs)
    size = high - low
    return "{:d} objects, {:s} faces, {:d} materials, {:s} x {:s} x {:s}".format(
        len(obs), "{:.1f}k".format(faces / 1000) if faces >= 10000 else str(faces),
        len(materials), _num(size.x), _num(size.y), _num(size.z))


def load(path, size=None, ground=True, at=(0, 0, 0), name=None):
    """Bring a model file in: obj stl ply fbx glb gltf usd usdz abc, motion capture (bvh: an
    armature with its motion, for retarget()), or the objects of a .blend.
    Its objects go under an empty named name (the file's name), scaled so the largest side is
    size (None: as it came), its middle over `at`, standing on z = at's z when ground. A name
    that exists is replaced, with what came in under it. Returns the empty."""
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    ending = os.path.splitext(full)[1].lower()
    if ending != ".blend" and ending not in _IMPORT:
        raise ValueError("can not import {!r}: {:s} .blend".format(
            ending, " ".join(sorted(_IMPORT))))
    _object_mode()
    before = set(bpy.data.objects)
    if ending == ".blend":
        with bpy.data.libraries.load(full, link=False) as (source, into):
            into.objects = list(source.objects)
        for ob in into.objects:
            if ob is not None and ob.name not in bpy.context.collection.objects:
                bpy.context.collection.objects.link(ob)
    else:
        import io
        operator, settings = _IMPORT[ending]
        # Importers print their progress: it says nothing the result does not.
        with contextlib.redirect_stdout(io.StringIO()):
            _asset_op(operator)(filepath=full, **settings)
    new = [ob for ob in bpy.data.objects if ob not in before]
    if not new:
        raise RuntimeError("{:s} brought no objects in".format(path))
    name = name or os.path.splitext(os.path.basename(full))[0]
    old = bpy.data.objects.get(name)
    if old is not None and old not in before:
        # It came in with the file, with the name the empty takes: it stays, named apart.
        old.name = "{:s} {:s}".format(name, old.type.lower())
    elif old is not None:
        # An earlier load of that name: what came in then goes with it, else it would stay
        # under the new empty, a second model in the same place.
        _remove(list(old.children_recursive))
        for ob in new:
            # Named as the file while the old empty had that name: as the first load names it.
            if re.fullmatch(re.escape(name) + r"\.\d{3}", ob.name):
                ob.name = "{:s} {:s}".format(name, ob.type.lower())
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root = _replace(name, root)
    bpy.context.view_layer.update()
    for ob in new:
        if ob.parent is None:
            world = ob.matrix_world.copy()
            ob.parent = root
            ob.matrix_world = world
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    side = max(high - low)
    if size and side > 0:
        root.scale = (size / side,) * 3
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    middle = (low + high) / 2
    goal = Vector(at)
    root.location += Vector((goal.x - middle.x, goal.y - middle.y,
                             (goal.z - low.z) if ground else 0.0))
    bpy.context.view_layer.update()
    return root


def _asset_tree(root):
    """root and everything below it."""
    return [root] + list(root.children_recursive)


# -----------------------------------------------------------------------------
# Wave 21, the items of the roadmap that were left: what is at a pixel (pick), the layout from
# four sides and debug shadings (look --views, --shading), the engine chosen by the machine
# (engine="AUTO"), data from another .blend (append) and how far a long step is (progress).

def _gpu_off():
    """BLENDER_AI_FIRST_GPU=off: this Blender must not draw. start --no-gpu sets it, and start
    sets it where `doctor --fix` found that drawing ends Blender (Mesa on some Windows)."""
    return os.environ.get("BLENDER_AI_FIRST_GPU", "").strip().lower() in ("off", "0", "no")


def _gpu_device():
    """The kind of GPU this Blender draws with: "SOFTWARE" (llvmpipe), a vendor such as
    "NVIDIA", or None when it has no GPU context. Starts the context when nothing did yet."""
    if _gpu_off():
        return None
    import gpu as gpu_module
    try:
        return gpu_module.platform.device_type_get()
    except Exception:
        pass
    try:
        if hasattr(gpu_module, "init"):
            gpu_module.init()
            return gpu_module.platform.device_type_get()
    except Exception:
        pass
    return None


def _auto_engine():
    """EEVEE where a real GPU draws; Cycles on the CPU where only a software one (llvmpipe) or
    none does: EEVEE takes 3 to 30 s a frame there, Cycles at low samples well under one. EEVEE
    too where toon materials are: Cycles has no Shader to RGB, they would lose their two tones."""
    if _toon_materials():
        return "EEVEE"
    return "CYCLES" if _gpu_device() in (None, "SOFTWARE") else "EEVEE"


_DRAWN = ('BLENDER_WORKBENCH', 'BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT')
# The engines Cycles stood in for, each said once to the agent.
_STOOD_IN = set()
# Set once a render failed for want of a GPU context, where Blender opens it with the first
# picture (no gpu.init: Blender 4.x).
_NO_CONTEXT = []


def _drawing_fails(scene):
    """True where a render with the scene's engine needs a GPU this Blender does not have."""
    if scene.render.engine not in _DRAWN:
        return False
    if _gpu_off() or _NO_CONTEXT:
        return True
    import gpu as gpu_module
    # Without gpu.init the context opens with the first picture: before it, none is known.
    return hasattr(gpu_module, "init") and _gpu_device() is None


@contextlib.contextmanager
def _stand_in(scene):
    """Cycles on the CPU renders for a while where the scene's engine needs a GPU this Blender
    has not: no GPU context, or BLENDER_AI_FIRST_GPU=off. The scene keeps its engine.

    Workbench in flat object or single colors (visible) comes out as exactly those colors: an
    emission override, one sample. Workbench shaded (look --fast, --shading) and EEVEE render
    the scene's materials and lights at low samples: the layout, not the Workbench look."""
    engine = scene.render.engine
    if not _drawing_fails(scene):
        yield
        return
    import _cycles
    cycles = scene.cycles
    denoise = bool(getattr(_cycles, "with_openimagedenoise", False))
    changes = [(scene.render, "engine", 'CYCLES'), (cycles, "device", 'CPU')]
    override = None
    shading = scene.display.shading
    if engine == 'BLENDER_WORKBENCH' and shading.light == 'FLAT' and \
            shading.color_type in ('OBJECT', 'SINGLE'):
        override = bpy.data.materials.new("AIF stand-in")
        tree = _nodes(override)
        tree.nodes.clear()
        emission = tree.nodes.new("ShaderNodeEmission")
        if shading.color_type == 'OBJECT':
            info = tree.nodes.new("ShaderNodeObjectInfo")
            tree.links.new(info.outputs["Color"], emission.inputs["Color"])
        else:
            emission.inputs["Color"].default_value = (*shading.single_color, 1.0)
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(emission.outputs[0], out.inputs[0])
        # One sample, a box filter as narrow as Cycles takes: each pixel one object's color.
        changes += [(cycles, "samples", 1), (cycles, "use_denoising", False),
                    (cycles, "pixel_filter_type", 'BOX'), (cycles, "filter_width", 0.01),
                    (scene.render, "dither_intensity", 0.0)]
        changes += [(layer, "material_override", override) for layer in scene.view_layers]
    elif engine == 'BLENDER_WORKBENCH':
        changes += [(cycles, "samples", 8), (cycles, "use_denoising", denoise)]
    else:
        samples = max(8, min(64, scene.eevee.taa_render_samples))
        changes += [(cycles, "samples", samples), (cycles, "use_denoising", denoise)]
    if engine not in _STOOD_IN:
        import sys
        _STOOD_IN.add(engine)
        # On stderr: the commands (look, render) leave out what Blender prints.
        print("no GPU drawing in this Blender: Cycles on the CPU renders in place of {:s}{:s}"
              .format("Workbench" if engine == 'BLENDER_WORKBENCH' else "EEVEE",
                      " (look --fast shows the scene's own lights)"
                      if engine == 'BLENDER_WORKBENCH' else ""), file=sys.stderr)
    try:
        with _changed(changes):
            yield
    finally:
        if override is not None:
            bpy.data.materials.remove(override)


def _render_still():
    """bpy.ops.render.render(write_still=True) of the scene, Cycles standing in for an engine
    that needs a GPU where this Blender has none (_stand_in). Where the context opens with the
    first picture, a render that fails without one is done again by Cycles."""
    scene = bpy.context.scene
    try:
        with _stand_in(scene):
            bpy.ops.render.render(write_still=True)
        return
    except RuntimeError as ex:
        import gpu as gpu_module
        words = ("gpu", "context", "opengl", "egl", "vulkan", "metal", "display", "shader")
        if (scene.render.engine not in _DRAWN or _NO_CONTEXT or hasattr(gpu_module, "init")
                or _gpu_device() is not None or
                not any(word in str(ex).lower() for word in words)):
            raise
    _NO_CONTEXT.append(True)
    with _stand_in(scene):
        bpy.ops.render.render(write_still=True)


def _toon_materials():
    """Names of the materials objects use that need EEVEE (Shader to RGB: toon())."""
    used = {slot.material for ob in bpy.data.objects for slot in ob.material_slots
            if slot.material is not None}
    return sorted(mat.name for mat in used if mat.node_tree is not None and any(
        node.bl_idname == "ShaderNodeShaderToRGB" for node in mat.node_tree.nodes))


def aif_pick(x, y, width=480, frame=None):
    """What the camera sees at pixel x, y (from the top left) of a picture `width` wide, as look
    makes it: the object, the point, its distance, which way the surface faces, the material.
    Returns one line."""
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    render = scene.render
    height = max(1, round(width * render.resolution_y / render.resolution_x))
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("{:g} {:g} is outside the picture of {:d}x{:d} (--width {:d})".format(
            x, y, width, height, width))
    before = scene.frame_current
    if frame is not None:
        scene.frame_set(frame)
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        camera = scene.camera.evaluated_get(depsgraph)
        data = camera.data
        if data.type not in {'PERSP', 'ORTHO'}:
            raise RuntimeError("pick works with a perspective or orthographic camera")
        corners = data.view_frame(scene=scene)
        left, right = min(c.x for c in corners), max(c.x for c in corners)
        bottom, top = min(c.y for c in corners), max(c.y for c in corners)
        u, v = (x + 0.5) / width, 1.0 - (y + 0.5) / height
        point = Vector((left + u * (right - left), bottom + v * (top - bottom), corners[0].z))
        matrix = camera.matrix_world.normalized()
        if data.type == 'ORTHO':
            origin = matrix @ Vector((point.x, point.y, 0.0))
            direction = (matrix.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        else:
            origin = matrix.translation.copy()
            direction = (matrix @ point - origin).normalized()
        hit, location, normal, index, ob, _matrix = scene.ray_cast(depsgraph, origin, direction)
        if not hit:
            return "{:g} {:g}: nothing, the background (world)".format(x, y)
        material = None
        if ob.type == 'MESH' and 0 <= index < len(ob.data.polygons) and ob.material_slots:
            slots = ob.material_slots
            material = slots[min(ob.data.polygons[index].material_index, len(slots) - 1)].material
        return "{:g} {:g}: {:s} at ({:s}), {:s} m from the camera, faces ({:s}), {:s}".format(
            x, y, ob.original.name if ob.original else ob.name,
            ", ".join(_num(c) for c in location), _num((location - origin).length),
            ", ".join(_num(c) for c in normal),
            "material " + material.name if material else "no material")
    finally:
        if scene.frame_current != before:
            scene.frame_set(before)


# look --shading MODE: how Workbench shows the scene, each for a question of the agent.
_SHADINGS = {
    "random": [("color_type", 'RANDOM')],        # which part is which object
    "xray": [("show_xray", True), ("xray_alpha", 0.35)],   # what is hidden inside or behind
    "matcap": [("light", 'MATCAP')],              # the shape: dents, bumps, smoothness
    "flat": [("light", 'FLAT')],                  # the silhouettes and the colors alone
    "texture": [("color_type", 'TEXTURE')],       # image textures and how the UVs lay them
    "cavity": [("show_cavity", True)],            # edges and creases drawn out
}


def _shading_settings(scene, mode):
    """Workbench as look --fast, shaded as `mode` says (_SHADINGS)."""
    if mode not in _SHADINGS:
        raise ValueError("no shading {!r}: {:s}".format(mode, " ".join(sorted(_SHADINGS))))
    shading = scene.display.shading
    return _fast_settings(scene) + [(shading, name, value) for name, value in _SHADINGS[mode]]


def _views_cells(scene, width, frame):
    """look --views: the camera's picture, then the subjects seen from the front (-Y), the
    side (+X) and from above, orthographic, in Workbench. The scene camera is a red cone in the
    three. Returns four arrays of pixels, each `width` wide."""
    import tempfile
    import bmesh
    render = scene.render
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = _subjects(scene, depsgraph)
    if not objects:
        raise RuntimeError("nothing to show: no object with a surface")
    points = _frame_points(scene, objects, None if frame is None else [frame])
    if scene.camera is not None:
        # Where the camera stands is part of the layout.
        points.append(scene.camera.matrix_world.translation.copy())
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    middle, size = (low + high) / 2, high - low
    reach = max(size.length, 0.01)
    made = []
    cells = []
    try:
        data = bpy.data.cameras.new("AIF View")
        made.append(data)
        data.type = 'ORTHO'
        data.clip_start, data.clip_end = reach * 0.001, reach * 10
        eye = bpy.data.objects.new("AIF View", data)
        made.append(eye)
        scene.collection.objects.link(eye)
        cone = None
        if scene.camera is not None:
            mesh = bpy.data.meshes.new("AIF Camera Mark")
            made.append(mesh)
            bm = bmesh.new()
            # Its tip at the origin, opening along -Z: where the camera is and the way it looks.
            bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.5, radius2=0.0,
                                  depth=1.0)
            bmesh.ops.translate(bm, verts=bm.verts, vec=(0.0, 0.0, -0.5))
            bm.to_mesh(mesh)
            bm.free()
            red = bpy.data.materials.new("AIF Camera Mark")
            made.append(red)
            red.diffuse_color = (1.0, 0.05, 0.05, 1.0)
            # look --fast shows the color of the shader where there is one.
            for node in red.node_tree.nodes if red.node_tree else ():
                if "Base Color" in node.inputs:
                    node.inputs["Base Color"].default_value = (1.0, 0.05, 0.05, 1.0)
            mesh.materials.append(red)
            cone = bpy.data.objects.new("AIF Camera Mark", mesh)
            made.append(cone)
            scene.collection.objects.link(cone)
            cone.matrix_world = scene.camera.matrix_world.normalized()
            cone.scale = (reach * 0.06,) * 3
            cone.hide_render = True
        aspect = render.resolution_x / render.resolution_y
        # (from where, Euler angles) for front, side, top.
        sides = [((0, -1, 0), (math.radians(90), 0, 0)), ((1, 0, 0), (math.radians(90), 0,
                                                                         math.radians(90))),
                 ((0, 0, 1), (0, 0, 0))]
        percentage = max(1, min(100, math.ceil(100 * width / render.resolution_x)))
        camera_before = scene.camera
        with tempfile.TemporaryDirectory() as directory:
            for view in range(4):
                png = os.path.join(directory, "view{:d}.png".format(view))
                changes = [(render, "filepath", render.filepath),
                           (render, "resolution_percentage", percentage)]
                if view == 0:
                    if scene.camera is None:
                        cells.append(None)
                        continue
                else:
                    away, angles = sides[view - 1]
                    eye.location = middle + Vector(away) * reach * 2
                    eye.rotation_euler = angles
                    # The box seen from this side, with room, in the picture's proportions:
                    # the scale is the longer side of the picture.
                    wide, high = [abs(size[i]) for i in range(3) if not away[i]]
                    data.ortho_scale = 1.15 * (max(wide, high * aspect) if aspect >= 1 else
                                               max(high, wide / aspect)) + 1e-3
                    if cone is not None:
                        changes.append((cone, "hide_render", False))
                try:
                    scene.camera = camera_before if view == 0 else eye
                    with _changed(changes + _fast_settings(scene)), _png(render.image_settings):
                        aif_render_frame(scene.frame_current if frame is None else frame, png)
                finally:
                    scene.camera = camera_before
                cells.append(_shrink(aif_pixels(png)[:, :, :3], width))
    finally:
        for block in reversed(made):
            for collection in (bpy.data.objects, bpy.data.cameras, bpy.data.meshes,
                               bpy.data.materials):
                if block in collection.values():
                    collection.remove(block)
                    break
    return cells


def aif_look_views(path, width=480, frame=None):
    """One picture of four: camera | front, side | top, each width/2 wide, a gray line between.
    Returns [width, height]."""
    import numpy as np
    scene = bpy.context.scene
    before = scene.frame_current
    try:
        cells = _views_cells(scene, max(16, width // 2), frame)
    finally:
        if scene.frame_current != before:
            scene.frame_set(before)
    shown = [cell for cell in cells if cell is not None]
    height = max(cell.shape[0] for cell in shown)
    cell_width = max(cell.shape[1] for cell in shown)
    sheet = np.full((2 * height + 2, 2 * cell_width + 2, 3), 0.5, dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // 2) * (height + 2), (i % 2) * (cell_width + 2)
        if cell is None:
            sheet[y:y + height, x:x + cell_width] = 0.1
        else:
            sheet[y:y + cell.shape[0], x:x + cell.shape[1]] = cell
    return aif_save_image(sheet, path)


# What append() takes from a .blend, by the name of the collection in bpy.data.
_APPEND_KINDS = ("materials", "node_groups", "worlds", "objects", "collections", "actions",
                 "images", "meshes", "texts", "brushes", "palettes")


def append(path, kind=None, names=None):
    """Data from a .blend file into this one, copied: kind materials node_groups worlds objects
    collections actions images meshes texts; names: those (None: all of the kind). A name that
    exists is replaced, what used the old uses the new. Objects and collections are put into
    the scene. No kind: prints what the file has. Returns what came in."""
    import difflib
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    if kind is not None and kind not in _APPEND_KINDS:
        raise ValueError("no kind {!r}: {:s}".format(kind, " ".join(_APPEND_KINDS)))
    if isinstance(names, str):
        names = [names]
    wanted = []
    with bpy.data.libraries.load(full, link=False) as (source, into):
        if kind is None:
            for each in _APPEND_KINDS:
                found = [n for n in getattr(source, each) if not n.startswith(".")]
                if found:
                    print("{:s} {:d}: {:s}".format(each, len(found), ", ".join(found[:12]) + (
                        " ..." if len(found) > 12 else "")))
            return None
        there = list(getattr(source, kind))
        for name in (there if names is None else names):
            if name not in there:
                close = difflib.get_close_matches(name, there, 3)
                raise ValueError("{:s} has no {:s} {!r}{:s}".format(
                    os.path.basename(path), kind, name, ", close: " + ", ".join(close)
                    if close else ""))
            wanted.append(name)
        # Blender puts what it loaded into this list, in place of the names.
        setattr(into, kind, list(wanted))
    collection = getattr(bpy.data, kind)
    came = []
    for name, item in zip(wanted, getattr(into, kind)):
        if item is None:
            continue
        old = collection.get(name)
        if old is not None and old != item:
            # Blender named the new one Name.001: the old one gives way.
            old.user_remap(item)
            collection.remove(old)
            item.name = name
        if kind == "objects" and item.name not in bpy.context.scene.collection.all_objects:
            bpy.context.scene.collection.objects.link(item)
        elif kind == "collections" and item.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(item)
        came.append(item)
    return came


def _progress(text):
    """server.py puts its own in place: it sends the line to the agent while the step runs."""


def progress(done, total=None, what=""):
    """Say how far a long step is, in a loop of your code: the agent sees "37/100 frames" while
    it runs (after 5 s, then every 10 s at most), and the stop message says it when the step is
    stopped. Costs nothing between."""
    text = "{:g}/{:g}".format(done, total) if total else "{:g}".format(done)
    _progress(text + (" " + what if what else ""))


# -----------------------------------------------------------------------------
# Wave 35, script to scene: a shot list (a camera and a cut per shot), criteria the scene
# must meet (kept in it, tested by every check), the shots read back and drawn as a
# storyboard. build reads both from a scene file: shots: and accept:.

# shot(): how much of the picture the subject fills, by the words of a shot list, and where the
# camera stands, seen from the subject (x right, y back, z up; the subject faces -Y).
_SHOT_FILL = {"wide": 0.3, "full": 0.55, "medium": 0.7, "close": 0.9, "extreme": 1.4}
_SHOT_SIDES = {"front": (0.0, -1.0, 0.12), "back": (0.0, 1.0, 0.12), "left": (-1.0, 0.0, 0.12),
               "right": (1.0, 0.0, 0.12), "three-quarter": (0.62, -0.78, 0.15),
               "three-quarter-left": (-0.62, -0.78, 0.15), "high": (0.0, -0.7, 0.75),
               "low": (0.0, -1.0, -0.25), "above": (0.0, -0.08, 1.0)}
_SHOT_MOVES = ("static", "push", "pull", "orbit", "crane", "handheld", "follow")


def _shot_subject(subject):
    """The objects a shot is of: names (one or a list), objects, None: the subjects frame()
    takes."""
    if subject is None:
        scene = bpy.context.scene
        return _subjects(scene, bpy.context.evaluated_depsgraph_get())
    items = [subject] if isinstance(subject, (str, bpy.types.Object)) else list(subject)
    return [_object_of(item, "subject") for item in items]


def shot(name, start, end, subject=None, framing="medium", side="front", move="static",
         focus=None, transition="cut", lens=50):
    """One shot of a shot list, frames start to end: a camera "Shot <name>" on the side of the
    subject (front back left right three-quarter three-quarter-left high low above) at the
    distance where it fills the picture as framing says (wide full medium close extreme, or a
    share: 0.5), aimed at it, cut to at start; move over the shot: static push pull orbit
    crane handheld follow; focus "auto" or a name: depth of field; transition "fade": through
    black from 6 frames before. Again: replaced. Returns the camera."""
    import numpy as np
    if end < start:
        raise ValueError("shot {:s}: it ends at {:d}, before it starts at {:d}".format(
            name, end, start))
    fill = framing if isinstance(framing, (int, float)) else _SHOT_FILL.get(framing)
    if fill is None or fill <= 0:
        raise ValueError("shot {:s}: framing is one of {:s} or a share of the picture, not "
                         "{!r}".format(name, " ".join(_SHOT_FILL), framing))
    if side not in _SHOT_SIDES:
        raise ValueError("shot {:s}: side is one of {:s}, not {!r}".format(
            name, " ".join(_SHOT_SIDES), side))
    if move not in _SHOT_MOVES:
        raise ValueError("shot {:s}: move is one of {:s}, not {!r}".format(
            name, " ".join(_SHOT_MOVES), move))
    if transition not in ("cut", "fade"):
        raise ValueError("shot {:s}: transition is cut or fade, not {!r}".format(
            name, transition))
    scene = bpy.context.scene
    objects = _shot_subject(subject)
    if not objects:
        raise ValueError("shot {:s}: nothing to film: give subject=".format(name))
    scene.frame_set((start + end) // 2)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = np.array([tuple(ob.matrix_world @ Vector(c)) for ob in
                        (o.evaluated_get(depsgraph) for o in objects) for c in ob.bound_box])
    low, high = corners.min(axis=0), corners.max(axis=0)
    middle = Vector((low + high) / 2)
    radius = max(0.05, float(np.linalg.norm(high - low)) / 2)
    way = Vector(_SHOT_SIDES[side]).normalized()
    # Far enough that a 50 mm lens takes it in at that fill; lens_for() then makes it exact.
    distance = max(radius * 1.2, radius / math.tan(math.atan(18.0 / lens)) / min(fill, 1.0))
    place = middle + way * distance
    floor = float(low[2])
    if place.z < floor + 0.15:
        place.z = floor + 0.15
    cam = camera(tuple(place), tuple(middle), lens=lens, name="Shot " + name)
    lens_for(objects, fill=fill, cam=cam)
    cam["aif_shot"] = {"start": start, "end": end, "framing": str(framing), "side": side,
                       "move": move, "subject": [ob.name for ob in objects]}
    # A marker of the shot's name bound to its camera; again: the old one goes.
    markers = scene.timeline_markers
    for marker in [m for m in markers if m.camera == cam or m.name == cam.name]:
        markers.remove(marker)
    marker = markers.new(cam.name, frame=start)
    marker.camera = cam
    if start <= scene.frame_start:
        scene.camera = cam
    frames = (start, end)
    if move == "push":
        dolly(0.25 * distance, frames=frames, cam=cam)
    elif move == "pull":
        dolly(-0.25 * distance, frames=frames, cam=cam)
    elif move == "orbit":
        orbit(30, frames=frames, cam=cam)
    elif move == "crane":
        crane(0.3 * distance, frames=frames, cam=cam)
    elif move == "handheld":
        handheld(1.0, cam=cam)
    elif move == "follow":
        target = bpy.data.objects.get(cam.name + " Target")
        if target is not None:
            con = target.constraints.get("Follow") or target.constraints.new('COPY_LOCATION')
            con.name = "Follow"
            con.target = objects[0]
    if focus is not None:
        globals()["focus"](cam, target=objects[0] if focus == "auto" else focus,
                           fstop="auto" if focus == "auto" else 2.8)
    if transition == "fade":
        view = scene.view_settings
        for frame, value in ((start - 6, view.exposure), (start, -10.0),
                             (start + 6, view.exposure)):
            if frame >= scene.frame_start:
                keep = view.exposure
                view.exposure = value
                # Through the scene: Blender 4.4 makes no path from the view settings.
                scene.keyframe_insert("view_settings.exposure", frame=frame)
                view.exposure = keep
    return cam


def _shot_frames(spec, fps):
    """Frames of a duration of a shot list: 48, "48 frames", "2 s", "2s", 2.5 (seconds when it
    has a fraction)."""
    if isinstance(spec, bool):
        raise ValueError("a duration is frames or seconds, not {!r}".format(spec))
    if isinstance(spec, int):
        return spec
    if isinstance(spec, float):
        return max(1, round(spec * fps))
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(s|sec|seconds?|f|frames?)?\s*", str(spec))
    if not found:
        raise ValueError("a duration is like 48, \"48 frames\" or \"2 s\", not {!r}".format(spec))
    value, unit = float(found.group(1)), found.group(2) or "f"
    return max(1, round(value * fps)) if unit.startswith("s") else max(1, round(value))


def shot_list(entries):
    """A shot list: [{name, for, subject, framing, from, move, focus, transition}, ...], each
    shot() after the last (for: "2 s" or frames); the scene's range ends with the last.
    Returns [(name, start, end)]."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start, made = scene.frame_start, []
    keys = {"name", "for", "subject", "framing", "from", "move", "focus", "transition", "lens"}
    for number, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("shots[{:d}]: a shot is {{name:, for:, subject:, ...}}, not "
                             "{!r}".format(number, entry))
        wrong = [k for k in entry if k not in keys]
        if wrong:
            raise ValueError("shots[{:d}]: no {:s} in a shot; there are: {:s}".format(
                number, wrong[0], " ".join(sorted(keys))))
        length = _shot_frames(entry.get("for", "2 s"), fps)
        name = str(entry.get("name") or number + 1)
        try:
            shot(name, start, start + length - 1, subject=entry.get("subject"),
                 framing=entry.get("framing", "medium"), side=entry.get("from", "front"),
                 move=entry.get("move", "static"), focus=entry.get("focus"),
                 transition=entry.get("transition", "cut"), lens=entry.get("lens", 50))
        except Exception as exc:
            raise type(exc)("shots[{:d}]: {}".format(number, exc)) from None
        made.append((name, start, start + length - 1))
        start += length
    scene.frame_end = start - 1
    scene.frame_set(scene.frame_start)
    return made


# accept(): the forms of a criterion. WHEN: in shot N, at N, N-M, frames N-M, start, end.
_ACCEPT_WHEN = r"(?:\s+(?P<when>in shot \d+|at \d+|frames? \d+(?:-\d+)?|\d+(?:-\d+)?|start|end))?"
_ACCEPT_FORMS = (
    ("length", r"length (?P<value>\d+(?:\.\d+)?) ?(?P<unit>s|seconds?|frames?)"),
    ("shots", r"shots (?P<value>\d+)"),
    ("no", r"no (?P<code>[A-Za-z][\w-]*)"),
    ("fills", r"(?P<name>.+?) fills (?P<low>\d+(?:\.\d+)?)%(?P<more>\+)?"
     r"(?:-(?P<high>\d+(?:\.\d+)?)%)?" + _ACCEPT_WHEN),
    ("where", r"(?P<name>.+?) (?P<rel>left of|right of|above|below) (?P<other>.+?)" +
     _ACCEPT_WHEN),
    ("state", r"(?P<name>.+?) (?P<what>visible|hidden|moves|still)" + _ACCEPT_WHEN))
_ACCEPT_HELP = ("NAME visible|hidden|moves|still [WHEN]; NAME fills 10%+ or 10-40% [WHEN]; "
                "NAME left of|right of|above|below NAME [WHEN]; length 5 s; shots 3; no E, "
                "no W, no CODE; WHEN: in shot 2, at 24, 1-48, start, end")


def _accept_parse(line):
    """(form, its parts) of a criterion; ValueError with the forms when it is none."""
    text = " ".join(str(line).split())
    for form, pattern in _ACCEPT_FORMS:
        found = re.fullmatch(pattern, text, flags=re.IGNORECASE)
        if found:
            return form, {k: v for k, v in found.groupdict().items() if v is not None}
    raise ValueError("not a criterion: {!r}; the forms: {:s}".format(text, _ACCEPT_HELP))


def accept(*lines, clear=False):
    """Criteria the scene must meet, kept in it (saved with the .blend): every check tests them
    and says each that is not met as E accept, the met ones in one line. Forms: NAME visible
    (hidden, moves, still) [WHEN]; NAME fills 10%+ (or 10-40%) [WHEN]; NAME left of (right of,
    above, below) NAME [WHEN]; length 5 s; shots 3; no E (no W, no a check's code); WHEN: in
    shot 2, at 24, 1-48, start, end. Again: added, a line once; clear=True: none first.
    Returns them all."""
    scene = bpy.context.scene
    have = [] if clear else list(scene.get("aif_accept", []))
    flat = [line for item in lines for line in ([item] if isinstance(item, str) else item)]
    for line in flat:
        _accept_parse(line)
        text = " ".join(str(line).split())
        if text not in have:
            have.append(text)
    scene["aif_accept"] = have
    return have


def _shot_rows(scene):
    """[(number, name, camera, first, last)] of the shots of the scene, as check sees them."""
    rows = []
    for number, (cam, first, last) in enumerate(_qc32_shots(scene), 1):
        marker = next((m for m in scene.timeline_markers if m.camera == cam and
                       first <= m.frame <= last), None)
        name = cam.name[5:] if cam.name.startswith("Shot ") else (marker.name if marker else
                                                                   cam.name)
        rows.append((number, name, cam, first, last))
    return rows


def aif_shots():
    """The shot list of the scene, a line a shot: its number and name, frames and seconds, the
    camera and its lens, what it shows most of (the share of the picture) and how it moves."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rows = _shot_rows(scene)
    if not rows:
        return ["no camera: no shots"]
    lines = []
    now, kept = scene.frame_current, scene.camera
    try:
        for number, name, cam, first, last in rows:
            scene.camera = cam
            places = []
            for frame in (first, (first + last) // 2, last):
                scene.frame_set(frame)
                places.append(cam.evaluated_get(
                    bpy.context.evaluated_depsgraph_get()).matrix_world.copy())
            depsgraph = bpy.context.evaluated_depsgraph_get()
            scene.frame_set((first + last) // 2)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            shares = []
            for ob in _subjects(scene, depsgraph):
                box = _qc35_box(scene, ob, depsgraph)
                if box is not None:
                    shares.append((max(box[1] - box[0], box[3] - box[2]), ob.name))
            shares.sort(reverse=True)
            moved = max((p.translation - places[0].translation).length for p in places)
            turned = max(math.degrees(p.to_quaternion().rotation_difference(
                places[0].to_quaternion()).angle) for p in places)
            how = cam.get("aif_shot", {}).get("move") if cam.get("aif_shot") else None
            how = how or ("moves {:.1f} m".format(moved) if moved > 0.01 else
                          "turns {:.0f}°".format(turned) if turned > 0.5 else "static")
            lens = "{:.0f} mm".format(cam.data.lens) if cam.data.type == 'PERSP' else \
                cam.data.type.lower()
            lines.append("{:d} {:s}  {:d}-{:d} ({:g} s)  {:s} {:s}  {:s}  {:s}".format(
                number, name, first, last, round((last - first + 1) / fps, 2), cam.name, lens,
                ", ".join("{:s} {:.0f} %".format(n, 100 * s) for s, n in shares[:2]) or
                "nothing in view", how))
    finally:
        scene.camera = kept
        scene.frame_set(now)
    return lines


def aif_storyboard(path, width=240, columns=4):
    """One fast picture of each shot, its middle frame, in one picture, shot after shot; and
    a line a shot to read it by. Returns ([width, height], lines)."""
    import tempfile
    scene = bpy.context.scene
    rows = _shot_rows(scene)
    if not rows:
        raise ValueError("storyboard: no camera, no shots")
    render = scene.render
    frames = [(first + last) // 2 for _n, _name, _cam, first, last in rows]
    changes = [(render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory:
        with _changed(changes + _fast_settings(scene)):
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:04d}.png".format(frame)))
        size = aif_sheet(directory, path, len(frames), min(columns, len(frames)), width,
                         frames=frames)
    lines = ["{:d} {:s}  {:d}-{:d}, frame {:d} shown".format(number, name, first, last, frame)
             for (number, name, _cam, first, last), frame in zip(rows, frames)]
    return size, lines


def aif_shot_frames(directory):
    """The first, middle and last frame of each shot that are rendered in directory, shot
    after shot: for sheet --shots."""
    scene = bpy.context.scene
    have = {int(_FRAME_FILE.fullmatch(name).group(1)) for name in _frames_of_scene(directory)}
    picks = []
    for _n, _name, _cam, first, last in _shot_rows(scene):
        for frame in (first, (first + last) // 2, last):
            if frame in have and frame not in picks:
                picks.append(frame)
    return picks


# -----------------------------------------------------------------------------
# Wave 36, simulations and Geometry Nodes: grass and hair, soft bodies, breaking into
# pieces, a bake in the background (simulate --detach), node trees read back as text,
# Geometry Nodes from text, copies along a curve.

def _node_words(node, tree, owner):
    """The shortest word nodes() reads back as this node's type in this tree."""
    idname = node.bl_idname
    if idname in ("NodeGroupInput",):
        return "Input"
    try:
        if _node_type(tree, owner, "Output", 0) == idname:
            return "Output"
    except (KeyError, ValueError):
        pass
    words = [key for key, value in _NODE_ALIASES.items() if value == idname]
    words = [_NODE_SHOWN.get(word, word.capitalize()) for word in words]
    for prefix in _NODE_PREFIXES:
        rest = idname[len(prefix):]
        if idname.startswith(prefix) and rest[:1].isupper():
            words.append(rest)
            for sub in ("Tex", "Bsdf"):
                if prefix == "ShaderNode" and rest.startswith(sub) and \
                        rest[len(sub):len(sub) + 1].isupper():
                    words.append(rest[len(sub):])
            break
    for word in sorted(set(words), key=len):
        try:
            if _node_type(tree, owner, word, 0) == idname:
                return word
        except ValueError:
            continue
    return idname


# How nodes_text() writes the aliases of nodes().
_NODE_SHOWN = {"colorramp": "ColorRamp", "texcoord": "TexCoord", "groupinput": "GroupInput",
               "groupoutput": "GroupOutput"}


def _node_name(name, taken):
    """A Python name for a node name: words joined by _, unique."""
    word = re.sub(r"\W+", "_", name).strip("_") or "node"
    if word[0].isdigit():
        word = "n_" + word
    if word in ("True", "False", "None") or word in taken:
        base, number = word, 2
        while "{:s}_{:d}".format(base, number) in taken:
            number += 1
        word = "{:s}_{:d}".format(base, number)
    taken.add(word)
    return word


def _node_literal(socket_type, value):
    """A value as nodes() reads it, or None when it can not be written."""
    def num(x):
        x = round(float(x), 4)
        return int(x) if x == int(x) and abs(x) < 1e9 else x
    if isinstance(value, bool):
        return repr(value)
    if isinstance(value, (int, float)):
        return repr(num(value))
    if isinstance(value, str):
        return repr(value)
    if socket_type == 'RGBA':
        rgb = [float(c) for c in value[:3]]
        if not all(0.0 <= c <= 1.0 for c in rgb):
            return None

        def srgb(c):
            return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        shown = [num(srgb(c)) for c in rgb]
        if len(value) > 3 and abs(value[3] - 1.0) > 1e-4:
            shown.append(num(value[3]))
        return repr(tuple(shown))
    try:
        items = [float(c) for c in value]
    except TypeError:
        return None
    return repr(tuple(num(c) for c in items))


def _node_settings(node):
    """{name: value} of the settings of a node nodes() can set by a keyword."""
    common = set(bpy.types.Node.bl_rna.properties.keys())
    found = {}
    for prop in node.bl_rna.properties:
        key = prop.identifier
        if key in common or prop.is_readonly or key in _NODE_SPECIAL:
            continue
        if prop.type in ('ENUM', 'BOOLEAN', 'INT', 'FLOAT', 'STRING') and \
                getattr(prop, "array_length", 0) == 0 and not getattr(prop, "is_enum_flag", False):
            found[key] = getattr(node, key)
        elif prop.type == 'POINTER' and key in ("node_tree", "image", "object", "material"):
            value = getattr(node, key)
            if value is not None:
                found[key] = bpy.path.abspath(value.filepath) if key == "image" and \
                    getattr(value, "filepath", "") else value.name
    return found


def _node_target_tree(target):
    """(tree, owner) of what nodes_text() reads: an object's first Geometry Nodes modifier, else
    its material; a material, world, light or node group, or the name of one."""
    if isinstance(target, str):
        found = bpy.data.node_groups.get(target) or bpy.data.materials.get(target) or \
            bpy.data.objects.get(target) or bpy.data.worlds.get(target)
        if found is None:
            raise ValueError("nodes_text: no node group, material or object {!r}".format(target))
        target = found
    if isinstance(target, bpy.types.Object):
        mod = next((m for m in target.modifiers if m.type == 'NODES' and m.node_group), None)
        if mod is not None:
            return mod.node_group, "group"
        if target.active_material is None:
            raise ValueError("nodes_text: {:s} has no Geometry Nodes and no material".format(
                target.name))
        target = target.active_material
    if isinstance(target, (bpy.types.Material, bpy.types.World, bpy.types.Light)):
        if target.node_tree is None:
            raise ValueError("nodes_text: {:s} has no nodes".format(target.name))
        return target.node_tree, ("material" if isinstance(target, bpy.types.Material) else
                                  "world" if isinstance(target, bpy.types.World) else "light")
    if isinstance(target, bpy.types.NodeTree):
        return target, "group"
    raise TypeError("nodes_text: {!r} is no object, material, world or node group".format(target))


def nodes_text(target):
    """A node tree as the text nodes() builds it again, a node a line, each after those it
    takes: only settings and values that differ from a new node's, links by name. target: an
    object (its Geometry Nodes, else its material), a material, world, light or node group,
    or its name. Returns the text."""
    tree, owner = _node_target_tree(target)
    nodes_ = [n for n in tree.nodes if n.bl_idname not in ("NodeFrame",)]
    # Each after the nodes it takes, in the order of the tree otherwise.
    placed, order = set(), []
    while len(order) < len(nodes_):
        ready = [n for n in nodes_ if n.name not in placed and all(
            link.from_node.name in placed or link.from_node.bl_idname == "NodeFrame"
            for socket in n.inputs for link in socket.links)]
        if not ready:
            # A loop (a repeat zone): the rest in the order of the tree.
            ready = [n for n in nodes_ if n.name not in placed]
        node = min(ready, key=lambda n: (n.location.x, -n.location.y))
        placed.add(node.name)
        order.append(node)
    taken, names = set(), {}
    for node in order:
        names[node.name] = _node_name(node.name, taken)
    lines = []
    for node in order:
        word = _node_words(node, tree, owner)
        settings = _node_settings(node)
        # A new node of the type, with the same settings, says what is a default.
        fresh = tree.nodes.new(node.bl_idname)
        try:
            for key, value in settings.items():
                with contextlib.suppress(Exception):
                    if key in ("image", "object", "material"):
                        continue
                    if key == "node_tree":
                        fresh.node_tree = bpy.data.node_groups.get(value)
                    else:
                        setattr(fresh, key, value)
            defaults = _node_settings(fresh)
            parts = []
            for key, value in settings.items():
                if defaults.get(key) == value and key not in ("node_tree", "image"):
                    continue
                if isinstance(value, str) and node.bl_rna.properties[key].type == 'ENUM':
                    value = value.lower()
                parts.append("{:s}={!r}".format(key, value))
            if getattr(node, "image", None) is not None and \
                    node.image.colorspace_settings.name in ("Non-Color", "Raw"):
                parts.append("data=True")
            if node.bl_idname in ("ShaderNodeValToRGB", "CompositorNodeValToRGB"):
                elements = node.color_ramp.elements
                parts.append("stops=[{:s}]".format(", ".join(
                    "({!r}, {:s})".format(round(e.position, 4), _node_literal(
                        'RGBA', e.color) or "0") for e in elements)))
            fresh_inputs = [s for s in fresh.inputs if s.enabled]
            mine = [s for s in node.inputs if s.enabled]
            seen = {}
            for socket in mine:
                seen[socket.name] = seen.get(socket.name, 0) + 1
            for index, socket in enumerate(mine):
                key = socket.name.replace(" ", "_")
                if seen[socket.name] > 1 or not key.isidentifier():
                    key = socket.identifier if socket.identifier.isidentifier() else None
                if key is None:
                    continue
                if socket.is_linked:
                    refs = []
                    for link in socket.links:
                        source = link.from_node
                        if source.bl_idname == "NodeFrame" or source.name not in names:
                            continue
                        outputs = [s for s in source.outputs if s.enabled]
                        ref = names[source.name]
                        if outputs and link.from_socket != outputs[0]:
                            label = link.from_socket.name.replace(" ", "_")
                            if label.isidentifier() and sum(
                                    1 for s in outputs if s.name == link.from_socket.name) == 1:
                                ref += "." + label
                            else:
                                ref += "[{:d}]".format(outputs.index(link.from_socket))
                        refs.append(ref)
                    if refs:
                        parts.append("{:s}={:s}".format(key, refs[0] if len(refs) == 1 else
                                                        "[" + ", ".join(refs) + "]"))
                    continue
                if not hasattr(socket, "default_value"):
                    continue
                value = socket.default_value
                if isinstance(value, bpy.types.ID) or value is None:
                    if value is not None:
                        parts.append("{:s}={!r}".format(key, value.name))
                    continue
                other = fresh_inputs[index] if index < len(fresh_inputs) else None
                old = getattr(other, "default_value", None) if other is not None else None
                try:
                    same = old is not None and (
                        value == old if isinstance(value, (int, float, str, bool)) else
                        all(abs(a - b) < 1e-5 for a, b in zip(value, old)))
                except TypeError:
                    same = False
                if same:
                    continue
                text = _node_literal(socket.type, value)
                if text is not None:
                    parts.append("{:s}={:s}".format(key, text))
        finally:
            tree.nodes.remove(fresh)
        lines.append("{:s} = {:s}({:s})".format(names[node.name], word, ", ".join(parts)))
    return "\n".join(lines)


def _geo_sockets(group):
    """A Geometry input and output on the node group, as a modifier's tree needs them."""
    have = [(item.in_out, item.socket_type) for item in group.interface.items_tree
            if getattr(item, "item_type", "SOCKET") == 'SOCKET']
    for side in ('INPUT', 'OUTPUT'):
        if (side, 'NodeSocketGeometry') not in have:
            group.interface.new_socket("Geometry", in_out=side, socket_type='NodeSocketGeometry')


def geonodes(ob, text, name="Nodes"):
    """A Geometry Nodes modifier name on ob, its tree from text as nodes() reads it: Input() is
    ob as it is (its Geometry), Output(...) what it becomes; an object, collection or material
    input takes a name. A line each: i = Input(); p = DistributePointsOnFaces(i, Density=50);
    o = ObjectInfo(Object="Rock"); c = InstanceOnPoints(p, Instance=o.Geometry);
    j = JoinGeometry(Geometry=[i, c]); Output(j). Again: rebuilt. Returns {name: node}."""
    ob = _object_of(ob)
    mod = ob.modifiers.get(name)
    if mod is not None and mod.type != 'NODES':
        raise ValueError("geonodes: {:s} has a modifier {:s} that is a {:s}: another name".format(
            ob.name, name, mod.type))
    if mod is None:
        mod = ob.modifiers.new(name, 'NODES')
    group = mod.node_group
    if group is None or group.users > 1:
        group = bpy.data.node_groups.new("{:s} {:s}".format(ob.name, name), 'GeometryNodeTree')
        mod.node_group = group
    _geo_sockets(group)
    made = nodes(group, text)
    bpy.context.view_layer.update()
    return made


def _geo_set(node, key, value):
    """A setting of a node that is a property in one Blender and a menu input in another:
    resample mode, align axis."""
    if key in node.bl_rna.properties:
        setattr(node, key, value)
        return
    label = key.replace("_", " ").title()
    socket = node.inputs.get(label)
    if socket is None:
        raise ValueError("{:s} has no setting {:s}".format(node.bl_idname, key))
    items = [value, value.title(), value.replace("_", " ").title()]
    for item in items:
        try:
            socket.default_value = item
            return
        except (TypeError, ValueError):
            continue
    raise ValueError("{:s}.{:s} takes none of {!r}".format(node.bl_idname, label, items))


def _geo_group(ob, name):
    """(modifier, its empty node tree with Geometry in and out) of a new Geometry Nodes
    modifier name on ob; again: emptied."""
    mod = ob.modifiers.get(name)
    if mod is None or mod.type != 'NODES':
        if mod is not None:
            ob.modifiers.remove(mod)
        mod = ob.modifiers.new(name, 'NODES')
    group = mod.node_group
    if group is None or group.users > 1:
        group = bpy.data.node_groups.new("{:s} {:s}".format(ob.name, name), 'GeometryNodeTree')
        mod.node_group = group
    group.nodes.clear()
    _geo_sockets(group)
    return mod, group


def along(ob, path, count=None, spacing=None, align=True, base=False, name=None):
    """Copies of ob along the curve path, by Geometry Nodes: count of them from end to end, or
    one each spacing meters (neither: one a meter); align: each turned about Z to run with the
    curve, up stays up. ob keeps its shape, size and turn; its origin goes on the curve, with
    base its bottom (posts on a path on the ground). ob is hidden, change it and they change;
    so is a path without thickness. Returns the object that holds them, name (default "<ob> along <path>")."""
    ob, path = _object_of(ob), _object_of(path, "path")
    if path.type != 'CURVE':
        raise ValueError("along: {:s} is a {:s}, not a curve: curve(name, points)".format(
            path.name, path.type))
    if count is not None and spacing is not None:
        raise ValueError("along: count or spacing, not both")
    if count is not None and (isinstance(count, bool) or int(count) < 1):
        raise ValueError("along: count is 1 or more, not {!r}".format(count))
    if spacing is not None and spacing <= 0:
        raise ValueError("along: spacing is over 0 meters, not {!r}".format(spacing))
    name = name or "{:s} along {:s}".format(ob.name, path.name)
    holder = bpy.data.objects.get(name)
    if holder is None:
        holder = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(holder)
    holder.matrix_world = Matrix.Identity(4)
    _mod, group = _geo_group(holder, "Along")
    new = group.nodes.new
    link = group.links.new
    out = new("NodeGroupOutput")
    curve = new("GeometryNodeObjectInfo")
    _geo_set(curve, "transform_space", "RELATIVE")
    curve.inputs["Object"].default_value = path
    points = new("GeometryNodeCurveToPoints")
    if count is not None:
        _geo_set(points, "mode", "COUNT")
        points.inputs["Count"].default_value = int(count)
    else:
        _geo_set(points, "mode", "LENGTH")
        points.inputs["Length"].default_value = float(spacing or 1.0)
    link(curve.outputs["Geometry"], points.inputs["Curve"])
    source = new("GeometryNodeObjectInfo")
    _geo_set(source, "transform_space", "RELATIVE")
    source.inputs["Object"].default_value = ob
    # Its world shape, moved back to the origin: its place does not count, its turn does.
    back = new("ShaderNodeVectorMath")
    back.operation = 'SCALE'
    link(source.outputs["Location"], back.inputs[0])
    back.inputs["Scale"].default_value = -1.0
    lift = 0.0
    if base:
        # Blender 4.2 has the scale just set not yet in matrix_world.
        bpy.context.view_layer.update()
        lift = ob.matrix_world.translation.z - min((ob.matrix_world @ Vector(c)).z
                                                   for c in ob.bound_box)
    up = new("ShaderNodeVectorMath")
    up.operation = 'ADD'
    link(back.outputs["Vector"], up.inputs[0])
    up.inputs[1].default_value = (0.0, 0.0, lift)
    shape = new("GeometryNodeTransform")
    link(source.outputs["Geometry"], shape.inputs["Geometry"])
    link(up.outputs["Vector"], shape.inputs["Translation"])
    put = new("GeometryNodeInstanceOnPoints")
    link(points.outputs["Points"], put.inputs["Points"])
    link(shape.outputs["Geometry"], put.inputs["Instance"])
    if align:
        turn = new("FunctionNodeAlignRotationToVector") if hasattr(
            bpy.types, "FunctionNodeAlignRotationToVector") else \
            new("FunctionNodeAlignEulerToVector")
        _geo_set(turn, "axis", "X")
        _geo_set(turn, "pivot_axis", "Z")
        link(points.outputs["Tangent"], turn.inputs["Vector"])
        link(turn.outputs[0], put.inputs["Rotation"])
    # Real faces: check, measure and inspect see the copies, with the materials of ob.
    real = new("GeometryNodeRealizeInstances")
    link(put.outputs["Instances"], real.inputs[0])
    link(real.outputs[0], out.inputs[0])
    holder.data.materials.clear()
    for mat in getattr(ob.data, "materials", ()):
        holder.data.materials.append(mat)
    for index, node in enumerate(group.nodes):
        node.location = (200.0 * index, 0.0)
    ob.hide_render = True
    ob.hide_set(True)
    data = path.data
    if not (data.bevel_depth or data.extrude or data.bevel_object):
        # A line without thickness is a guide: it renders nothing, check need not judge it.
        path.hide_render = True
    bpy.context.view_layer.update()
    return holder


# grass(): a blade of grass, z up, bent a little toward +Y; rows (height, half width, lean).
_BLADE = ((0.0, 0.5, 0.0), (0.35, 0.45, 0.06), (0.7, 0.3, 0.2), (1.0, 0.0, 0.42))


def _grass_blade(name, height, width, mat):
    """The mesh object of one blade, hidden: grass() puts copies of it on the surface."""
    import bmesh
    blade = bpy.data.objects.get(name)
    mesh = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    if blade is None:
        blade = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(blade)
    made = bmesh.new()
    rows = []
    for z, half, lean in _BLADE:
        if half > 0:
            rows.append((made.verts.new((-half * width, lean * height, z * height)),
                         made.verts.new((half * width, lean * height, z * height))))
        else:
            rows.append((made.verts.new((0.0, lean * height, z * height)),))
    for low, high in zip(rows, rows[1:]):
        made.faces.new(low + tuple(reversed(high)) if len(high) == 2 else low + high)
    made.to_mesh(mesh)
    made.free()
    mesh.materials.clear()
    mesh.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    blade.hide_render = True
    blade.hide_set(True)
    blade.location = (0.0, 0.0, -1e4)
    return blade


def grass(ob, height=0.15, density=300, color="#4d7a2b", seed=0, name="Grass"):
    """Grass on the faces of ob that face up: density blades a square meter, height meters
    tall (each 0.6 to 1.2 of it), turned and leaning at random, darker at the root, by
    Geometry Nodes (a modifier name; the blade "<ob> Blade" is hidden). More than 200000
    blades: fewer, it says so. Again: replaced. Returns the number of blades."""
    import numpy as np
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("grass: {:s} is a {:s}, grass grows on a mesh".format(ob.name, ob.type))
    if height <= 0 or density <= 0:
        raise ValueError("grass: height and density over 0, not {!r} and {!r}".format(
            height, density))
    mesh = ob.data
    matrix = ob.matrix_world
    up = 0.0
    for polygon in mesh.polygons:
        normal = (matrix.to_3x3().inverted().transposed() @ polygon.normal).normalized()
        if normal.z > 0.5:
            corners = [matrix @ mesh.vertices[i].co for i in polygon.vertices]
            area = 0.0
            for i in range(1, len(corners) - 1):
                area += (corners[i] - corners[0]).cross(corners[i + 1] - corners[0]).length / 2
            up += area
    if up <= 0:
        raise ValueError("grass: {:s} has no face that faces up".format(ob.name))
    count = int(up * density)
    if count > 200000:
        density = 200000.0 / up
        print("grass: {:d} blades would be too many, {:.0f} a square meter: 200000".format(
            count, density))
        count = 200000
    mat = bpy.data.materials.get(ob.name + " Grass") or bpy.data.materials.new(ob.name + " Grass")
    root = tuple(0.35 * c for c in col(color))
    tip = tuple(min(1.0, 1.15 * c + 0.03) for c in col(color))
    nodes(mat, '''
coords = Coords()
along = SeparateXYZ(coords.Generated)
shade = ColorRamp(along.Z, stops=[(0, {root!r}), (1, {tip!r})])
random = ObjectInfo()
some = Math(random.Random, 0.25, operation="multiply")
tint = Mix(data_type="RGBA", Factor=some, A=shade, B={dry!r})
bsdf = Principled(Base_Color=tint, Roughness=0.6)
Output(bsdf)
'''.format(root=_srgb_tuple(root), tip=_srgb_tuple(tip), dry=_srgb_tuple(
        tuple(min(1.0, c * 1.3 + 0.05) for c in col("#a7a04a")))))
    blade = _grass_blade(ob.name + " Blade", float(height), 0.012 * (height / 0.15) ** 0.5, mat)
    geonodes(ob, '''
i = Input()
normal = InputNormal()
facing = SeparateXYZ(normal)
up = Compare(facing.Z, 0.5, operation="greater_than")
points = DistributePointsOnFaces(i, Selection=up, Density={density!r}, Seed={seed!r})
turn = RandomValue(data_type="FLOAT_VECTOR", Min=(-0.3, -0.3, 0), Max=(0.3, 0.3, 6.2832),
                   Seed={seed!r})
size = RandomValue(data_type="FLOAT", Min=0.6, Max=1.2, Seed={seed2!r})
blade = ObjectInfo(Object={blade!r})
blades = InstanceOnPoints(points, Instance=blade.Geometry, Rotation=turn, Scale=size)
both = JoinGeometry(Geometry=[i, blades])
Output(both)
'''.format(density=float(density), seed=int(seed), seed2=int(seed) + 1, blade=blade.name),
        name=name)
    return count


def _srgb_tuple(linear):
    """(r, g, b) sRGB of a linear color, for the text of nodes()."""
    def one(c):
        c = max(0.0, min(1.0, c))
        return round(c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055, 4)
    return tuple(one(c) for c in linear[:3])


def hair(ob, length=0.1, count=2000, color="#3b2a1e", above=None, group=None, curl=0.0,
         clump=0.0, thickness=0.002, seed=0):
    """Hair or fur on ob: count strands length meters long out of its surface (each with 8
    children around it), color; only where z is above (meters, world) or the vertex group
    group weighs; curl 0 to 1 twists them, clump 0 to 1 draws them into tufts; thickness at the
    root in meters. Cycles and EEVEE. Again: replaced. Returns the particle settings."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("hair: {:s} is a {:s}, hair grows on a mesh".format(ob.name, ob.type))
    if length <= 0 or count < 1:
        raise ValueError("hair: length over 0 and count 1 or more, not {!r} and {!r}".format(
            length, count))
    name = ob.name + " Hair"
    for mod in [m for m in ob.modifiers if m.type == 'PARTICLE_SYSTEM' and m.name == name]:
        ob.modifiers.remove(mod)
    if above is not None:
        weights = ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
        matrix = ob.matrix_world
        inside = [v.index for v in ob.data.vertices if (matrix @ v.co).z >= above]
        if not inside:
            raise ValueError("hair: no point of {:s} is above {!r}: it reaches {:.2f}".format(
                ob.name, above, max((matrix @ v.co).z for v in ob.data.vertices)))
        weights.remove([v.index for v in ob.data.vertices])
        weights.add(inside, 1.0, 'REPLACE')
        group = name
    elif group is not None and group not in ob.vertex_groups:
        raise ValueError("hair: no vertex group {!r} on {:s}, there are: {:s}".format(
            group, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nodes(mat, "Output(Principled(Base_Color={!r}, Roughness=0.45))".format(
        _srgb_tuple(col(color))))
    if mat.name not in [m.name for m in ob.data.materials if m is not None]:
        ob.data.materials.append(mat)
    mod = ob.modifiers.new(name, 'PARTICLE_SYSTEM')
    system = mod.particle_system
    system.seed = int(seed)
    settings = system.settings
    settings.name = name
    settings.type = 'HAIR'
    settings.count = int(count)
    settings.hair_length = float(length)
    settings.emit_from = 'FACE'
    settings.use_emit_random = True
    settings.child_type = 'INTERPOLATED'
    settings.child_percent = 4
    settings.rendered_child_count = 8
    settings.clump_factor = float(clump)
    if curl > 0:
        settings.kink = 'CURL'
        settings.kink_amplitude = 0.3 * length * float(curl)
        settings.kink_frequency = 2.0 + 4.0 * float(curl)
    settings.material_slot = mat.name
    settings.display_step = 3
    settings.render_step = 4
    settings.root_radius = 1.0
    settings.tip_radius = 0.1
    settings.radius_scale = float(thickness) / 2
    settings.use_close_tip = True
    if group is not None:
        system.vertex_group_density = group
    ob.show_instancer_for_render = True
    bpy.context.view_layer.update()
    return settings


def soft(ob, stiffness=0.5, mass=1.0, damping=0.5, pin=None, quality=1.0):
    """ob is soft: it falls, wobbles and squashes against colliders (collider()), springing
    back: stiffness 0 (jelly) to 1 (rubber); damping 0 to 1 calms it; pin: a vertex group whose
    vertices hold their place (weights: how firmly). quality over 1: finer steps, slower.
    Again: the settings change. Returns the Softbody modifier."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("soft: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if not 0 <= stiffness <= 1 or not 0 <= damping <= 1 or mass <= 0:
        raise ValueError("soft: stiffness and damping 0 to 1, mass over 0, not {!r}, {!r}, "
                         "{!r}".format(stiffness, damping, mass))
    if pin is not None and pin not in ob.vertex_groups:
        raise ValueError("soft: no vertex group {!r} on {:s} to pin, there are: {:s}".format(
            pin, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
    mod = next((m for m in ob.modifiers if m.type == 'SOFT_BODY'), None) or \
        ob.modifiers.new("Softbody", 'SOFT_BODY')
    body = ob.soft_body
    body.mass = float(mass)
    body.friction = 0.2 + 2.0 * float(damping)
    body.use_goal = pin is not None
    if pin is not None:
        body.vertex_group_goal = pin
        body.goal_min, body.goal_max = 0.0, 1.0
        body.goal_default = 1.0
        body.goal_spring = 0.9
        body.goal_friction = 5.0
    body.use_edges = True
    body.pull = body.push = 0.3 + 0.69 * float(stiffness)
    body.bend = 0.2 + 9.0 * float(stiffness)
    body.damping = 5.0 + 45.0 * float(damping)
    body.use_stiff_quads = True
    body.shear = 0.5 + 0.5 * float(stiffness)
    body.use_self_collision = False
    body.step_min = max(1, int(10 * quality))
    body.step_max = max(body.step_min, int(300 * quality))
    scene = bpy.context.scene
    mod.point_cache.frame_start = scene.frame_start
    mod.point_cache.frame_end = scene.frame_end
    for other in scene.objects:
        if any(m.type == 'COLLISION' for m in other.modifiers):
            other.collision.thickness_outer = max(other.collision.thickness_outer, 0.05)
    return mod


def _shatter_seeds(ob, pieces, seed):
    """pieces points inside the mesh of ob (object space): random in its box, kept when the
    nearest surface faces away from them."""
    import random as _random
    from mathutils import Vector
    rng = _random.Random(seed)
    low = Vector(tuple(min(c[i] for c in ob.bound_box) for i in range(3)))
    high = Vector(tuple(max(c[i] for c in ob.bound_box) for i in range(3)))
    found = []
    for _ in range(pieces * 60):
        point = Vector(tuple(low[i] + rng.random() * (high[i] - low[i]) for i in range(3)))
        hit, place, normal, _index = ob.closest_point_on_mesh(point)
        if hit and (place - point).dot(normal) > 0:
            found.append(point)
            if len(found) == pieces:
                break
    while len(found) < pieces:
        found.append(Vector(tuple(low[i] + rng.random() * (high[i] - low[i]) for i in range(3))))
    return found


def shatter(ob, pieces=12, seed=0, when=None, glue=None, mass=1.0, physics=True):
    """Break ob into pieces (Voronoi cells around random points inside it, each closed) that
    fall as rigid bodies (physics) of mass shared by size: at once, or when (a frame) they hold
    in place till then; glue: they stick together till a hit stronger than glue breaks them
    (rigid body constraints, 1 to 100). ob is hidden. Again: the old pieces go. Returns the
    pieces."""
    import bmesh
    from mathutils import Matrix
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("shatter: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if isinstance(pieces, bool) or not 2 <= int(pieces) <= 200:
        raise ValueError("shatter: pieces 2 to 200, not {!r}".format(pieces))
    scene = bpy.context.scene
    for old in [o for o in bpy.data.objects if o.get("aif_piece_of") == ob.name]:
        bpy.data.objects.remove(old, do_unlink=True)
    for old in [o for o in bpy.data.objects if o.get("aif_glue_of") == ob.name]:
        bpy.data.objects.remove(old, do_unlink=True)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = ob.evaluated_get(depsgraph)
    source = evaluated.to_mesh()
    seeds = _shatter_seeds(ob, int(pieces), seed)
    cells, faces_of = [], []
    try:
        for i, here in enumerate(seeds):
            made = bmesh.new()
            made.from_mesh(source)
            touching = []
            for j, there in enumerate(seeds):
                if i == j or (there - here).length < 1e-6:
                    continue
                normal = (there - here).normalized()
                middle = (here + there) / 2
                if all((v.co - middle).dot(normal) <= 1e-6 for v in made.verts):
                    continue
                cut = bmesh.ops.bisect_plane(made, geom=made.verts[:] + made.edges[:] +
                                             made.faces[:], dist=1e-6, plane_co=middle,
                                             plane_no=normal, clear_outer=True)
                edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
                if edges:
                    bmesh.ops.holes_fill(made, edges=edges, sides=0)
                    touching.append(j)
                if not made.verts:
                    break
            if len(made.faces) >= 4:
                cells.append((i, made))
                faces_of.append(touching)
            else:
                made.free()
    finally:
        evaluated.to_mesh_clear()
    total = sum(abs(made.calc_volume()) for _i, made in cells) or 1.0
    collection = ob.users_collection[0] if ob.users_collection else scene.collection
    made_pieces, index_of = [], {}
    for number, (i, made) in enumerate(cells):
        center = sum((v.co for v in made.verts), Vector()) / len(made.verts)
        bmesh.ops.translate(made, verts=made.verts, vec=-center)
        bmesh.ops.recalc_face_normals(made, faces=made.faces)
        name = "{:s} Piece {:d}".format(ob.name, number + 1)
        mesh = bpy.data.meshes.new(name)
        volume = abs(made.calc_volume())
        made.to_mesh(mesh)
        made.free()
        for mat in ob.data.materials:
            mesh.materials.append(mat)
        piece = bpy.data.objects.new(name, mesh)
        collection.objects.link(piece)
        piece.matrix_world = ob.matrix_world @ Matrix.Translation(center)
        piece["aif_piece_of"] = ob.name
        made_pieces.append(piece)
        index_of[i] = piece
        if physics:
            rigid(piece, "ACTIVE", mass=max(1e-3, float(mass) * volume / total),
                  shape="CONVEX_HULL", friction=0.6, bounce=0.1)
            piece.rigid_body.collision_margin = 0.001
            if when is not None:
                piece.rigid_body.kinematic = True
                piece.rigid_body.keyframe_insert("kinematic", frame=int(when) - 1)
                piece.rigid_body.kinematic = False
                piece.rigid_body.keyframe_insert("kinematic", frame=int(when))
    if physics and glue is not None:
        for (i, _made), touching in zip(cells, faces_of):
            for j in touching:
                if j < i or j not in index_of:
                    continue
                one, two = index_of[i], index_of[j]
                joint = bpy.data.objects.new("{:s} Glue {:s}-{:s}".format(
                    ob.name, one.name.split()[-1], two.name.split()[-1]), None)
                collection.objects.link(joint)
                joint.location = (one.matrix_world.translation + two.matrix_world.translation) / 2
                joint["aif_glue_of"] = ob.name
                op("rigidbody.constraint_add", joint, type='FIXED')
                constraint = joint.rigid_body_constraint
                constraint.object1, constraint.object2 = one, two
                constraint.use_breaking = True
                constraint.breaking_threshold = float(glue)
                joint.hide_render = True
    if physics and ob.rigid_body is not None:
        op("rigidbody.object_remove", ob)
    ob.hide_render = True
    ob.hide_set(True)
    return made_pieces


# simulate --detach: the scene saved for a second Blender, and its fingerprint, to know at
# simulate --apply whether it changed meanwhile.
def aif_sim_print():
    """A fingerprint of the scene for a bake: its first frame as it renders and the settings of
    every simulation."""
    import hashlib
    scene = bpy.context.scene
    now = scene.frame_current
    try:
        shown = _frame_print(scene, scene.frame_start)
    finally:
        scene.frame_set(now)
    parts = [shown, scene.frame_start, scene.frame_end]
    world = scene.rigidbody_world
    if world is not None:
        parts.append(_rna_values(world, 0))
    for ob in sorted(scene.objects, key=lambda o: o.name):
        if ob.rigid_body is not None:
            parts.append((ob.name, _rna_values(ob.rigid_body, 0)))
        for mod in ob.modifiers:
            for key in ("settings", "collision_settings"):
                if hasattr(mod, key) and getattr(mod, key) is not None:
                    parts.append((ob.name, mod.name, _rna_values(getattr(mod, key), 0)))
        if ob.soft_body is not None and any(m.type == 'SOFT_BODY' for m in ob.modifiers):
            parts.append((ob.name, _rna_values(ob.soft_body, 0)))
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()


def aif_sim_detach(blend):
    """The scene saved to blend for simulate --detach; {print, sims, frames}."""
    scene = bpy.context.scene
    caches = _phys_caches(scene)
    if not caches:
        raise ValueError("nothing to bake: no rigid body, cloth, soft body or particles in the "
                         "scene")
    fingerprint = aif_sim_print()
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    return {"print": fingerprint, "sims": len(caches),
            "frames": [scene.frame_start, scene.frame_end]}


# -----------------------------------------------------------------------------
# build_scene(): a scene from a description, as `build FILE` reads it from YAML or JSON. Every part
# is a call of a helper above, in a fixed order; build returns those calls as code.
_BUILD_ORDER = ("frames", "fps", "render", "world", "hdri", "sky", "materials", "objects",
                "camera", "steps", "shots", "frame", "post", "bake", "accept")
# Helpers that make an object: an entry of objects names one with its first argument.
_BUILD_MAKERS = ("add", "text", "lathe", "tube", "curve", "extrude", "mesh", "load", "light")
_BUILD_MATERIALS = ("pbr", "flat", "toon", "gradient")
# Parameters that never name an object, though their value is a string.
_BUILD_PLAIN = {"name", "mat", "path", "kind", "style", "preset", "body", "shape", "interp",
                "mode", "axis", "engine", "frames"}


def _build_helper(name):
    import inspect
    helper = globals().get(name)
    if name.startswith("_") or name.startswith("aif_") or not inspect.isfunction(helper) or \
            name == "build_scene":
        raise ValueError("no helper {:s}".format(name))
    return helper


def _build_variable(name):
    """A Python name for an object of that name that hides no helper: "Box 1" -> box_1."""
    text = re.sub(r"\W+", "_", name.lower()).strip("_") or "ob"
    if text[0].isdigit():
        text = "ob_" + text
    return text + "_ob" if text in globals() or text in {"bpy", "math", "random", "result"} \
        else text


class _Builder:
    def __init__(self):
        self.lines = []
        self.objects = {}      # name: (object, variable)

    def text(self, value):
        """value as code: built objects by their variable."""
        if isinstance(value, bpy.types.Object):
            for ob, variable in self.objects.values():
                if ob == value:
                    return variable
            return "bpy.data.objects[{!r}]".format(value.name)
        if isinstance(value, (list, tuple)):
            return "[" + ", ".join(self.text(v) for v in value) + "]"
        if isinstance(value, dict):
            return "{" + ", ".join("{!r}: {:s}".format(k, self.text(v))
                                   for k, v in value.items()) + "}"
        return repr(value)

    def objectify(self, value, param):
        """Names of built objects in the value become the objects, except where a name is meant."""
        if param in _BUILD_PLAIN:
            return value
        if isinstance(value, str) and value in self.objects:
            return self.objects[value][0]
        if isinstance(value, list):
            return [self.objectify(v, param) for v in value]
        return value

    def call(self, where, name, args=(), kwargs=None, keep=False):
        """Call the helper, write the line; keep: a new object gets a variable."""
        import inspect
        kwargs = dict(kwargs or {})
        helper = _build_helper(name)
        params = inspect.signature(helper).parameters
        args = [self.objectify(a, p) for a, p in zip(args, list(params))]
        kwargs = {k: self.objectify(v, k) for k, v in kwargs.items()}
        line = "{:s}({:s})".format(name, ", ".join([self.text(a) for a in args] + [
            "{:s}={:s}".format(k, self.text(v)) for k, v in kwargs.items()]))
        try:
            result = helper(*args, **kwargs)
        except Exception as exc:
            raise type(exc)("{:s}: {:s}: {}".format(where, line, exc)) from None
        if keep and isinstance(result, bpy.types.Object):
            variable = _build_variable(result.name)
            self.objects[result.name] = (result, variable)
            line = "{:s} = {:s}".format(variable, line)
        self.lines.append(line)
        return result

    def entry(self, where, entry, choices):
        """(helper, its first argument, the rest) of {helper: value, key: value, ...}."""
        if not isinstance(entry, dict):
            raise ValueError("{:s}: give {{helper: value, ...}}, not {!r}".format(where, entry))
        found = [k for k in entry if k in choices]
        if len(found) != 1:
            raise ValueError("{:s}: name one of {:s}, not {:s}".format(
                where, " ".join(choices), " ".join(found) if found else "none"))
        rest = {k: v for k, v in entry.items() if k != found[0]}
        return found[0], entry[found[0]], rest

    def make(self, where, entry):
        """An entry of objects: the object, then what comes after it (rigid:, key:, ...)."""
        import inspect
        maker, first, rest = self.entry(where, entry, _BUILD_MAKERS)
        params = inspect.signature(_build_helper(maker)).parameters
        spread = any(p.kind == p.VAR_KEYWORD for p in params.values())
        name = rest.pop("name", None)
        where = "{:s} ({:s})".format(where, name or maker)
        kwargs, after = {}, []
        for key, value in rest.items():
            if key in params:
                kwargs[key] = value
            elif _build_after(key):
                after.append((key, value))
            elif spread:
                kwargs[key] = value
            else:
                import difflib
                close = difflib.get_close_matches(key, list(params) + list(_BUILD_AFTER_NAMES),
                                                  3)
                raise ValueError("{:s}: no {:s} for {:s}(){:s}".format(
                    where, key, maker, ", close: " + ", ".join(close) if close else ""))
        empty = inspect.Parameter.empty
        if "name" in params and (name is not None or params["name"].default is empty):
            kwargs["name"] = name if name is not None else maker.capitalize()
        if "mat" in params and params["mat"].default is empty:
            kwargs.setdefault("mat", None)
        # The value of the maker key is its first argument that is not the name.
        kwargs[next(p for p in params if p != "name")] = first
        # Required arguments in their order, as one writes them; the rest by name.
        args = []
        for param in params.values():
            if param.default is not empty or param.name not in kwargs or \
                    param.kind not in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD):
                break
            args.append(kwargs.pop(param.name))
        ob = self.call(where, maker, args, kwargs, keep=True)
        for key, value in after:
            values = value if isinstance(value, list) and value and all(
                isinstance(v, dict) for v in value) else [value]
            for one in values:
                if one is None or one is True:
                    self.call(where, key, [ob])
                elif isinstance(one, dict):
                    self.call(where, key, [ob], one)
                else:
                    self.call(where, key, [ob, one])
        return ob


_BUILD_AFTER_NAMES = ("rigid", "collider", "cloth", "key", "ink", "parent", "follow",
                      "place_on", "loop", "shake", "array", "mirror", "scatter", "ring", "aim")


def _build_after(key):
    return key in _BUILD_AFTER_NAMES


def build_scene(spec):
    """A scene from a description: a dict of frames fps render world hdri sky materials objects
    camera steps shots frame post bake accept, done in that order with the helpers. Returns the
    code it ran, one call a line."""
    if not isinstance(spec, dict):
        raise ValueError("a scene is a mapping of: " + " ".join(_BUILD_ORDER))
    unknown = [k for k in spec if k not in _BUILD_ORDER]
    if unknown:
        import difflib
        close = difflib.get_close_matches(unknown[0], _BUILD_ORDER, 1)
        raise ValueError("no part {:s} in a scene{:s}; there are: {:s}".format(
            unknown[0], " (" + close[0] + "?)" if close else "", " ".join(_BUILD_ORDER)))
    b = _Builder()
    if "frames" in spec or "fps" in spec:
        b.call("frames", "clear", [spec.get("frames", 1)], {"fps": spec.get("fps", 24)})
    if "render" in spec:
        b.call("render", "render_setup", [], spec["render"])
    for part, helper in (("world", "world"), ("hdri", "hdri"), ("sky", "sky")):
        if part in spec:
            value = spec[part]
            b.call(part, helper, *(([], value) if isinstance(value, dict) else ([value], {})))
    for name, entry in (spec.get("materials") or {}).items():
        where = "materials {:s}".format(name)
        if isinstance(entry, str):
            entry = {"pbr": entry}
        kind, first, rest = b.entry(where, entry, _BUILD_MATERIALS)
        b.call(where, kind, [name] + (list(first) if kind == "toon" else [first]), rest)
    for number, entry in enumerate(spec.get("objects") or []):
        b.make("objects[{:d}]".format(number), entry)
    if "camera" in spec:
        b.call("camera", "camera", [], spec["camera"], keep=True)
    for number, entry in enumerate(spec.get("steps") or []):
        where = "steps[{:d}]".format(number)
        if not isinstance(entry, dict) or not entry:
            raise ValueError("{:s}: give {{helper: value, ...}}, the helper first".format(where))
        # The first key names the helper, its value is the first argument.
        helper = next(iter(entry))
        first = entry[helper]
        rest = {k: v for k, v in entry.items() if k != helper}
        args = [] if first is None or first is True else [first]
        b.call(where, helper, args, rest)
    if spec.get("shots"):
        if not isinstance(spec["shots"], list):
            raise ValueError("shots: a list of shots, [{name: Wide, for: 2 s, ...}, ...]")
        b.call("shots", "shot_list", [spec["shots"]])
    if "frame" in spec:
        value = spec["frame"]
        b.call("frame", "frame", *(([], value) if isinstance(value, dict) else
                                   ([value] if value is not True else [], {})))
    if "post" in spec:
        b.call("post", "post", [], spec["post"])
    if spec.get("bake"):
        b.call("bake", "bake")
    if spec.get("accept"):
        lines = spec["accept"]
        # One list: the helper's *lines would take only as many as it has parameters.
        b.call("accept", "accept", [[lines] if isinstance(lines, str) else list(lines)],
               {"clear": True})
    return "\n".join(b.lines)


# Used by the commands of client.py

def _num(value):
    """2 decimals at most, no trailing zeros: 2.50 -> 2.5, 1.00 -> 1, -0.00 -> 0."""
    text = "{:.2f}".format(value).rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _vec(values):
    return "(" + ", ".join(_num(v) for v in values) + ")"


def _type_name(item):
    """"Ink (Solidify)" for a modifier or constraint, just the name when it says the type."""
    kind = item.bl_rna.properties["type"].enum_items[item.type].name
    return item.name if kind.startswith(item.name.split(".")[0]) else "{:s} ({:s})".format(
        item.name, kind)


def _animated(owner, prefix=""):
    """["location 1-24", ...]: the animated paths and the frames of their first and last key."""
    spans = {}
    for curve in _fcurves(owner) if hasattr(owner, "animation_data") else ():
        start, end = curve.range()
        low, high = spans.get(curve.data_path, (start, end))
        spans[curve.data_path] = (min(low, start), max(high, end))
    return [prefix + path + " " + _num(low) + ("" if high == low else "-" + _num(high))
            for path, (low, high) in spans.items()]


def _kind(ob):
    if ob.type == 'LIGHT':
        return "{:s} light, energy {:s},".format(ob.data.type.lower(), _num(ob.data.energy))
    if ob.type == 'CAMERA':
        data = ob.data
        kind = "scene camera" if bpy.context.scene.camera == ob else "camera"
        if data.type == 'PERSP':
            return "{:s} {:s} mm".format(kind, _num(data.lens))
        return "{:s} {:s} {:s}".format(kind, data.type.lower(), _num(data.ortho_scale))
    return ob.type.lower()


def _lowest_z(ob):
    """The lowest z in the world of the object as it renders (with its modifiers): what stands
    on the ground has 0 there."""
    import numpy as np
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = np.array(shown.matrix_world)
    if shown.type == 'MESH' and len(shown.data.vertices):
        points = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
    else:
        points = np.array([tuple(corner) for corner in shown.bound_box])
    return float((points @ matrix[2, :3] + matrix[2, 3]).min())


def _facts(ob):
    """One to three lines about the object, what has its default value is left out. Where it is
    is said in the world, also for a child."""
    head = "{:s}: {:s} at {:s}".format(ob.name, _kind(ob), _vec(ob.matrix_world.translation))
    if len(ob.rotation_mode) == 3:
        rotation = ob.rotation_euler
    else:
        rotation = ob.matrix_basis.to_quaternion().to_euler()
    # A tracking constraint replaces the rotation, its own value would only mislead.
    if any(abs(a) > 1e-5 for a in rotation) and _aim(ob) is None:
        head += " rot " + _vec(math.degrees(a) for a in rotation)
    if any(abs(s - 1) > 1e-5 for s in ob.scale):
        head += " scale " + _vec(ob.scale)
    if ob.type in _GEOMETRY_TYPES and any(ob.dimensions):
        head += " size " + _vec(ob.dimensions) + " bottom z " + _num(_lowest_z(ob))
    if ob.parent:
        head += ", parent " + ob.parent.name
    details = []
    if ob.type == 'MESH':
        faces = len(ob.data.polygons)
        details.append("{:d} verts, {:d} face{:s}".format(
            len(ob.data.vertices), faces, "" if faces == 1 else "s"))
    if ob.material_slots:
        details.append("materials " + ", ".join(
            slot.material.name if slot.material else "(empty)" for slot in ob.material_slots))
    elif ob.type in _GEOMETRY_TYPES:
        details.append("no material")
    if ob.modifiers:
        details.append("modifiers " + ", ".join(
            _type_name(m) + ("" if m.show_render else " off") for m in ob.modifiers))
    if ob.constraints:
        details.append("constraints " + ", ".join(
            _type_name(c) + (" -> " + c.target.name if getattr(c, "target", None) else "") +
            (" muted" if c.mute else "") for c in ob.constraints))
    shown = ob.name in bpy.context.view_layer.objects and not ob.hide_get()
    hidden = [where for where, hide in (("render", ob.hide_render),
                                        ("viewport", ob.hide_viewport or not shown)) if hide]
    if hidden:
        details.append("hidden in " + " and ".join(hidden))
    lines = [head] + (["  " + "; ".join(details)] if details else [])
    paths = _animated(ob) + _animated(ob.data, "data.")
    if paths:
        lines.append("  animated " + ", ".join(paths[:6]) + (" ..." if len(paths) > 6 else ""))
    return lines


def aif_track(pattern, start=None, end=None, step=None, limit=24, csv=False):
    """Where objects are, frame by frame: world position, the lowest point of what renders
    (z), and the speed in units per second, for motion checked by numbers. csv: every frame
    (step 1 unless given), all objects, as comma separated rows. Returns [found, text]."""
    import fnmatch
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if fnmatch.fnmatchcase(ob.name, pattern)]
    if not obs:
        import difflib
        close = difflib.get_close_matches(pattern, [ob.name for ob in scene.objects], 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    if step is None:
        step = 1 if csv else max(1, math.ceil((end - start + 1) / 12))
    if csv:
        limit = None
    frames = list(range(start, end + 1, step))
    if frames[-1] != end:
        frames.append(end)
    fps = scene.render.fps / scene.render.fps_base
    now = scene.frame_current
    lines = ["object,frame,x,y,z,bottom,speed"] if csv else []
    try:
        for ob in obs if csv else obs[:4]:
            if not csv:
                lines.append("{:s}: frame x y z bottom speed".format(ob.name))
            last = None
            for number in frames[:limit]:
                scene.frame_set(number)
                place = ob.matrix_world.translation.copy()
                bottom = _lowest_z(ob)
                speed = "" if last is None else _num(
                    (place - last[1]).length / ((number - last[0]) / fps))
                if csv:
                    lines.append("{:s},{:d},{:.6g},{:.6g},{:.6g},{:s},{:s}".format(
                        '"{:s}"'.format(ob.name.replace('"', '""')) if "," in ob.name or
                        '"' in ob.name else ob.name, number, place.x, place.y, place.z,
                        "" if bottom is None else "{:.6g}".format(bottom), "" if last is None
                        else "{:.6g}".format((place - last[1]).length /
                                             ((number - last[0]) / fps))))
                else:
                    lines.append("  {:d} {:s} {:s} {:s} {:s} {:s}".format(
                        number, _num(place.x), _num(place.y), _num(place.z),
                        "-" if bottom is None else _num(bottom), speed).rstrip())
                last = (number, place)
    finally:
        scene.frame_set(now)
    if len(obs) > 4 and not csv:
        lines.append("... and {:d} more objects".format(len(obs) - 4))
    return [True, "\n".join(lines) + ("\n" if csv else "")]


def aif_import(path, size=None, ground=True, at=(0, 0, 0), name=None):
    """The import command: load(), then one line on what came in."""
    root = load(path, size, ground, at, name)
    obs = [ob for ob in _asset_tree(root) if ob is not root]
    low, _high = _asset_box(obs)
    return "{:s}: {:s}{:s}".format(root.name, _asset_facts(obs),
                                   ", on the ground" if ground else "")


def _asset_counts(obs, unit):
    """What an export must keep: mesh objects, points of the shape as rendered (places in the
    world, rounded to unit: formats split vertices at seams, glTF and FBX do, the shape stays),
    materials."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = [ob for ob in obs if ob.type == 'MESH']
    points = set()
    for ob in meshes:
        shown = ob.evaluated_get(depsgraph)
        mesh = shown.to_mesh()
        matrix = shown.matrix_world
        points.update(tuple(round(c / unit) for c in matrix @ v.co) for v in mesh.vertices)
        shown.to_mesh_clear()
    materials = {slot.material.name.split(".")[0] for ob in meshes for slot in ob.material_slots
                 if slot.material}
    return len(meshes), len(points), len(materials)


# What a format keeps of (meshes, points, materials): STL and PLY write one mesh without
# materials, Alembic keeps no materials.
_KEEPS = {".stl": (False, True, False), ".ply": (False, True, False),
          ".abc": (True, True, False)}


def aif_export(path, pattern=None, modifiers=True):
    """The export command: the objects (all, or those whose names match the pattern) into a
    file by its ending, then read back into the file and compared, and what was read removed
    again. Returns one line."""
    import fnmatch
    ending = os.path.splitext(path)[1].lower()
    if ending not in _EXPORT:
        raise ValueError("can not export {!r}: {:s}".format(ending, " ".join(sorted(_EXPORT))))
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if ob.type in {'MESH', 'CURVE', 'FONT', 'SURFACE', 'META',
                                                     'EMPTY', 'ARMATURE', 'LIGHT', 'CAMERA'}
           and (pattern is None or fnmatch.fnmatchcase(ob.name, pattern))]
    if pattern is not None:
        # The objects named and what hangs below them.
        obs = list({o for ob in obs for o in [ob] + list(ob.children_recursive)})
    if not any(ob.type == 'MESH' for ob in obs):
        raise ValueError("nothing to export{:s}: no mesh".format(
            "" if pattern is None else " matches " + pattern))
    operator, settings = _EXPORT[ending]
    settings = dict(settings)
    if not modifiers:
        for key in ("apply_modifiers", "use_mesh_modifiers", "export_apply"):
            if key in settings:
                settings[key] = False
    low, high = _asset_box(obs)
    unit = max(1e-6, (high - low).length * 1e-4)
    sent = _asset_counts(obs, unit)
    # Absolute: the USD and Alembic readers of Windows take a relative path from the drive's
    # root (C:\out\table.usdc), not from the working directory.
    full = os.path.abspath(path)
    with ctx(obs):
        _asset_op(operator)(filepath=full, **settings)
    # Read back: what came in is compared and removed, with its data.
    before = set(bpy.data.objects)
    datas = {kind: set(getattr(bpy.data, kind)) for kind in ("meshes", "materials", "images",
                                                            "cameras", "lights", "actions")}
    _object_mode()
    _asset_op(_IMPORT[ending][0])(filepath=full, **_IMPORT[ending][1])
    came = [ob for ob in bpy.data.objects if ob not in before]
    back = _asset_counts(came, unit)
    bpy.data.batch_remove(came)
    for kind, known in datas.items():
        extra = [d for d in getattr(bpy.data, kind) if d not in known and d.users == 0]
        if extra:
            bpy.data.batch_remove(extra)
    facts = "{:s}: {:d} meshes, {:d} points, {:d} materials".format(path, *sent)
    keeps = _KEEPS.get(ending, (True, True, True))
    if all(a == b for a, b, kept in zip(sent, back, keeps) if kept):
        lost = [what for what, kept in zip(("meshes", "points", "materials"), keeps) if not kept]
        return facts + "; read back the same" + (" ({:s} keeps no {:s})".format(
            ending[1:], " or ".join(m for m in lost if m == "materials") or "objects apart")
            if lost else "")
    return facts + "; read back {:d} meshes, {:d} points, {:d} materials: check it".format(*back)


def aif_deliver(path):
    """Pack the files the scene uses into the .blend, make the paths relative, save it: one
    file that opens anywhere. Returns one line with what it holds."""
    import bpy as _bpy
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.pack_all()
    _bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path), relative_remap=True)
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.make_paths_relative()
        _bpy.ops.wm.save_mainfile()
    packed = sum(1 for data in list(_bpy.data.images) + list(_bpy.data.fonts) +
                 list(_bpy.data.sounds) if getattr(data, "packed_file", None))
    return "{:s}: {:d} objects, {:d} files packed, {:.1f} MB".format(
        path, len(_bpy.data.objects), packed, os.path.getsize(path) / 1e6)


def _srgb_code(code):
    """The linear value whose sRGB byte is `code`: an object color that comes out of a Standard
    view as exactly that byte."""
    c = code / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def aif_visible(frame=None, width=160):
    """How much of the picture each object covers, by a flat render with one color per object:
    numbers instead of a picture. Objects in front of the camera that cover nothing are hidden
    behind others. Returns one line."""
    import tempfile
    import numpy as np
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    obs = [ob for ob in scene.objects if _has_surface(ob) and not ob.hide_render]
    if not obs:
        return "no objects"
    if len(obs) > 215:
        obs = obs[:215]
    codes = {}
    changes = [(ob, "color", None) for ob in obs]
    for index, ob in enumerate(obs):
        code = (40 + (index % 6) * 40, 40 + (index // 6 % 6) * 40, 40 + (index // 36) * 40)
        codes[code] = ob.name
        changes[index] = (ob, "color", tuple(_srgb_code(c) for c in code) + (1.0,))
    render = scene.render
    shading = scene.display.shading
    changes += [(render, "engine", 'BLENDER_WORKBENCH'), (shading, "light", 'FLAT'),
                (shading, "color_type", 'OBJECT'), (shading, "show_shadows", False),
                (shading, "show_cavity", False), (shading, "show_object_outline", False),
                (shading, "show_specular_highlight", False), (shading, "show_xray", False),
                (render, "film_transparent", True), (scene.display, "render_aa", 'OFF'),
                (scene.view_settings, "view_transform", 'Standard'),
                (scene.view_settings, "look", 'None'), (scene.view_settings, "exposure", 0.0),
                (scene.view_settings, "gamma", 1.0),
                (render, "resolution_percentage",
                 max(1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory, _png(render.image_settings):
        path = os.path.join(directory, "visible.png")
        changes.append((render, "filepath", path))
        now = scene.frame_current
        with _changed(changes):
            image = render.image_settings
            mode = image.color_mode
            image.color_mode = 'RGBA'
            try:
                scene.frame_set(now if frame is None else frame)
                _render_still()
            finally:
                image.color_mode = mode
                scene.frame_set(now)
        pixels = aif_pixels(path)
    total = pixels.shape[0] * pixels.shape[1]
    alpha = pixels[:, :, 3] > 0.5
    rgb = np.round(pixels[:, :, :3][alpha] * 255).astype(int)
    keys = np.array(list(codes), dtype=int)
    counts = {}
    if len(rgb):
        nearest = np.abs(rgb[:, None, :] - keys[None, :, :]).sum(axis=2).argmin(axis=1)
        for index, count in zip(*np.unique(nearest, return_counts=True)):
            counts[codes[tuple(keys[index])]] = int(count)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera.evaluated_get(depsgraph)
    hidden = sorted(ob.name for ob in obs if ob.name not in counts and
                    _aif_in_view(scene, camera, ob.evaluated_get(depsgraph)))
    parts = ["{:s} {:s}%".format(name, _num(100.0 * count / total))
             for name, count in sorted(counts.items(), key=lambda item: -item[1])[:8]]
    if len(counts) > 8:
        parts.append("{:d} more".format(len(counts) - 8))
    line = ", ".join(parts) or "nothing"
    line += "; background {:s}%".format(_num(100.0 * (total - int(alpha.sum())) / total))
    if hidden:
        line += "; in view but hidden behind others: " + ", ".join(hidden[:6])
    return line


def _aif_in_view(scene, camera, ob):
    """qc.py's test of the box against the view, when qc.py is loaded."""
    test = globals().get("_in_view")
    return True if test is None else test(scene, camera, ob)


# critique: the composition of a picture judged by rules of thumb, for an agent that cannot
# trust its own eye on a small preview. Each finding is a line: "-" to fix, with the fix, "+"
# holds, "~" a note. The score starts at 10 and loses the weight of each "-".
_CRITIQUE_WEIGHTS = {"small": 2, "cramped": 2, "placement": 1, "headroom": 1, "sky": 1,
                     "tilted": 1, "dark": 2, "bright": 2, "separation": 2, "room": 1,
                     "balance": 1}


def _critique_box(scene, camera, objects):
    """(left, right, bottom, top) on the picture, 0 to 1 and y up, of the objects' boxes, cut
    to the picture; None when nothing of them is in front of the camera and in the picture."""
    from bpy_extras.object_utils import world_to_camera_view
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [world_to_camera_view(scene, camera, shown.matrix_world @ Vector(corner))
              for shown in (ob.evaluated_get(depsgraph) for ob in objects)
              for corner in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        return None
    box = (max(0.0, min(p.x for p in points)), min(1.0, max(p.x for p in points)),
           max(0.0, min(p.y for p in points)), min(1.0, max(p.y for p in points)))
    return box if box[1] > box[0] and box[3] > box[2] else None


def _critique_thirds(value):
    """How a position 0 to 1 sits: "center", "third" or None, and the nearest of them."""
    for name, at, room in (("center", 0.5, 0.05), ("third", 1 / 3, 0.06), ("third", 2 / 3, 0.06)):
        if abs(value - at) <= room:
            return name
    return None


def aif_critique(path=None, frame=None, width=320):
    """Judge the composition of the camera's picture at frame: the picture in path, else a
    small render. Returns lines; the first has the score."""
    import os
    import tempfile
    import numpy as np
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    now = scene.frame_current
    frame = now if frame is None else int(frame)
    temp = None
    try:
        if frame != now:
            scene.frame_set(frame)
        if path is None:
            temp = os.path.join(tempfile.mkdtemp(prefix="aif-critique-"), "look.png")
            aif_look(temp, width=width, frame=frame)
        px = aif_pixels(os.path.abspath(path or temp))[:, :, :3]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        subjects = _subjects(scene, depsgraph)
        box = _critique_box(scene, camera, subjects) if subjects else None
        # Where the subjects go: their box a few frames on (or back, at the end).
        later = None
        if box and scene.frame_end > scene.frame_start:
            other = frame + 4 if frame + 4 <= scene.frame_end else frame - 4
            if scene.frame_start <= other <= scene.frame_end:
                scene.frame_set(other)
                later = (other, _critique_box(scene, camera, subjects))
                scene.frame_set(frame)
        right = camera.matrix_world.to_3x3().col[0].normalized()
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)
        if temp:
            with contextlib.suppress(OSError):
                os.remove(temp)
                os.rmdir(os.path.dirname(temp))
    height, wide = px.shape[:2]
    luma = px @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    found = []  # (sign, key, text)
    if box is None:
        found.append(("-", "small", "nothing in the picture: no subject in front of the camera; "
                                    "frame() them"))
    else:
        left, right_edge, bottom, top = box
        share = (right_edge - left) * (top - bottom)
        cut = [side for side, edge in (("left", left <= 0.0), ("right", right_edge >= 1.0),
                                       ("bottom", bottom <= 0.0), ("top", top >= 1.0)) if edge]
        if share < 0.04:
            found.append(("-", "small", "the subjects fill {:s}% of the picture: frame() them or "
                          "a longer lens".format(_num(100 * share))))
        elif share > 0.85 or len(cut) >= 2:
            found.append(("-", "cramped", "the subjects fill {:s}%{:s}: frame(margin=0.15)".format(
                _num(100 * share), ", cut at " + " and ".join(cut) if cut else "")))
        else:
            found.append(("+", "size", "the subjects fill {:s}% of the picture{:s}".format(
                _num(100 * share), ", cut at the " + cut[0] if cut else "")))
        cx, cy = (left + right_edge) / 2, (bottom + top) / 2
        x_at, y_at = _critique_thirds(cx), _critique_thirds(cy)
        where = "x {:s}, y {:s}".format(_num(cx), _num(cy))
        if x_at == "center" and y_at in ("center", None) and share < 0.6:
            found.append(("~", "placement", "centered ({:s}): calm and symmetric; on a third "
                          "(x 0.33 or 0.67) it reads livelier".format(where)))
        elif x_at or share >= 0.6:
            found.append(("+", "placement", "the subjects sit {:s}{:s}".format(
                where, " on a third" if x_at == "third" else "")))
        else:
            found.append(("-", "placement", "the subjects sit at {:s}: neither centered nor on a "
                          "third (x 0.33 or 0.67); aim the camera or move them".format(where)))
        if top >= 0.98 and bottom > 0.2:
            found.append(("-", "headroom", "no headroom: the top touches the edge while {:s}% "
                          "below is empty; aim the camera higher".format(_num(100 * bottom))))
        elif 1 - top > 0.5 and cy < 0.35:
            found.append(("-", "sky", "{:s}% of the picture is above the subjects: aim lower or "
                          "frame()".format(_num(100 * (1 - top)))))
        if later and later[1]:
            moved = (later[1][0] + later[1][1]) / 2 - cx
            if later[0] < frame:
                moved = -moved
            ahead = 1 - right_edge if moved > 0 else left
            if abs(moved) > 0.01 and ahead < 0.15:
                found.append(("-", "room", "no room ahead: the subjects move {:s} but {:s}% is "
                              "left in front of them; leave space where they go".format(
                                  "right" if moved > 0 else "left", _num(100 * ahead))))
        # Separation: the subjects against the rest of the picture.
        rows = slice(int((1 - top) * height), max(int((1 - bottom) * height),
                                                  int((1 - top) * height) + 1))
        cols = slice(int(left * wide), max(int(right_edge * wide), int(left * wide) + 1))
        inside = np.zeros(luma.shape, dtype=bool)
        inside[rows, cols] = True
        lit = float(luma[inside].mean())
        if share > 0.5 or lit < 0.1:
            pass  # Most of the picture, or too dark: inside and around say little.
        elif inside.any() and (~inside).any():
            a, b = float(luma[inside].mean()), float(luma[~inside].mean())
            hue = float(np.abs(px[inside].mean(axis=0) - px[~inside].mean(axis=0)).max())
            if abs(a - b) < 0.05 and hue < 0.08:
                found.append(("-", "separation", "the subjects ({:s}) hardly stand out from "
                              "around them ({:s}): a rim light, a darker background or a color "
                              "that differs".format(_num(a), _num(b))))
            else:
                found.append(("+", "separation", "subjects {:s}, around them {:s}".format(
                    _num(a), _num(b))))
    roll = math.degrees(math.asin(max(-1.0, min(1.0, right.z))))
    if 1.0 < abs(roll) < 45.0:
        found.append(("-", "tilted", "the horizon leans {:s} degrees: aim() the camera again "
                      "for a level picture".format(_num(roll))))
    # Exposure is judged on the subjects: a dark background is low key, no fault.
    mean = float(luma.mean())
    white = float((px.min(axis=2) > 0.98).mean())
    lit = lit if box is not None else mean
    if lit < 0.1:
        found.append(("-", "dark", "dark: the subjects {:s}, the picture {:s}; more light on "
                      "them, or exposure()".format(_num(lit), _num(mean))))
    elif white > 0.05 or lit > 0.85:
        found.append(("-", "bright", "bright: {:s}% clipped white, the subjects {:s}; less "
                      "light, or exposure()".format(_num(100 * white), _num(lit))))
    else:
        found.append(("+", "exposure", "subjects {:s}, the picture {:s}, {:s}% clipped".format(
            _num(lit), _num(mean), _num(100 * white))))
        if mean < 0.12:
            found.append(("~", "low key", "low key: a dark picture with lit subjects"))
    # Balance: where the detail is, by clear changes from pixel to pixel (not render noise).
    edges = np.abs(np.diff(luma, axis=1))[:-1, :] + np.abs(np.diff(luma, axis=0))[:, :-1]
    edges = edges * (edges > 0.03)
    if float(edges.sum()) > 0:
        weight_x = float((edges.sum(axis=0) * np.linspace(0, 1, edges.shape[1])).sum() /
                         edges.sum())
        if abs(weight_x - 0.5) > 0.22:
            found.append(("-", "balance", "the detail sits on the {:s} (x {:s}), the other side "
                          "is empty: move the camera or add something there".format(
                              "left" if weight_x < 0.5 else "right", _num(weight_x))))
    score = max(1, 10 - sum(_CRITIQUE_WEIGHTS.get(key, 1) for sign, key, _t in found
                            if sign == "-"))
    fixes = sum(1 for sign, _k, _t in found if sign == "-")
    head = "composition {:d}/10 at frame {:d} ({:d}x{:d}): {:s}".format(
        score, frame, wide, height, "{:d} to fix".format(fixes) if fixes else "nothing to fix")
    order = {"-": 0, "~": 1, "+": 2}
    return [head] + ["{:s} {:s}".format(sign, text)
                     for sign, _k, text in sorted(found, key=lambda f: order[f[0]])]


def aif_imgstats(path):
    """Numbers of a picture instead of looking at it. Returns one line."""
    import numpy as np
    px = aif_pixels(path)
    height, width = px.shape[:2]
    rgb = px[:, :, :3]
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    low, high = np.percentile(luma, [5, 95])
    saturation = (rgb.max(axis=2) - rgb.min(axis=2)).mean()
    return ("{:d}x{:d}: brightness {:s}, contrast {:s}, {:s}% white, {:s}% black, "
            "saturation {:s}".format(width, height, _num(float(luma.mean())),
                                     _num(float(high - low)),
                                     _num(100.0 * float((rgb.min(axis=2) > 0.98).mean())),
                                     _num(100.0 * float((rgb.max(axis=2) < 0.02).mean())),
                                     _num(float(saturation))))


def aif_diff(first, second, out=None):
    """What changed between two pictures of one size: the share of pixels, where, how much;
    out: a picture of the change (red where it changed). Returns one line."""
    import numpy as np
    a, b = aif_pixels(first)[:, :, :3], aif_pixels(second)[:, :, :3]
    if a.shape != b.shape:
        raise ValueError("the pictures differ in size: {:d}x{:d} and {:d}x{:d}".format(
            a.shape[1], a.shape[0], b.shape[1], b.shape[0]))
    change = np.abs(a - b).max(axis=2)
    moved = change > 0.05
    height, width = change.shape
    if out:
        picture = np.repeat(((a + b) / 4)[:, :, :1], 3, axis=2)
        picture[moved] = (1.0, 0.1, 0.1)
        aif_save_image(picture, out)
    if not moved.any():
        return "the same picture ({:d}x{:d})".format(width, height)
    rows, cols = np.nonzero(moved)
    return ("{:s}% of the pixels changed, by {:s} on average, at x {:d}-{:d} y {:d}-{:d} of "
            "{:d}x{:d} (y from the top)".format(
                _num(100.0 * float(moved.mean())), _num(float(change[moved].mean())),
                int(cols.min()), int(cols.max()), int(rows.min()), int(rows.max()), width, height))


def aif_measure(first, second):
    """How two objects stand to each other, by their boxes in the world: per axis the gap or the
    overlap, and the distance of their middles. Returns one line."""
    obs = []
    for name in (first, second):
        ob = bpy.data.objects.get(name)
        if ob is None:
            import difflib
            close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
            raise ValueError("no object {:s}{:s}".format(
                name, ", close: " + ", ".join(close) if close else ""))
        obs.append(ob)
    boxes = [_asset_box([ob]) for ob in obs]
    parts = []
    for axis, letter in enumerate("xyz"):
        (low_a, high_a), (low_b, high_b) = [(box[0][axis], box[1][axis]) for box in boxes]
        gap = max(low_b - high_a, low_a - high_b)
        if gap > 1e-6:
            where = ""
            if letter == "z":
                where = " ({:s} above)".format(obs[1].name if low_b > high_a else obs[0].name)
            parts.append("{:s} gap {:s}{:s}".format(letter, _num(gap), where))
        elif gap > -1e-6:
            parts.append("{:s} touching".format(letter))
        else:
            parts.append("{:s} overlap {:s}".format(letter, _num(-gap)))
    middles = [(box[0] + box[1]) / 2 for box in boxes]
    return "{:s} to {:s}: {:s}; middles {:s} apart".format(
        obs[0].name, obs[1].name, ", ".join(parts), _num((middles[1] - middles[0]).length))


def aif_inspect(pattern, limit=8):
    """Facts about the objects whose names match the pattern (* and ? work).

    Returns [found, text]. Without a match the text is one line with names that come close.
    """
    import difflib
    import fnmatch
    import re
    scene = bpy.context.scene
    # The values of animated objects at the current frame, not the last ones keyed.
    scene.frame_set(scene.frame_current)
    names = sorted(ob.name for ob in scene.objects)
    matches = [name for name in names if fnmatch.fnmatchcase(name, pattern)]
    if not matches:
        close = difflib.get_close_matches(re.sub(r"[*?\[\]]", "", pattern), names, 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    lines = []
    for name in matches[:limit]:
        lines += _facts(scene.objects[name])
    if len(matches) > limit:
        lines.append("... and {:d} more".format(len(matches) - limit))
    return [True, "\n".join(lines)]


def aif_render_frame(frame, path):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = path
    _render_still()


def aif_pixels(path):
    """Image file -> array (height, width, 4), top row first, values as stored (0 to 1)."""
    import numpy as np
    image = bpy.data.images.load(path, check_existing=False)
    try:
        width, height = image.size
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
    finally:
        bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1]


def aif_save_image(pixels, path, quality=85):
    """Array (height, width, 3 or 4), top row first -> JPEG or PNG file, by the file ending."""
    import numpy as np
    height, width = pixels.shape[:2]
    data = np.ones((height, width, 4), dtype=np.float32)
    data[:, :, :pixels.shape[2]] = pixels
    image = bpy.data.images.new("aif_save", width, height)
    try:
        image.pixels.foreach_set(data[::-1].ravel())
        image.file_format = 'PNG' if path.lower().endswith(".png") else 'JPEG'
        image.save(filepath=os.path.abspath(path), quality=quality)
    finally:
        bpy.data.images.remove(image)
    return [width, height]


def _shrink(pixels, width):
    """Nearest-neighbor resize to the given width, good enough for a preview. Never wider: the
    pixels would only repeat, and cost the agent more tokens to read than the picture is worth."""
    import numpy as np
    if width >= pixels.shape[1]:
        return pixels
    height_new = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    rows = (np.arange(height_new) * pixels.shape[0] / height_new).astype(int)
    cols = (np.arange(width) * pixels.shape[1] / width).astype(int)
    return pixels[rows][:, cols]


def _shader_color(mat):
    """The color of the shader at the material output, when it is a plain value."""
    tree = mat.node_tree
    for node in tree.nodes if tree else ():
        if node.type == 'OUTPUT_MATERIAL' and node.is_active_output and \
                node.inputs["Surface"].is_linked:
            shader = node.inputs["Surface"].links[0].from_node
            for name in ("Base Color", "Color"):
                socket = shader.inputs.get(name)
                if socket is not None and not socket.is_linked:
                    return tuple(socket.default_value)
    return None


def _fast_settings(scene):
    """Workbench in solid colors: the layout, in a fraction of the time of a real render."""
    shading = scene.display.shading
    changes = [(scene.render, "engine", 'BLENDER_WORKBENCH'), (scene.display, "render_aa", 'FXAA'),
               (shading, "light", 'STUDIO'), (shading, "color_type", 'MATERIAL'),
               (shading, "show_shadows", False), (shading, "show_cavity", False)]
    # Workbench shows the display color of a material. The color in its nodes is closer to
    # what the real render shows, where there is one.
    for mat in bpy.data.materials:
        color = _shader_color(mat)
        if color is not None:
            changes.append((mat, "diffuse_color", color))
    return changes + _hulls_hidden(scene)


def _hulls_hidden(scene):
    """Changes that leave the outlines (ink) out: hulls whose material culls back faces, else
    they cover the object. Workbench does not cull by material, nor read the shader that does
    it for Cycles."""
    changes = []
    for ob in scene.objects:
        slots = ob.material_slots
        for mod in ob.modifiers:
            if mod.type == 'SOLIDIFY' and mod.use_flip_normals and mod.show_render and slots:
                hull = slots[min(mod.material_offset, len(slots) - 1)].material
                if hull and hull.use_backface_culling:
                    changes.append((mod, "show_render", False))
    return changes


@contextlib.contextmanager
def _changed(changes):
    """Set (owner, name, value) for a while. Everything is put back, also after an error."""
    before = []
    try:
        for owner, name, value in changes:
            old = getattr(owner, name)
            # Arrays are views of the property, they would change along.
            keep = old is None or isinstance(old, (str, int, float, bpy.types.ID))
            before.append((owner, name, old if keep else tuple(old)))
            setattr(owner, name, value)
        yield
    finally:
        for owner, name, value in reversed(before):
            setattr(owner, name, value)


@contextlib.contextmanager
def _png(image):
    """PNG files for a while, whatever the scene writes otherwise: the commands that read the
    frames (look, video, sheet, check) read PNG only."""
    before = [(name, getattr(image, name)) for name in (
        "media_type", "file_format", "color_mode", "color_depth") if hasattr(image, name)]
    try:
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        yield
    finally:
        # In this order: a file format exists for its media type only.
        for name, value in before:
            with contextlib.suppress(TypeError):
                setattr(image, name, value)


def _crop_settings(scene, name, width):
    """Render settings for a picture of the part of the frame an object fills, with a little
    room around it, at about `width` pixels: a detail without a big picture."""
    from bpy_extras.object_utils import world_to_camera_view
    ob = bpy.data.objects.get(name)
    if ob is None:
        import difflib
        close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
        raise ValueError("no object {:s}{:s}".format(
            name, ", close: " + ", ".join(close) if close else ""))
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = ob.evaluated_get(depsgraph)
    points = [world_to_camera_view(scene, scene.camera, shown.matrix_world @ Vector(c))
              for c in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        raise ValueError("{:s} is behind the camera".format(name))
    room = 0.05
    x0 = max(0.0, min(p.x for p in points) - room)
    x1 = min(1.0, max(p.x for p in points) + room)
    y0 = max(0.0, min(p.y for p in points) - room)
    y1 = min(1.0, max(p.y for p in points) + room)
    if x1 - x0 < 0.01 or y1 - y0 < 0.01:
        raise ValueError("{:s} is not in the picture: frame() it first".format(name))
    render = scene.render
    percentage = max(1, min(100, math.ceil(100 * width / ((x1 - x0) * render.resolution_x))))
    return [(render, "use_border", True), (render, "use_crop_to_border", True),
            (render, "border_min_x", x0), (render, "border_max_x", x1),
            (render, "border_min_y", y0), (render, "border_max_y", y1),
            (render, "resolution_percentage", percentage)]


def aif_look(path, width=480, frame=None, fast=False, crop=None, views=False, shading=None):
    """Render one frame small, `fast` with Workbench; crop: only the part an object fills, in
    more detail; views: the camera's picture and three sides in one; shading: Workbench shaded
    for a question (_SHADINGS). Returns [width, height] of the picture, which is never wider
    than the render."""
    import tempfile
    if views:
        return aif_look_views(path, width, frame)
    scene = bpy.context.scene
    render = scene.render
    # The file path as it is: aif_render_frame() sets it, it is put back afterwards.
    changes = [(render, "filepath", render.filepath), (render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    frame_before = scene.frame_current
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "look.png")
        try:
            extra = (_shading_settings(scene, shading) if shading else
                     _fast_settings(scene) if fast else []) + (
                _crop_settings(scene, crop, width) if crop else [])
            with _changed(changes + extra), _png(render.image_settings):
                aif_render_frame(frame_before if frame is None else frame, png)
        finally:
            scene.frame_set(frame_before)
        return aif_save_image(_shrink(aif_pixels(png)[:, :, :3], width), path)


_FRAME_FILE = re.compile(r"(-?\d+)\.png", re.IGNORECASE)


def _frames_of_scene(directory):
    """The files of the frames of the scene in the directory, as `render` names them (0001.png),
    in the order of their numbers. Other pictures, and frames past the end that an earlier,
    longer render left, are not part of the animation."""
    scene = bpy.context.scene
    first, last = scene.frame_start, scene.frame_end
    numbered = {}
    for name in os.listdir(directory):
        match = _FRAME_FILE.fullmatch(name)
        if match and first <= int(match.group(1)) <= last:
            numbered[int(match.group(1))] = name
    if not numbered:
        raise RuntimeError("No frames {:d}-{:d} in {:s}".format(first, last, directory))
    return [numbered[number] for number in sorted(numbered)]


def _picture_size(path):
    """(width, height) of a picture, from the head of a PNG file without loading it."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    image = bpy.data.images.load(path, check_existing=False)
    try:
        return tuple(image.size)
    finally:
        bpy.data.images.remove(image)


def aif_sheet(directory, path, count=8, columns=4, width=320, frames=None):
    """Several frames of an animation in one small picture; frames: those, in that order.
    Returns [width, height]."""
    import numpy as np
    names = _frames_of_scene(directory)
    if frames is not None:
        number = {int(_FRAME_FILE.fullmatch(name).group(1)): name for name in names}
        names = [number[frame] for frame in frames if frame in number]
        count = len(names)
    count = max(1, min(count, len(names)))
    columns = max(1, min(columns, count))
    picks = [names[round(i * (len(names) - 1) / max(1, count - 1))] for i in range(count)] \
        if frames is None else names
    paths = [os.path.join(directory, name) for name in picks]
    # No wider than the frames, and all as wide as the narrowest of them.
    width = min([width] + [_picture_size(p)[0] for p in paths])
    cells = [_shrink(aif_pixels(p)[:, :, :3], width) for p in paths]
    height = max(cell.shape[0] for cell in cells)
    rows = math.ceil(count / columns)
    sheet = np.zeros((rows * height, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * height, (i % columns) * width
        sheet[y:y + cell.shape[0], x:x + width] = cell
    return aif_save_image(sheet, path)


# File formats of a still, by the ending of its name.
_STILL_FORMATS = {".png": 'PNG', ".jpg": 'JPEG', ".jpeg": 'JPEG', ".exr": 'OPEN_EXR',
                  ".webp": 'WEBP', ".tif": 'TIFF', ".tiff": 'TIFF'}


def aif_still(path, frame=None, transparent=False):
    """One frame at the full size of the render into path, the format by its ending: a picture
    to deliver, not to look at. Returns [width, height]."""
    ending = os.path.splitext(path)[1].lower()
    if ending not in _STILL_FORMATS:
        raise ValueError("a still is {:s}, not {!r}".format(
            " ".join(sorted(set(_STILL_FORMATS))), ending or path))
    scene = bpy.context.scene
    render = scene.render
    image = render.image_settings
    changes = []
    if hasattr(image, "media_type"):
        changes.append((image, "media_type", 'IMAGE'))
    changes += [(image, "file_format", _STILL_FORMATS[ending]), (render, "filepath", path),
                (render, "film_transparent", bool(transparent or render.film_transparent))]
    if render.engine == 'BLENDER_WORKBENCH':
        changes += _hulls_hidden(scene)
    now = scene.frame_current
    with _changed(changes):
        # Alpha where the format has it: a transparent PNG with RGB only would be black there.
        if _STILL_FORMATS[ending] in ('PNG', 'OPEN_EXR', 'WEBP', 'TIFF'):
            image.color_mode = 'RGBA' if render.film_transparent else 'RGB'
        else:
            image.color_mode = 'RGB'
        scene.frame_set(now if frame is None else frame)
        try:
            _render_still()
        finally:
            scene.frame_set(now)
    size = render.resolution_percentage / 100
    return [int(render.resolution_x * size), int(render.resolution_y * size)]


def aif_estimate(start=None, end=None, every=1, draft=False):
    """How long render would take: one frame in the middle, at a quarter of the size, timed,
    times 16 for the full size, times the frames. Returns [seconds a frame, frames]."""
    import tempfile
    import time
    scene = bpy.context.scene
    render = scene.render
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    frames = len(range(start, end + 1, every))
    with _changed(_draft_changes(scene) if draft else []):
        # The settings of the frames, not of the small one.
        key = _render_key(scene)
        with tempfile.TemporaryDirectory() as directory, _png(render.image_settings), _changed([
                (render, "filepath", os.path.join(directory, "estimate.png")),
                (render, "resolution_percentage", max(1, render.resolution_percentage // 4))]):
            now = scene.frame_current
            scene.frame_set((start + end) // 2)
            try:
                began = time.perf_counter()
                _render_still()
                took = time.perf_counter() - began
            finally:
                scene.frame_set(now)
    # Render time grows with the pixels, a quarter of the size is a 16th of them; a part of the
    # time does not grow (shaders, scene): an upper estimate, which the renders after earlier
    # estimates correct (_render_learned).
    raw = took * 16
    _render_log("estimate", key, raw)
    factor, learned = _render_learned(key[0])
    return [round(raw * factor, 2), frames, learned]


def aif_encode(directory, video, fps=None, quality="high", audio=None):
    """Cut the frames into an H.264 video inside Blender, in the size of the frames. Needs a
    Blender with FFmpeg. quality lossless high medium low; audio: a sound file underneath."""
    if not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg")
    rates = {"lossless": 'LOSSLESS', "high": 'HIGH', "medium": 'MEDIUM', "low": 'LOW'}
    if quality not in rates:
        raise ValueError("quality is {:s}, not {!r}".format(" ".join(rates), quality))
    if audio is not None and not os.path.isfile(audio):
        raise FileNotFoundError("no sound file {:s}".format(audio))
    if audio is not None and not bpy.app.build_options.audaspace:
        # The bpy module of Blender 4.2 has no sound.
        raise RuntimeError("this Blender has no sound (built without Audaspace): make the video "
                           "without --audio, then ffmpeg -i FILM -i SOUND -c:v copy -shortest OUT")
    source = bpy.context.scene
    names = _frames_of_scene(directory)
    width, height = _picture_size(os.path.join(directory, names[0]))
    if width % 2 or height % 2:
        # H.264 takes no odd size. Said here with the way out, before a scene is made for it.
        raise RuntimeError("frames are {:d}x{:d}, a video needs an even width and height: "
                           "render_setup() rounds them".format(width, height))
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        _set_fps(scene.render, fps or source.render.fps / source.render.fps_base)
        scene.frame_start = 1
        scene.frame_end = len(names)
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        strip = _strips(editor).new_image("Frames", os.path.join(directory, names[0]), 1, 1)
        for name in names[1:]:
            strip.elements.append(name)
        image = scene.render.image_settings
        if hasattr(image, "media_type"):
            image.media_type = 'VIDEO'
        image.file_format = 'FFMPEG'
        scene.render.ffmpeg.format = 'MPEG4'
        scene.render.ffmpeg.codec = 'H264'
        scene.render.ffmpeg.constant_rate_factor = rates[quality]
        if audio is not None:
            _strips(editor).new_sound("Sound", audio, 2, 1)
            scene.render.ffmpeg.audio_codec = 'AAC'
        scene.render.filepath = video
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    return len(names)


# -----------------------------------------------------------------------------
# For the commands render, preview and scene of client.py

def _cancelled():
    """True when the agent's client has gone or the step's time is up: a long loop stops early.
    server.py puts its own check in place of this one before each step; this one is for a kit
    that runs without it."""
    return False


# [frames, seconds, seconds of the first] of the frames _render_frames rendered last.
_RENDER_TIMES = []
# The renders and estimates of this machine, newest last (render --estimate learns from them):
# {"kind": "render" or "estimate", "key": [engine, width, height, samples], "seconds": of a
# frame, measured or estimated, "at": time}. The newest RENDER_LOG_KEEP stay.
RENDER_LOG = "renders.jsonl"
RENDER_LOG_KEEP = 200


def _render_key(scene):
    render = scene.render
    engine = render.engine.replace("BLENDER_", "").replace("_NEXT", "")
    samples = scene.cycles.samples if engine == "CYCLES" and hasattr(scene, "cycles") else \
        scene.eevee.taa_render_samples if engine == "EEVEE" else 0
    return [engine, render.resolution_x * render.resolution_percentage // 100,
            render.resolution_y * render.resolution_percentage // 100, samples]


def _render_log_path():
    return os.path.join(os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first"), RENDER_LOG)


def _render_log(kind, key, seconds):
    """Add a render (seconds a frame, measured) or an estimate (before the learning) to the
    log of this machine. Never a reason for a render to fail."""
    import json
    import time
    path = _render_log_path()
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-(RENDER_LOG_KEEP - 1):]
    except OSError:
        lines = []
    lines.append(json.dumps({"kind": kind, "key": key, "seconds": round(seconds, 4),
                             "at": round(time.time(), 1)}))
    try:
        with open(path + ".part", "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(path + ".part", path)
    except OSError:
        pass


def _render_learned(engine):
    """[factor, renders]: how far a render of the engine took against the estimate before it of
    the same settings (median of the last 10), 1.0 and 0 when there were none."""
    import json
    try:
        with open(_render_log_path(), encoding="utf-8") as fh:
            entries = [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        return [1.0, 0]
    estimates, ratios = {}, []
    for entry in entries:
        key = tuple(entry.get("key") or ())
        if entry.get("kind") == "estimate":
            estimates[key] = entry
        elif entry.get("kind") == "render" and key in estimates and key[:1] == (engine,):
            # An estimate of the same settings in the 6 hours before.
            before = estimates[key]
            if entry["at"] - before["at"] < 6 * 3600 and before["seconds"] > 0:
                ratios.append(entry["seconds"] / before["seconds"])
    ratios = sorted(ratios[-10:])
    if not ratios:
        return [1.0, 0]
    return [ratios[len(ratios) // 2], len(ratios)]


def _render_frames(frames, path, budget=None):
    """Render the frames as the PNG files path(frame). The current frame and the output path of
    the scene are put back afterwards. `budget`: seconds; once the frames after the first say
    that all would take longer (or half of it is spent), it stops after the frame it rendered.
    Returns how many it rendered."""
    import time
    scene = bpy.context.scene
    frame_before = scene.frame_current
    began = time.monotonic()
    _RENDER_TIMES.clear()
    try:
        hulls = _hulls_hidden(scene) if scene.render.engine == 'BLENDER_WORKBENCH' else []
        with _changed([(scene.render, "filepath", scene.render.filepath)] + hulls), \
                _png(scene.render.image_settings):
            for done, frame in enumerate(frames):
                if _cancelled():
                    raise RuntimeError("cancelled after {:d} of {:d} frames".format(
                        done, len(frames)))
                aif_render_frame(frame, path(frame))
                progress(done + 1, len(frames), "frames")
                spent = time.monotonic() - began
                if not done:
                    # Shaders, the scene's data: the first frame is slower than the rest.
                    first = spent
                _RENDER_TIMES[:] = [done + 1, spent, first]
                left = len(frames) - done - 1
                if budget and left and (
                        spent > budget / 2 or
                        done and spent + left * (spent - first) / done > budget):
                    return done + 1
    finally:
        scene.frame_set(frame_before)
    return len(frames)


# What render wrote into a folder of frames, for check and the next render: {"draft": [the
# frames rendered as drafts], "draft_size": [width, height], "prints": {frame: fingerprint}}
# (render --changed, _frame_print).
RENDER_RECORD = ".aif-render.json"


def _draft_changes(scene):
    """(owner, name, value) that make a render of the scene a draft, for a while: half its size
    (even, for a video), samples at most _DRAFT_SAMPLES, subdivision at most 1."""
    render = scene.render
    width = render.resolution_x * render.resolution_percentage // 100
    height = render.resolution_y * render.resolution_percentage // 100
    changes = [(render, "resolution_x", max(2, 2 * math.ceil(width / 4))),
               (render, "resolution_y", max(2, 2 * math.ceil(height / 4))),
               (render, "resolution_percentage", 100),
               (scene.eevee, "taa_render_samples",
                min(scene.eevee.taa_render_samples, _DRAFT_SAMPLES["EEVEE"])),
               (render, "use_simplify", True),
               (render, "simplify_subdivision_render", min(
                   render.simplify_subdivision_render if render.use_simplify else 6,
                   _DRAFT_SUBDIVISION))]
    if hasattr(scene, "cycles"):
        changes.append((scene.cycles, "samples", min(scene.cycles.samples,
                                                     _DRAFT_SAMPLES["CYCLES"])))
    return changes


def _render_record(directory):
    import json
    try:
        with open(os.path.join(directory, RENDER_RECORD), encoding="utf-8") as fh:
            record = json.load(fh)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def _render_record_frames(directory, frames, draft, prints=None):
    """Note in the folder's record which frames are drafts now: `frames` were rendered (or go
    to a job) as drafts or not; and their fingerprints (render --changed), None where none was
    taken: a later render --changed renders those again."""
    import json
    record = _render_record(directory)
    known = record.get("prints") or {}
    for frame in frames:
        known.pop(str(frame), None)
        if prints and prints.get(frame):
            known[str(frame)] = prints[frame]
    record["prints"] = known
    if not known:
        record.pop("prints")
    drafts = set(record.get("draft") or []) - set(frames)
    if draft:
        drafts |= set(frames)
        render = bpy.context.scene.render
        record["draft_size"] = [render.resolution_x * render.resolution_percentage // 100,
                                render.resolution_y * render.resolution_percentage // 100]
    record["draft"] = sorted(drafts)
    if not drafts:
        record.pop("draft_size", None)
    path = os.path.join(directory, RENDER_RECORD)
    if not record.get("draft") and set(record) <= {"draft", "prints"} and not known:
        with contextlib.suppress(OSError):
            os.remove(path)
        return
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(record, fh)
    os.replace(path + ".part", path)


def _rna_values(struct, depth=1):
    """[(name, value)] of the properties of a struct of Blender, those of the structs it holds
    `depth` deep; an ID by its name. Collections are left out."""
    values = []
    for prop in struct.bl_rna.properties:
        name = prop.identifier
        # Not what Blender is removing: it warns, and a later version has it no more.
        if name == "rna_type" or prop.type == 'COLLECTION' or \
                getattr(prop, "is_deprecated", False):
            continue
        try:
            value = getattr(struct, name)
        except Exception:
            continue
        if isinstance(value, bpy.types.ID):
            value = value.name_full
        elif isinstance(value, bpy.types.bpy_struct):
            if not depth:
                continue
            value = _rna_values(value, depth - 1)
        elif hasattr(value, "__len__") and not isinstance(value, str):
            value = tuple(tuple(item) if hasattr(item, "__len__") else item for item in value)
        values.append((name, value))
    return values


def _used_tree(owner):
    """The node tree a material or world renders with, None if it has none in use. Not
    use_nodes in Blender 5: it warns there, the tree is always used."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        return None
    return owner.node_tree


def _tree_print(tree, seen):
    """What a node tree computes: its nodes with their settings and input values, its links,
    the files of its pictures (by size and time), node groups inside; `seen` against loops."""
    if tree is None or tree.name_full in seen:
        return None
    seen.add(tree.name_full)
    nodes = []
    for node in tree.nodes:
        inputs = [(socket.identifier, tuple(socket.default_value)
                   if hasattr(socket.default_value, "__len__") else socket.default_value)
                  for socket in node.inputs if hasattr(socket, "default_value")]
        image = getattr(node, "image", None)
        picture = None
        if image is not None:
            path = bpy.path.abspath(image.filepath, library=image.library)
            try:
                found = os.stat(path)
                picture = (path, found.st_size, found.st_mtime_ns)
            except OSError:
                picture = (path, image.packed_file is not None, tuple(image.size))
        nodes.append((node.bl_idname, node.name, _rna_values(node, 0), inputs, picture,
                      _tree_print(getattr(node, "node_tree", None), seen)))
    links = sorted((link.from_node.name, link.from_socket.identifier, link.to_node.name,
                    link.to_socket.identifier, link.is_muted) for link in tree.links)
    return (nodes, links)


def _compositor_print(scene, seen):
    """The compositor: since Blender 5.3 effects with a node group each, before one tree."""
    effects = getattr(scene, "compositor_effects", None)
    if effects is not None:
        return [(effect.name, effect.enable_for_render, _tree_print(effect.node_group, seen))
                for effect in effects]
    return _tree_print(getattr(scene, "compositing_node_group", None) or
                       getattr(scene, "node_tree", None), seen)


def _frame_print(scene, frame):
    """A fingerprint of what the scene shows in the frame: the render settings, the world and
    the compositor, and of each object that renders: its place, its evaluated geometry (points,
    faces, UVs), its materials, the data of lights and cameras. Equal: the frame looks the same."""
    import hashlib
    import numpy as np
    scene.frame_set(frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    seen = set()
    parts = [_rna_values(scene.render), _rna_values(scene.eevee, 0),
             _rna_values(scene.cycles, 0) if hasattr(scene, "cycles") else None,
             _rna_values(scene.view_settings), _rna_values(scene.display, 2),
             scene.camera.name_full if scene.camera else None,
             _tree_print(scene.world.node_tree if scene.world else None, seen),
             _rna_values(scene.world, 0) if scene.world else None,
             _compositor_print(scene, seen)]
    digest = hashlib.sha1(repr(parts).encode("utf-8"))
    materials = {}
    for instance in depsgraph.object_instances:
        ob = instance.object
        if ob.original.hide_render:
            continue
        matrix = np.array(instance.matrix_world, dtype=np.float64).round(6)
        digest.update(repr((ob.name_full, ob.type, tuple(ob.color))).encode("utf-8"))
        digest.update(matrix.tobytes())
        data = ob.data
        if ob.type == 'MESH':
            points = np.empty(len(data.vertices) * 3, dtype=np.float32)
            data.vertices.foreach_get("co", points)
            digest.update(points.tobytes())
            corners = np.empty(len(data.loops), dtype=np.int32)
            data.loops.foreach_get("vertex_index", corners)
            digest.update(corners.tobytes())
            layer = data.uv_layers.active
            if layer is not None:
                uvs = np.empty(len(layer.data) * 2, dtype=np.float32)
                layer.data.foreach_get("uv", uvs)
                digest.update(uvs.tobytes())
        elif ob.type in ('LIGHT', 'CAMERA') or data is not None:
            digest.update(repr(_rna_values(data, 0)).encode("utf-8"))
        for slot in ob.material_slots:
            material = slot.material
            if material is None:
                continue
            if material.name_full not in materials:
                materials[material.name_full] = repr((
                    _rna_values(material, 0),
                    _tree_print(_used_tree(material), seen)))
            digest.update(materials[material.name_full].encode("utf-8"))
    return digest.hexdigest()[:16]


def aif_render(directory, start=None, end=None, every=1, missing=False, budget=None,
               draft=False, changed=False):
    """Render the frames start to end (those of the scene by default) as DIR/0001.png and so on.
    `every`: every Nth frame only. `missing`: only those that have no file yet. `draft`: at half
    the size, fewer samples (_draft_changes), the scene stays as it is. `changed`: only those
    whose fingerprint (_frame_print) differs from that of their file. Returns how many frames
    were rendered; with a `budget` (seconds, _render_frames) [rendered, of how many]; with
    `changed` [rendered, of how many, kept as they were]."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    with _changed(_draft_changes(scene) if draft else []):
        prints, kept = {}, 0
        if changed:
            before = _render_record(directory).get("prints") or {}
            now = scene.frame_current
            try:
                prints = {frame: _frame_print(scene, frame) for frame in frames}
            finally:
                scene.frame_set(now)
            wanted = [frame for frame in frames if not (
                os.path.exists(path(frame)) and before.get(str(frame)) == prints[frame])]
            kept, frames = len(frames) - len(wanted), wanted
        try:
            done = _render_frames(frames, path, budget)
        finally:
            # Also those of a render that stopped: the files there are what they are.
            made = [frame for frame in frames if os.path.exists(path(frame))]
            _render_record_frames(directory, made, draft,
                                  {frame: prints.get(frame) for frame in made})
        if _RENDER_TIMES:
            count, seconds, first = _RENDER_TIMES
            # The frames after the first: the first also loads shaders and the scene's data.
            _render_log("render", _render_key(scene),
                        (seconds - first) / (count - 1) if count > 1 else seconds)
    if changed:
        return [done, len(frames), kept]
    return [done, len(frames)] if budget else done


def aif_detach(directory, blend, start=None, end=None, every=1, missing=False, draft=False,
               changed=False):
    """For render --detach: the scene as it is now saved to blend (a copy, the open file stays),
    as a draft with `draft`, and the frames to render, with `changed` those that changed
    (aif_render). Returns the list of frames."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    with _changed(_draft_changes(scene) if draft else []):
        prints = {}
        if changed:
            before = _render_record(directory).get("prints") or {}
            now = scene.frame_current
            try:
                prints = {frame: _frame_print(scene, frame) for frame in frames}
            finally:
                scene.frame_set(now)
            frames = [frame for frame in frames if not (
                os.path.exists(path(frame)) and before.get(str(frame)) == prints[frame])]
        if frames:
            bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
        _render_record_frames(directory, frames, draft, prints)
    return frames


def aif_preview(path, count=8, columns=4, width=240):
    """`count` frames from the first to the last, each `width` wide, in one picture. Rendered
    fast as by look --fast, the animation itself is not rendered. Returns [width, height]."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    first, last = scene.frame_start, scene.frame_end
    count = max(1, min(count, last - first + 1))
    frames = sorted({round(first + i * (last - first) / max(1, count - 1)) for i in range(count)})
    changes = [(render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory:
        with _changed(changes + _fast_settings(scene)):
            # Named like the frames of `render`, which is what aif_sheet() takes.
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:04d}.png".format(frame)))
        return aif_sheet(directory, path, len(frames), min(columns, len(frames)), width)


def _key_range(*owners):
    """(first, last) frame of the keys of the owners, None when none of them is animated."""
    frames = []
    for owner in owners:
        for curve in _fcurves(owner) if hasattr(owner, "animation_data") else ():
            frames.extend(curve.range())
    return (min(frames), max(frames)) if frames else None


# The kinds of data `gc` counts.
_GC_KINDS = ("objects", "meshes", "curves", "materials", "textures", "images", "node_groups",
             "actions", "worlds", "lights", "cameras", "armatures", "collections", "fonts",
             "sounds", "movieclips", "particles", "grease_pencils", "pointclouds", "volumes",
             "brushes", "palettes")


def aif_gc():
    """Remove the data nothing uses (no user, no fake user), then Python's garbage. Returns one
    line: what went, by kind."""
    import gc
    kinds = [kind for kind in _GC_KINDS if hasattr(bpy.data, kind)]
    before = {kind: len(getattr(bpy.data, kind)) for kind in kinds}
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    gc.collect()
    gone = ["{:d} {:s}".format(before[kind] - len(getattr(bpy.data, kind)),
                               kind.replace("_", " "))
            for kind in kinds if before[kind] > len(getattr(bpy.data, kind))]
    return "removed " + ", ".join(gone) if gone else "nothing unused"


def aif_summary(limit=25):
    """The scene in a few short lines: frames and render settings once, then a line per name,
    with the frames of the first and the last key of what is animated. At the current frame."""
    scene = bpy.context.scene
    render = scene.render
    # Where animated objects are at this frame, not where the last key put them.
    scene.frame_set(scene.frame_current)
    size = "{:d}x{:d}".format(render.resolution_x, render.resolution_y)
    if render.resolution_percentage != 100:
        size += " at {:d}%".format(render.resolution_percentage)
    lines = ["frames {:d}-{:d} at {:s} fps, now {:d}; render {:s} {:s}; camera {:s}".format(
        scene.frame_start, scene.frame_end, _num(render.fps / render.fps_base),
        scene.frame_current, size, render.engine.replace("BLENDER_", "").lower(),
        scene.camera.name if scene.camera else "NONE")]
    # Objects that share a name up to the number are listed once.
    groups = {}
    for ob in scene.objects:
        groups.setdefault(ob.name.split(".")[0], []).append(ob)
    for name, obs in list(groups.items())[:limit]:
        ob = obs[0]
        # In the world: the location of a child is relative to its parent.
        text = "{:s} {:s} at {:s}".format(name, ob.type.lower(), _vec(ob.matrix_world.translation))
        if len(obs) > 1:
            text = "{:s} x{:d}, first {:s}".format(name, len(obs), text[len(name) + 1:])
        keys = _key_range(ob, ob.data)
        if keys:
            text += " animated " + _num(keys[0]) + (
                "" if keys[1] == keys[0] else "-" + _num(keys[1]))
        if ob.hide_render:
            text += " hidden"
        lines.append(text)
    if len(groups) > limit:
        lines.append("... and {:d} more names".format(len(groups) - limit))
    return "\n".join(lines) if groups else lines[0] + "\nno objects"


# -----------------------------------------------------------------------------
# For the command api of client.py: the Python API of the Blender that runs, looked up instead
# of remembered. Blender 5 renamed and removed much of what an agent knows from 4.x, and a step
# that fails on a wrong name costs a trace and a second try.

# An answer is cut after so many lines or characters, whichever comes first, with "N more".
# 2500 characters are about 600 tokens, about what a step that fails on a wrong name costs with
# its trace and the second try. All inputs of the Principled BSDF fit (1438); --grep narrows a
# type with more properties.
_API_LINES = 50
_API_CHARS = 2500
# Enum items shown in a list of properties, and for one property alone: all, there are 83
# modifier types.
_API_ITEMS = 10
_API_ITEMS_ONE = 120
# Types of Blender's own interface (WM_OT_, VIEW3D_PT_ ...): no code of the agent needs them.
_API_UI = re.compile(r"[A-Z0-9]+_[A-Z]{2,3}_")
# Subtypes that change what a number means, in a word. The others are said as they are.
_API_SUBTYPES = {"ANGLE": "radians", "EULER": "radians", "COLOR": "linear-color",
                 "COLOR_GAMMA": "srgb-color", "NONE": "", "UNSIGNED": "", "BYTE_STRING": ""}
# The node tree for the prefix of a node type. The other kinds are tried after it.
_API_TREES = (("ShaderNode", "ShaderNodeTree"), ("CompositorNode", "CompositorNodeTree"),
              ("TextureNode", "TextureNodeTree"), ("GeometryNode", "GeometryNodeTree"),
              ("FunctionNode", "GeometryNodeTree"))
# Node trees made for one answer by kind, removed when it is done: nothing of them stays in
# the file.
_api_trees = {}
# The types that pointers defined in Python lead to, by the pointer of the property, for one
# answer (see _api_props).
_api_targets = {}


def _api_short(text, width=90):
    """The first line of a description, cut to the width."""
    text = (text or "").strip().split("\n")[0]
    return text if len(text) <= width else text[:width - 3].rstrip() + "..."


def _api_num(value):
    """A number as short as it stays readable: 0.5, 1e-05, 3, True."""
    if isinstance(value, float):
        text = "{:.4g}".format(value)
        return "0" if text == "-0" else text
    return str(value)


def _api_literal(value):
    """A value as Python, long arrays in short: 'text', 0.5, (0, 0, 1), (0,)*16, identity."""
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, (set, frozenset)):
        return "{" + ", ".join(repr(item) for item in sorted(value)) + "}" if value else "set()"
    try:
        rows = list(value)
    except TypeError:
        return _api_num(value)
    # A matrix comes as rows.
    flat = [item for row in rows for item in (row if hasattr(row, "__iter__") else [row])]
    side = math.isqrt(len(flat))
    if len(flat) > 4 and side * side == len(flat) and flat == [
            float(i % (side + 1) == 0) for i in range(len(flat))]:
        return "identity"
    if len(flat) > 4 and len(set(flat)) == 1:
        return "({:s},)*{:d}".format(_api_num(flat[0]), len(flat))
    shown = ", ".join(_api_num(item) for item in flat[:4])
    return "(" + shown + (", ...)" if len(flat) > 4 else ",)" if len(flat) == 1 else ")")


def _api_join(items):
    """Enum items in braces: {A B C}, quoted when one has a space ('AgX - Punchy')."""
    if any(" " in item for item in items):
        return "{" + ", ".join(repr(item) for item in items) + "}"
    return "{" + " ".join(items) + "}"


def _api_props(rna):
    """The properties of a type that can be read without harm: not rna_type, and of the
    pointers that an add-on defined in Python only those whose type Blender still has.

    An add-on that is turned off, or registers its types again when a file is read, leaves such
    a pointer to the freed type: reading its fixed_type ends Blender (WindowManager.addon_tags
    of the extensions). Its type is taken from its definition in Python instead."""
    cls = getattr(bpy.types, rna.identifier, None)
    props = []
    for prop in rna.properties:
        if prop.identifier == "rna_type":
            continue
        if getattr(prop, "is_runtime", False) and prop.type in ('POINTER', 'COLLECTION'):
            kind = None
            for klass in cls.__mro__ if cls is not None else ():
                found = vars(klass).get(prop.identifier) or vars(klass).get(
                    "__annotations__", {}).get(prop.identifier)
                kind = getattr(found, "keywords", {}).get("type")
                if kind is not None:
                    break
            if not getattr(kind, "is_registered", False):
                continue
            _api_targets[prop.as_pointer()] = kind.bl_rna
        props.append(prop)
    return props


def _api_fixed(prop):
    """The type a pointer or collection leads to, None if it is not known."""
    if getattr(prop, "is_runtime", False):
        return _api_targets.get(prop.as_pointer())
    return prop.fixed_type


def _api_type(prop):
    """What a property holds: bool, float[3] radians, enum, Object, FCurve[]."""
    kind = prop.type
    if kind in ('POINTER', 'COLLECTION'):
        target = _api_fixed(prop)
        return (target.identifier if target else "struct") + ("[]" if kind == 'COLLECTION' else "")
    if kind == 'ENUM':
        return "set" if prop.is_enum_flag else "enum"
    text = {"BOOLEAN": "bool", "INT": "int", "FLOAT": "float", "STRING": "str"}.get(
        kind, kind.lower())
    if kind != 'STRING' and getattr(prop, "is_array", prop.array_length > 0):
        sizes = [size for size in prop.array_dimensions if size] or [prop.array_length or ""]
        text += "".join("[{}]".format(size) for size in sizes)
    subtype = _API_SUBTYPES.get(prop.subtype, prop.subtype.lower())
    return text + (" " + subtype if subtype else "")


def _api_range(prop):
    """' 0..1', ' >=0' or '': the limits Blender holds a number to."""
    if prop.type not in ('INT', 'FLOAT'):
        return ""
    # The limits of the type itself say nothing.
    big = 2 ** 31 - 1 if prop.type == 'INT' else 1e38
    low = prop.hard_min if prop.hard_min > -big else None
    high = prop.hard_max if prop.hard_max < big else None
    if low is not None and high is not None:
        return " {:s}..{:s}".format(_api_num(low), _api_num(high))
    if low is not None:
        return " >=" + _api_num(low)
    return " <=" + _api_num(high) if high is not None else ""


def _api_deprecated(prop, short=False):
    """' DEPRECATED since 5.0, removed in 6.0: what to use instead', '' for a property that is
    not. Blender 5 says so in its RNA, older ones do not."""
    if not getattr(prop, "is_deprecated", False):
        return ""
    if short:
        return " DEPRECATED"
    since, gone = (".".join(str(number) for number in tuple(version)[:2]) for version in (
        prop.deprecated_version, prop.deprecated_removal_version))
    return " DEPRECATED since {:s}, removed in {:s}: {:s}".format(
        since, gone, _api_short(prop.deprecated_note, 70))


def _api_live_items(owner, name, flag=False, call=None):
    """The enum items that work on a live struct. Blender fills some lists in only when it is
    asked with a context: bl_rna names EEVEE alone as RenderSettings.engine. A value that is no
    item is refused with all items in the message, and nothing changes. None if that fails.
    `call`: instead of setting owner.name, call it with the value that is no item."""
    import ast
    import warnings
    bad = {"__aif__"} if flag else "__aif__"
    try:
        with warnings.catch_warnings():
            # Of a deprecated property: the agent asked about it, it did not use it.
            warnings.simplefilter("ignore")
            if call is None:
                setattr(owner, name, bad)
            else:
                call(bad)
    except (TypeError, ValueError) as ex:
        # Only the refusal of this value lists the items of this property.
        match = re.search(r"__aif__.* not found in (\(.*\))", str(ex))
        try:
            items = ast.literal_eval(match.group(1)) if match else None
        except (ValueError, SyntaxError):
            items = None
        if items is not None:
            # One item comes without a comma: ('VIEWER').
            return [items] if isinstance(items, str) else list(items)
    except Exception:  # noqa: BLE001, a struct that refuses in another way has no list for us
        pass
    return None


def _api_call_items(owner, func, param):
    """The items of an enum parameter of a function that work, from a call that Blender refuses
    before the function runs: the parameter gets a value that is no item, the required ones
    before it stand-ins of their type."""
    method = getattr(owner, func.identifier, None) if owner is not None else None
    if method is None or not func.use_self:
        return None
    values = {}
    for other in func.parameters:
        if other.identifier == param.identifier:
            break
        if other.is_output or not other.is_required:
            continue
        if other.type == 'ENUM':
            value = set() if other.is_enum_flag else next(
                (item.identifier for item in other.enum_items), None)
        else:
            value = {"STRING": "", "INT": 0, "FLOAT": 0.0, "BOOLEAN": False}.get(other.type)
        if value is None:
            # A pointer: no stand-in that would not do something.
            return None
        if getattr(other, "is_array", False) and other.array_length:
            value = [value] * other.array_length
        values[other.identifier] = value
    return _api_live_items(None, None, param.is_enum_flag, lambda bad: method(
        **values, **{param.identifier: bad}))


def _api_items(prop, owner, limit):
    """(' {A B C}', items): the enum items of a property, those that work on the live struct
    when there is one, and the ones that need other settings of it."""
    static = [item.identifier for item in prop.enum_items]
    live = None
    if owner is not None and not prop.is_readonly:
        live = _api_live_items(owner, prop.identifier, prop.is_enum_flag)
    items = live or static
    # A list of one item (DEFAULT, NONE) stands in for one that Blender fills in when asked.
    other = [item for item in static if item not in items] if live and len(static) > 1 else []
    text = " " + _api_join(items[:limit])
    if len(items) > limit:
        text = text[:-1] + " +{:d} more}}".format(len(items) - limit)
    if other and limit < _API_ITEMS_ONE:
        text += " (+{:d} with other settings)".format(len(other))
    elif other:
        text += " (with other settings: {:s}{:s})".format(
            " ".join(other[:limit]), " ..." if len(other) > limit else "")
    return text, items


def _api_value(prop, value):
    """' =value' of a property: an enum item as it is, else Python."""
    if prop.type == 'ENUM' and isinstance(value, str) and " " not in value:
        return " =" + value if value else ""
    return " =" + _api_literal(value)


def _api_default(prop, items=None):
    """' =value' of a property that can be set, '' when it has none worth saying."""
    if prop.is_readonly or prop.type in ('POINTER', 'COLLECTION'):
        return ""
    if prop.type == 'ENUM':
        if prop.is_enum_flag:
            return _api_value(prop, set(prop.default_flag)) if prop.default_flag else ""
        # The default of a list that Blender fills in can be no item of it.
        value = prop.default
        return _api_value(prop, value) if value and (items is None or value in items) else ""
    if prop.type == 'STRING':
        return " =" + repr(prop.default) if prop.default else ""
    if getattr(prop, "is_array", prop.array_length > 0):
        return " =" + _api_literal(prop.default_array)
    return " =" + _api_num(prop.default)


def _api_prop(prop, live, one=False, fresh=None):
    """One line on a property: name: type {items} =default range ro DEPRECATED.

    live(): a struct of the type that exists, or None, for enum items Blender fills in when
    asked. fresh: a struct just made, its values are the defaults (those of a node can be other
    than the ones RNA names). one: the property alone, with all its items."""
    text = prop.identifier + ": " + _api_type(prop)
    items = None
    if prop.type == 'ENUM':
        listed, items = _api_items(prop, live() if not prop.is_readonly else None,
                                   _API_ITEMS_ONE if one else _API_ITEMS)
        text += listed
    elif prop.type == 'COLLECTION' and prop.srna is not None and len(prop.srna.functions):
        # What adds to the collection and removes from it: new() of fcurves.
        text += " (" + " ".join(func.identifier for func in prop.srna.functions) + ")"
    if fresh is not None and not prop.is_readonly and prop.type not in ('POINTER', 'COLLECTION'):
        text += _api_value(prop, getattr(fresh, prop.identifier))
    else:
        text += _api_default(prop, items)
    text += _api_range(prop)
    if prop.is_readonly and prop.type != 'COLLECTION':
        text += " ro"
    return text + _api_deprecated(prop)


def _api_param(param, items):
    """'name' of a required parameter, 'name=default' of another one."""
    name = param.identifier
    if param.is_required:
        return name
    if param.type in ('POINTER', 'COLLECTION'):
        return name + "=None"
    if param.type == 'STRING':
        return name + "=" + repr(param.default)
    default = _api_default(param, items)
    return name + ("=" + default[2:] if default else "")


def _api_signature(func, live, enums=None):
    """'new(data_path, index=0) -> FCurve' of an RNA function. enums gets (name, items) of its
    enum parameters, the items that work on the live struct when there is one."""
    args, outputs = [], []
    for param in func.parameters:
        if param.is_output:
            outputs.append(_api_type(param))
            continue
        items = None
        if param.type == 'ENUM':
            items = _api_call_items(live(), func, param) or [
                item.identifier for item in param.enum_items]
            if enums is not None:
                enums.append((param.identifier, items))
        args.append(_api_param(param, items))
    text = func.identifier + "(" + ", ".join(args) + ")"
    if outputs:
        text += " -> " + ", ".join(outputs)
    return text + ("" if func.use_self else " (of the class)")


def _api_python(cls, rna, inherited=False):
    """[(name, line)] of what Blender's own Python adds to a type, which RNA does not list:
    Mesh.from_pydata(), Object.children. inherited: of its base types too."""
    import inspect
    known = {prop.identifier for prop in rna.properties} | {
        func.identifier for func in rna.functions} | {"bl_rna"}
    found = []
    for klass in cls.__mro__ if inherited else (cls,):
        if klass is bpy.types.bpy_struct or klass is object:
            break
        for name, value in vars(klass).items():
            if name.startswith("_") or name in known or name in dict(found):
                continue
            if isinstance(value, (staticmethod, classmethod)):
                value = value.__func__
            if inspect.isfunction(value):
                try:
                    signature = re.sub(r"^\((self|cls)(, )?", "(", str(inspect.signature(value)))
                except (TypeError, ValueError):
                    signature = "(...)"
                found.append((name, name + signature))
            elif isinstance(value, property):
                found.append((name, name + ": python" + (" ro" if value.fset is None else "")))
    return found


def _api_match(grep, *names):
    """True when a name has the text, "emission color" matches emission_color too."""
    texts = {grep, grep.replace(" ", "_")}
    return any(text in name.lower() for name in names if name for text in texts)


def _api_lazy(find):
    """find() once, when it is asked for, then its value again."""
    found = []

    def get():
        if not found:
            found.append(find())
        return found[0]
    return get


def _api_tree(kind):
    """A node tree of the kind for this answer only, removed when it is done."""
    if kind not in _api_trees:
        _api_trees[kind] = bpy.data.node_groups.new(".aif-api", kind)
    return _api_trees[kind]


def _api_ids():
    """The data-blocks of the file, as their pointers."""
    return {block.as_pointer() for prop in bpy.data.bl_rna.properties
            if prop.type == 'COLLECTION' for block in getattr(bpy.data, prop.identifier)}


def _api_cleanup(before):
    """Remove the trees of this answer and what their nodes added (String to Curves loads a
    font): every data-block that was not there before."""
    _api_targets.clear()
    while _api_trees:
        bpy.data.node_groups.remove(_api_trees.popitem()[1])
    added = [block for prop in bpy.data.bl_rna.properties if prop.type == 'COLLECTION'
             for block in getattr(bpy.data, prop.identifier) if block.as_pointer() not in before]
    if added:
        bpy.data.batch_remove(set(added))


def _api_instance(rna):
    """A struct of the type that exists in the file, for the enum items that work on it. None
    if none is found. Searched along pointers from the scene and the first item of each kind of
    data; for the types of nodes from a geometry node tree of its own, which takes every kind
    of socket."""
    cls = getattr(bpy.types, rna.identifier, None)
    if cls is None:
        return None
    roots = []
    if "Node" in rna.identifier:
        tree = _api_tree("GeometryNodeTree")
        tree.interface.new_socket("Value", in_out='INPUT', socket_type='NodeSocketFloat')
        tree.nodes.new("GeometryNodeSetPosition")
        roots.append(tree)
    context = bpy.context
    roots += [context.scene, context.view_layer, context.preferences]
    for prop in bpy.data.bl_rna.properties:
        data = getattr(bpy.data, prop.identifier) if prop.type == 'COLLECTION' else None
        if data is not None and len(data):
            roots.append(data[0])
    queue, seen = [root for root in roots if root is not None], set()
    old = bpy.app.version < (5, 0, 0)
    while queue:
        item = queue.pop(0)
        if isinstance(item, cls):
            return item
        kind = item.bl_rna.identifier
        if kind in seen or old and isinstance(item, bpy.types.Paint):
            # Before Blender 5 the paint settings of a mode not used yet (UvSculpt.palette in
            # 4.2) hold pointers whose reading crashes Blender.
            continue
        seen.add(kind)
        for prop in _api_props(item.bl_rna):
            target = _api_fixed(prop) if prop.type in ('POINTER', 'COLLECTION') else None
            target = target.identifier if target is not None else ""
            # The depsgraph makes what it lists when asked, and deprecated ones warn.
            if not target or target.startswith("Depsgraph") or getattr(
                    prop, "is_deprecated", False):
                continue
            try:
                value = getattr(item, prop.identifier)
                if prop.type == 'COLLECTION':
                    value = value[0] if len(value) else None
            except Exception:  # noqa: BLE001, a pointer that can not be read leads nowhere
                continue
            if isinstance(value, bpy.types.bpy_struct):
                queue.append(value)
    return None


def _api_type_names():
    """The names of the types in bpy.types that code uses, not those of the interface."""
    return [name for name in dir(bpy.types) if not name.startswith("_") and not
            _API_UI.match(name) and hasattr(getattr(bpy.types, name), "bl_rna")]


def _api_op_names():
    return [module + "." + name for module in dir(bpy.ops)
            for name in dir(getattr(bpy.ops, module))]


def _api_close(word, names, limit=4):
    """', close: A B' with names like the word: the same but for case, those that have it in
    them (shortest first), the most alike. '' when none comes close."""
    import difflib
    lower = word.lower()
    by_case = {}
    for name in names:
        by_case.setdefault(name.lower(), name)
    found = [by_case[lower]] if lower in by_case else []
    found += sorted((name for name in by_case.values() if lower in name.lower()), key=len)
    found += [by_case[name] for name in difflib.get_close_matches(lower, list(by_case), limit)]
    found = list(dict.fromkeys(found))[:limit]
    return ", close: " + " ".join(found) if found else ""


def _api_find_type(name):
    """The RNA of the type of that name, or of the only one that has it but for case."""
    cls = getattr(bpy.types, name, None)
    if cls is None or not hasattr(cls, "bl_rna"):
        same = [other for other in _api_type_names() if other.lower() == name.lower()]
        cls = getattr(bpy.types, same[0]) if len(same) == 1 else None
    return cls.bl_rna if cls is not None else None


def _api_operator(name):
    """bpy.ops.module.name of 'module.name', None if Blender has no such operator. bpy.ops
    makes a wrapper for any name, only its listing says which exist."""
    module, _dot, function = name.partition(".")
    if not function or module not in dir(bpy.ops):
        return None
    ops = getattr(bpy.ops, module)
    return getattr(ops, function) if function in dir(ops) else None


def _api_title(rna, path=None):
    """'Scene(ID): description' of a type, 'Scene.eevee -> SceneEEVEE: ...' when the agent came
    by a pointer."""
    text = (path + " -> " if path else "") + rna.identifier
    if rna.base is not None:
        text += "(" + rna.base.identifier + ")"
    description = _api_short(rna.description, 80)
    return text + (": " + description if description else "")


def _api_struct(rna, live, grep, title, fresh=None):
    """(lines, tail) on a type: its own properties and functions, one tail line for what it
    inherits. With grep those with the text in their name, inherited or not. fresh: a struct of
    the type just made, whose values are the defaults."""
    cls = getattr(bpy.types, rna.identifier, None)
    base = None if grep else rna.base
    props = [prop for prop in _api_props(rna) if not (base and prop.identifier in base.properties)]
    funcs = [func for func in rna.functions if not (base and func.identifier in base.functions)]
    if fresh is not None:
        # Of a node only what code calls on it, not input_template() of its class.
        funcs = [func for func in funcs if func.use_self]
    python = _api_python(cls, rna, inherited=bool(grep)) if cls is not None else []
    if grep:
        props = [prop for prop in props if _api_match(grep, prop.identifier, prop.name)]
        funcs = [func for func in funcs if _api_match(grep, func.identifier)]
        python = [entry for entry in python if _api_match(grep, entry[0])]
    lines = [title]
    for prop in props:
        lines.append(_api_prop(prop, live, one=bool(grep) and len(props) <= 3, fresh=fresh))
        if grep and len(props) <= 3 and prop.description:
            # A few found: what they are for is worth its characters.
            lines.append("  " + _api_short(prop.description, 120))
    lines += [_api_signature(func, live) for func in funcs] + [line for _name, line in python]
    tail = []
    if base is not None:
        count = len([prop for prop in base.properties if prop.identifier != "rna_type"])
        tail.append("+ {:d} props, {:d} functions of {:s}: api {:s}".format(
            count, len(base.functions), base.identifier, base.identifier))
    return lines, tail


def _api_sockets(sockets, grep):
    """A line per socket: name: type =default, 'off' when its node does not use it now. With
    their index when names repeat (the inputs of Math are all Value)."""
    names = [socket.name for socket in sockets]
    numbered = len(set(names)) < len(names)
    lines = []
    for index, socket in enumerate(sockets):
        if grep and not _api_match(grep, socket.name, socket.identifier):
            continue
        kind = socket.bl_idname.replace("NodeSocket", "", 1) or socket.type.lower()
        text = ("[{:d}] ".format(index) if numbered else "") + socket.name + ": " + kind
        if socket.type == 'MENU':
            # Its items are those of the node, set by name: inputs["Type"].default_value = "Bloom".
            items = _api_live_items(socket, "default_value")
            text += " " + _api_join(items) if items else ""
        value = getattr(socket, "default_value", None)
        if value is not None and not isinstance(value, bpy.types.bpy_struct):
            text += " =" + _api_literal(value)
        if not socket.enabled:
            text += " off"
        lines.append(text)
    return lines


def _api_node(rna):
    """A new node of the type in a tree of this answer, None for a type that is no node of its
    own (ShaderNode) or fits no tree."""
    name = rna.identifier
    kinds = [tree for prefix, tree in _API_TREES if name.startswith(prefix)]
    for kind in dict.fromkeys(kinds + [tree for _prefix, tree in _API_TREES]):
        try:
            return _api_tree(kind).nodes.new(name)
        except RuntimeError as ex:
            if "undefined" in str(ex):
                return None
    return None


def _api_node_lines(rna, node, grep):
    """(lines, tail) on a node type: its settings with the values a new node has (RNA can name
    other defaults), its inputs and outputs as a new node has them."""
    title = '{:s}({:s}) "{:s}": {:s}'.format(rna.identifier, rna.base.identifier, rna.name,
                                             _api_short(rna.description, 70))
    lines, tail = _api_struct(rna, lambda: node, grep, title, fresh=node)
    inputs, outputs = _api_sockets(node.inputs, grep), _api_sockets(node.outputs, grep)
    lines += (["inputs:"] + inputs if inputs else []) + (["outputs:"] + outputs if outputs else [])
    return lines, tail


def _api_one(rna, prop, live):
    """Lines on one property: all its items, what it is for; of a collection what adds to it."""
    lines = [rna.identifier + "." + _api_prop(prop, live, one=True)]
    if prop.description:
        lines.append("  " + _api_short(prop.description, 200))
    if prop.type == 'COLLECTION':
        owner = live()
        items = getattr(owner, prop.identifier, None) if owner is not None else None
        for func in prop.srna.functions if prop.srna is not None else ():
            lines += _api_function(func, lambda: items, prop.identifier + ".")
        if _api_fixed(prop) is not None:
            lines.append("  items: api " + _api_fixed(prop).identifier)
    return lines


def _api_function(func, live, prefix):
    """Lines on one RNA function: its call, what it does, the items of its enum parameters."""
    enums = []
    lines = [prefix + _api_signature(func, live, enums)]
    if func.description:
        lines.append("  " + _api_short(func.description, 200))
    for name, items in enums:
        lines.append("  {:s}: {:s}".format(name, _api_join(items[:_API_ITEMS_ONE])))
    return lines


def _api_python_one(cls, name, prefix):
    """Lines on a method or property of Blender's own Python, its doc in short."""
    import inspect
    for klass in cls.__mro__:
        if name in vars(klass) and hasattr(klass, "bl_rna"):
            value = vars(klass)[name]
            line = dict(_api_python(klass, klass.bl_rna)).get(name, name)
            doc = inspect.getdoc(getattr(value, "__func__", value)) or ""
            return [prefix + line] + (["  " + _api_short(doc, 200)] if doc else [])
    return None


def _api_path(path, grep):
    """(found, lines, tail) for TYPE.prop.prop: a type, the type a pointer leads to, one
    property or one function. bpy.context. and bpy.data. go by what is there now."""
    parts = path.split(".")
    if parts[0] == "bpy" and len(parts) > 1 and parts[1] in ("context", "data"):
        owner = getattr(bpy, parts[1])
        rna, parts = owner.bl_rna, parts[2:]
    else:
        owner = None
        rna = _api_find_type(parts[0])
        if rna is None:
            return False, ["no type {:s}{:s}; api find TEXT searches names".format(
                parts[0], _api_close(parts[0], _api_type_names()))], []
        parts = parts[1:]
    title = None
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        live = _api_lazy(lambda rna=rna, owner=owner: owner if owner is not None else
                         _api_instance(rna))
        prop = next((prop for prop in _api_props(rna) if prop.identifier == part), None)
        cls = getattr(bpy.types, rna.identifier, None)
        if prop is None:
            func = rna.functions.get(part)
            if func is not None and last:
                return True, _api_function(func, live, rna.identifier + "."), []
            python = _api_python_one(cls, part, rna.identifier + ".") if cls else None
            if python is not None and last:
                return True, python, []
            # bpy.context.object is no property of the context, it is there all the same.
            value = getattr(owner, part, None) if owner is not None else None
            if isinstance(value, bpy.types.bpy_struct):
                rna, owner = value.bl_rna, value
                continue
            if owner is not None and value is None and hasattr(owner, part):
                return False, ["{:s}.{:s} is None now".format(rna.identifier, part)], []
            names = [prop.identifier for prop in rna.properties] + [
                func.identifier for func in rna.functions] + (
                [name for name, _line in _api_python(cls, rna, True)] if cls else [])
            return False, ["no {:s}.{:s}{:s}".format(rna.identifier, part, _api_close(
                part, names))], []
        if prop.type == 'POINTER' or prop.type == 'COLLECTION' and not last:
            if owner is not None:
                owner = getattr(owner, part, None)
                if prop.type == 'COLLECTION':
                    owner = owner[0] if owner is not None and len(owner) else None
            if last:
                title = rna.identifier + "." + part + _api_deprecated(prop)
            # What is there now can be more than the type says: Object.data is a Mesh.
            rna = owner.bl_rna if isinstance(owner, bpy.types.bpy_struct) else _api_fixed(prop)
            if rna is None:
                return False, ["{:s} leads to no type".format(part)], []
            continue
        if not last:
            return False, ["{:s}.{:s} is {:s}, it has no {:s}".format(
                rna.identifier, part, _api_type(prop), parts[index + 1])], []
        return True, _api_one(rna, prop, live), []
    live = _api_lazy(lambda: owner if owner is not None else _api_instance(rna))
    cls = getattr(bpy.types, rna.identifier, None)
    if title is None and cls is not None and issubclass(cls, bpy.types.Node):
        node = _api_node(rna)
        if node is not None:
            return (True, *_api_node_lines(rna, node, grep))
    return (True, *_api_struct(rna, live, grep, _api_title(rna, title)))


def _api_poll(op):
    """Why the operator does not run where `run` runs code, as Blender says when it is called.
    A made-up keyword makes the call fail before the operator runs even when its poll passes
    this time: nothing is done."""
    try:
        op(aif_no_such_property=True)
    except RuntimeError as ex:
        match = re.search(r"\.poll\(\) (.+)", str(ex))
        if match:
            return re.sub(r"^failed, ", "", match.group(1).strip())
    except Exception:  # noqa: BLE001, it has no message for us
        pass
    return "context is incorrect"


def _api_op(name, grep):
    """(found, lines, tail) on an operator: its parameters, without those of the file browser
    that Blender hides (filter_glob ...), and why it does not run here if it does not."""
    name = re.sub(r"^bpy\.ops\.|\(.*\)$", "", name.strip())
    if not name:
        return False, ["api op MODULE.NAME, as wm.obj_export"], []
    op = _api_operator(name)
    if op is None:
        return False, ["no op {:s}{:s}".format(name, _api_close(name, _api_op_names()))], []
    rna = op.get_rna_type()
    title = op.idname_py() + ": " + _api_short(rna.description, 80)
    if not op.poll():
        title += "; poll fails here: " + _api_poll(op)
    # The parameters as a struct, for the enum items that work: its last used values.
    last = _api_lazy(lambda: bpy.context.window_manager.operator_properties_last(
        op.idname_py()))
    props = [prop for prop in _api_props(rna) if not prop.is_hidden and (
        not grep or _api_match(grep, prop.identifier, prop.name))]
    lines = [title]
    for prop in props:
        # A few: all their items and what they are for.
        lines.append(_api_prop(prop, last, one=len(props) <= 3))
        if len(props) <= 3 and prop.description:
            lines.append("  " + _api_short(prop.description, 120))
    if not props:
        lines.append("nothing with {:s} in its name".format(grep) if grep else "no parameters")
    return True, lines, []


def _api_new_nodes():
    """(type name, node) of a new node of every node type, each removed after it was used."""
    for name in _api_type_names():
        cls = getattr(bpy.types, name)
        node = _api_node(cls.bl_rna) if issubclass(cls, bpy.types.Node) else None
        if node is not None:
            yield name, node
            node.id_data.nodes.remove(node)


def _api_find(text):
    """(found, lines, tail): the properties, sockets of nodes, functions, types and operators
    with the text in their name. The same name first, then those that start with it. A property
    is named where it is defined, not again in every type that inherits it."""
    word = text.strip().lower().replace(" ", "_")
    if not word:
        return False, ["api find TEXT: names of properties, sockets, types and ops with TEXT"], []
    hits, names = [], set()

    def hit(full, short, kind, line):
        """A hit when the name has the word; line() makes its line only then."""
        # Type.name with a dot in the text, else the name alone: fcurves is no hit in
        # FCurveSample.co.
        name = (full if "." in word else short).lower().replace(" ", "_")
        names.add(short)
        if word in name:
            hits.append((0 if word == name else 1 if name.startswith(word) else 2, kind, line()))

    for type_name in _api_type_names():
        cls = getattr(bpy.types, type_name)
        rna = cls.bl_rna
        base = rna.base
        hit(type_name, type_name, 3, lambda: "type " + type_name)
        for prop in _api_props(rna):
            if not (base and prop.identifier in base.properties):
                full = type_name + "." + prop.identifier
                hit(full, prop.identifier, 0, lambda: full + ": " + _api_type(prop) +
                    _api_deprecated(prop, True))
        for func in rna.functions:
            if base is None or func.identifier not in base.functions:
                full = type_name + "." + func.identifier
                hit(full, func.identifier, 2, lambda: full + "()")
        for name, _line in _api_python(cls, rna):
            full = type_name + "." + name
            hit(full, name, 2, lambda: full + " (python)")
    # The names of sockets are what code of the agent gets wrong most: Emission Color.
    for type_name, node in _api_new_nodes():
        for side, sockets in (("input", node.inputs), ("output", node.outputs)):
            for socket in sockets:
                hit(type_name + "." + socket.name, socket.name, 1, lambda: "{:s} {:s} {:s}: {:s}"
                    .format(type_name, side, socket.name,
                            socket.bl_idname.replace("NodeSocket", "", 1)))
    for name in _api_op_names():
        hit(name, name.split(".")[1], 4, lambda: "op " + name)
    if not hits:
        return False, ["nothing has {:s} in its name{:s}".format(
            text.strip(), _api_close(word, sorted(names)))], []
    return True, list(dict.fromkeys(line for _rank, _kind, line in sorted(hits))), []


def _api_cut(lines, tail, full, limit, hint):
    """The lines as one text, cut after `limit` lines or _API_CHARS characters, with how many
    lines were left out. The tail lines come last, always."""
    if full:
        return "\n".join(lines + tail)
    kept, size = [], sum(len(line) + 1 for line in tail)
    for line in lines:
        if len(kept) >= limit or size + len(line) > _API_CHARS:
            break
        kept.append(line)
        size += len(line) + 1
    if len(kept) < len(lines):
        kept.append("... {:d} more lines: {:s}".format(len(lines) - len(kept), hint))
    return "\n".join(kept + tail)


def aif_api(words, grep=None, full=False):
    """The answer of `client.py api`: [found, text].

    words: [TYPE.PROP], [node type], ["op", "module.name"] or ["find", TEXT ...]."""
    words = [word for word in words if word]
    grep = grep.strip().lower() if grep else None
    limit, hint = _API_LINES, "--grep TEXT or --full"
    before = _api_ids()
    try:
        if not words:
            found, lines, tail = False, ["api TYPE[.PROP], api op MODULE.NAME, api find TEXT"], []
        elif words[0] == "find":
            found, lines, tail = _api_find(" ".join(words[1:]))
            limit, hint = 30, "a longer TEXT, or --full"
        elif words[0] == "op":
            found, lines, tail = _api_op(" ".join(words[1:]), grep)
        elif words[0].startswith("bpy.ops.") or _api_operator(words[0]) is not None:
            found, lines, tail = _api_op(words[0], grep)
        else:
            path = ".".join(words)
            path = path[len("bpy.types."):] if path.startswith("bpy.types.") else path
            found, lines, tail = _api_path(path, grep)
        return [found, _api_cut(lines, tail, full, limit, hint)]
    finally:
        _api_cleanup(before)
