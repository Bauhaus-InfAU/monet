# Layers for Photoshop

```
monet layers --image pond --version v7 --mode split --layer "buildings=the timber buildings on the left" --layer "people=the two walking people with their soft shadows" --layer "track=the elevated track with its column and the shadow it casts on the path"
monet layers --image pond --version v7 --mode extract --layer "ladder=the ladder leaning on the wall" --layer "sacks=the stacked sacks"
```

| Way | When | Result | Cost |
|---|---|---|---|
| `--mode split` | Things should be moved | 2 to 5 objects and the background with its gaps filled | 5 cents per layer, background included, plus up to 8 |
| `--mode extract` | Single objects | One transparent picture per object, no background | 5 cents per object plus up to 8 |

1. **Order from back to front.** The first layer lies furthest back.
2. **Name the shadow with its object:** "the column with its shadow on the path". Otherwise it stays in the background.
3. **Say the names and the price** before starting. From 5 layers on the script asks for a yes.
4. **One of several similar things,** such as one person of five: the user marks it on a copy. Give that copy with `--marked`, when extracting.
5. **Small objects and 4K pictures:** `--area` sends only a part, so the object keeps more detail.
6. **For an existing Photoshop file** use `--canvas` with its width and height in pixels. The proportions have to match.

Afterwards open the sheet that the answer names. Look for neighbours that came along, missing parts and empty layers. Then tell the user

- how much of the stacked picture differs visibly from the version (`changed_percent`),
- what came along with the wrong layer,
- that everything hidden before, such as the meadow behind a building, is invented.

If one layer is poor, extract that object alone with `--area`.
