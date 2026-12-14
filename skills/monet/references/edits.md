# Editing one area

Outside the mask every pixel stays exactly as it was. That makes edits the normal way to continue with an image the user likes.

```
monet mask --image pond --version v7 --shape "0.42,0.61 0.55,0.61 0.55,0.72 0.42,0.72"
monet edit --image pond --version v7 --mask "monet/pond/_work/mask_v7.png" --text "The pale path and the meadow behind it continue, with the same light." --note "without the bench"
```

1. **Find the area** from the user's marks or words. Open the version and give the corners as fractions of width and height. Give `--shape` several times for several areas.
2. **Open the preview** that `mask` names, every time, before anything is sent. The mask has to
   - cover the whole thing that changes, with its shadow and reflection, and a little around it,
   - leave out completely whatever stays. A mask that cuts through a person or a rock removes the half inside it. If that cannot be avoided, take the whole thing into the mask and describe it in the text.
3. **Show the preview to the user once** and wait for their answer. After that, small corrections of the same area need no new question.
4. **Text:** describe what the area looks like afterwards, including everything inside the mask that stays. To remove something, describe what continues in its place. Leave light directions out, the model takes them from the picture.
5. **Afterwards** compare the area with the version before. Look along the edge for a seam and for anything that is cut off or missing.

`--ref` works for materials and objects, such as `--ref "object=trolley:the trolley on the path"`.

After five edits in a row, suggest finishing in Photoshop or starting fresh from the view.

A change to the whole picture, such as light, weather or season, is an adjustment (`make --version`), and an image gets only one. A second attempt starts from the same image as the first. `--allow-second-adjustment` is for a user who knows this and still wants it.
