# Styles

A style picture shows how something is drawn, painted or photographed. Close-ups of its marks decide whether the result looks painted or only coloured.

```
monet add-ref --file "reference.jpg" --name dry-brush --purpose style --painted --closeup leaves=0.05,0.1,0.2,0.15 --closeup sky=0.5,0.02,0.25,0.15 --closeup ground=0.3,0.8,0.25,0.15
monet make --image pond --ref style=dry-brush
```

1. Look at the whole picture. Choose 3 to 5 areas with clearly different marks, such as leaves, sky, ground, a facade. Take the areas at full size, each about a fifth of the width.
2. Leave recognisable things out of the close-ups. A branch or a figure can turn up in the result.
3. Use `--painted` for painted and drawn styles. The design then keeps its layout and proportions, but the brush may break the edges. Leave it out for photographs. Without a style picture, `--painted` can be given to `make`.
4. Describe the marks in the brief under "Look", for each kind of area: "Leaves in short, dry, separate strokes. Sky in broad, broken, horizontal strokes with the ground showing through."
5. Start from a plain view, not from a realistic rendering. Painting over a realistic picture only softens it.

Clouds are copied easily. If they should differ from the reference, describe the sky of this picture in the brief.
