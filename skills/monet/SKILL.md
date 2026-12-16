---
name: monet
description: Turns model views such as Rhino captures into architectural images with Google Gemini, and edits, upscales or splits them into layers. Use when the user asks to render, visualise or restyle an architectural view, or to change an image monet made. Not for rule-based massing, plans, dimensioned drawings or diagrams.
argument-hint: "[what to make, such as: latest screenshot, rainy November evening]"
---

# Monet

The user describes a picture in normal words. You write a short brief, the script makes the images, you look at them and say what you see. The user never has to approve prompt text before seeing a picture.

## Calling the script

In this text `monet <command> ...` stands for:

    python "${CLAUDE_SKILL_DIR}/scripts/run.py" --data "${CLAUDE_PLUGIN_DATA}" <command> --monet "<monet folder>" ...

- Where `python` is missing, use `python3`, or `py -3` on Windows. Allow 10 minutes per call. The first call sets monet up and takes a minute or two.
- Start runs of more than 4 images, layers and 8K in the background and wait for their end. A run that is cut off in the middle may already be paid.
- The monet folder is called `monet` and lies in the project. Use an existing one if there is one, otherwise create it in the project's main folder.
- The last line of an answer is JSON. The lines above it are for people. Without JSON, monet did not start, and the text says why.

| Exit code | Meaning | What you do |
|---|---|---|
| 0 | Done | Go on |
| 1 | A fault in monet itself | Show the message. Look at `list` before anything else |
| 2 | Something is missing or not possible. Nothing was sent, nothing was paid | Put it right. If only the user can, tell them |
| 3 | This run costs enough to ask first | Tell the user the price and what they get. After their yes, repeat with `--approved` and the amount they agreed to |
| 4 | Google did not deliver | Show the message. Images made before the error are listed and kept. Ask before trying again |
| 5 | Paid, but something went wrong afterwards | Do not run it again. Show the images that were made, the files under `kept` and the cost. Then ask how to go on |

`--approved` always repeats an amount the user said yes to in this conversation.

## Starting

```
monet check
monet latest --folder "captures"
monet new --image pond-portrait --view "captures/pond.png"
monet make --image pond-portrait --estimate
monet make --image pond-portrait
```

1. `check` says whether there is a key and a `_shared/project.md`. Without a key, read `references/setup.md`, explain the two steps and stop.
2. **Project.** If `project.md` is missing, ask one question: what are the images for? Write the answer into `_shared/project.md` together with the screenshot folder. Facts about the design and house rules go there too, as you learn them.
3. **View.** If the user gave no file, take the newest capture with `latest` and say which one it is. Ask if it is older than 24 hours or if pictures were found in more than one folder.
4. **Name.** Choose a short one, such as `pond-portrait`, and mention it.
5. **Brief.** Write it into `brief.md`, above the line `<!-- history, written by monet -->`. `--estimate` gives the price and sends nothing.
6. **Make.** Two variants, unless the user wants another number. The description of every paid call is what the user sees while it runs, so it names the number, the size and the price: `Make: 2 images at 2K, about 14 cents`. `--estimate` returns this line as `next`.
7. **Show the images** with the brief in two or three lines, the capture you used, what you notice and the actual cost.

Without a view, use `new` with `--ratio` (4:3 if the user says nothing). For a new capture of the same view use `set-view`.

## Steering

If the user names an image they like, work from that image. If not, change the brief and make a new version from the view.

| The user says | What it is | Command |
|---|---|---|
| "again", "more variants" | Same brief, new versions | `make` |
| "warmer light", "more rain" | New version from the view | change the brief, then `make` |
| "I like v7, but with warmer light" | Adjust the whole image, once | `make --version v7 --text "Task: ..."` |
| "remove the bench, keep everything else" | Edit one area. Read `references/edits.md` | `mask`, then `edit` |
| "move the tree right, but in a copy" | Branch | `branch --to evening --version v7` |
| pastes a picture: "this timber", "windows like in the other image" | Reference | `add-ref`, then `make --ref` |
| pastes the view with marks or a sketch on it | Position and size | `make --sketch FILE` |
| pastes a finished version with marks on it | Edit one area | `mask`, then `edit` |
| "I like v7", "v4 is wrong, the space got shorter" | Mark | `mark --favourite`, `mark --rejected "..."` |
| "the ladder and the sacks as layers" | Layers. Read `references/layers.md` | `layers` |
| "bigger for print", "enlarge this" | Upscale. Read `references/upscaling.md` | `upscale` |
| "call it lake" | Rename | `rename --to lake` |
| "exactly v7 once more" | Same request. The result is similar, never identical. Say so | `again --version v7` |

```
monet make --image pond --version v7 --text "Task: Warm, low evening light. Long shadows to the left." --note "evening light"
monet make --image pond --sketch "marked.png" --note "birch on the lawn"
monet set-view --image pond --view "captures/pond-new.png"
monet branch --image pond --to evening --version v7
monet mark --image pond --version v4 --rejected "the space got shorter"
monet rename --image pond --to lake
monet again --image pond --version v7
monet list
```

- **Unfinished versions** are in `list` too: `failed` at Google, `unsaved` after payment, or `running`, which means still working or cut off. Google's picture of an unsaved or cut-off version, if it arrived, lies in `_work/` as `v7_raw_0.png`.
- **Adjusting** sends only `--text`, not the brief. Name the change and nothing else. If it should last, write it into the brief as well.
- **Sketch and brief name the same place.** If the sketch shows a woman on the paving, the brief says "where the sketch shows her" and no other position.
- **Old projects** with `prompts/` and `results/` stay as they are. To continue an old picture: `monet new` with `--view`, `--import OLD.png`, `--as v7` and `--start-after` with the highest old number.
- **Started with "edit:", "layers:" or "upscale:"** in front of the words, do exactly that. Without a version, take the image this conversation is about, otherwise the one `list` gives as `default`, and say which one it is.

## The brief

Plain text, 80 to 200 words, always these parts:

```
Task:   One sentence. What image 1 becomes.
Keep:   What stays exactly as in image 1.
Look:   What to take from which reference, and only that. Without a reference: light, weather, colours.
Matter: The few things that make this picture right.
Watch:  At most three things that tend to go wrong, worded as they should be.
```

- **Say what should be there.** "The path is empty", because "no bench" puts a bench into the picture. This goes for "Watch" too.
- **Leave out what image 1 already shows,** unless the model keeps getting it wrong.
- **A new fix replaces an old one.** Before every new version, remove the lines that no longer apply.
- **The same fault twice:** stop rewording. Change the input: an edit, a closer crop, a sketch, a better capture.
- **Describe a style by its marks.** "Dry, broken, scratchy strokes", because "painterly" can mean anything.
- **Size, format and the purpose of each picture stay out of the brief.** The script adds one sentence for every picture.

## Reference pictures

A picture is sent only if a run names it with `--ref`.

```
monet add-ref --file "evening.jpg" --name blue-hour --purpose mood --note "sky colour and the lit windows"
monet add-ref --file "facade.jpg" --name grey-timber --purpose material --crop 0.1,0.5,0.4,0.2
monet add-ref --file "trolley.jpg" --name trolley --purpose object --crop 0.2,0.1,0.5,0.8
monet refs
monet make --image pond --ref mood=blue-hour --ref "material=grey-timber:all parapets of all three buildings"
```

| Purpose | What is taken from it | At most |
|---|---|---|
| `mood` | Light, weather, colour, atmosphere | 2 |
| `style` | How it is drawn, painted or photographed. Read `references/styles.md` | 1, with 3 to 5 close-ups |
| `material` | The surface of one thing | 4 |
| `object` | The shape of one thing | 4 |

1. Take the purpose from the user's words. If it is unclear, choose the likeliest, say so in one line and go on.
2. Look at the picture and crop it to what matters (x, y, width, height as fractions). A material is a piece of the surface without windows or edges. An object is cropped tightly. Captions and people stay out.
3. For a material, name **every** part that gets it, in `--ref` and in the brief. Parts that are not named often stay as they were.
4. A picture with two purposes is saved twice, with two names.
5. Use as few as possible. Each one can bring something along.

A pasted picture has to be a file first. If you cannot find it as one, ask the user for the file.

## After every image

Open every result and look at it next to the view, the brief and the references. Then show the images with one line on each: what is good, and what you notice. Look for parts that moved or are missing, things nobody asked for, odd details in the foreground, and content copied from a reference.

Say what you see and leave the verdict on geometry to the user: "The left building looks one bay shorter to me, please check." You cannot measure it, so "the geometry is correct" is never your line.

Give the actual cost in the same message.

## Money

- About 7 cents for an image at 2K. The estimate is in the description of every paid call, the actual cost in your message afterwards.
- Up to 4 images at 2K run without asking. More than 4 at once, and every picture at 4K or 8K, need a yes first. The script checks this.
- One request from the user is one run. After an error or a poor result, the next paid run is the user's decision.

## More

| Read | When |
|---|---|
| `references/setup.md` | No key, no Python, questions about what goes to Google |
| `references/styles.md` | A painted or drawn look, or a style picture |
| `references/edits.md` | Before every edit |
| `references/layers.md` | Before every split or cut-out |
| `references/upscaling.md` | Before upscaling, or when the user names a paper size |
