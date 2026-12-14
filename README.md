# Monet

A plugin for Claude Code that turns model views, such as Rhino captures, into architectural images. You talk to Claude in normal words. Google's Gemini model `gemini-nano-banana-3` draws.

- Make images from a capture. The geometry of the view is the base.
- Use your own pictures as references for mood, style, a material or an object.
- Change one area. Every pixel outside it stays the same.
- Split an image into transparent layers for Photoshop.
- Enlarge to 4K or 8K for print.

It is not made for plans, dimensioned drawings, diagrams or rule-based massing.

## Install

You need [Claude Code](https://claude.com/claude-code) and [Python](https://www.python.org/downloads/) 3.11 to 3.15. When you install Python on Windows, tick "Add python.exe to PATH". In Claude Code, type these two lines one after the other:

```
/plugin marketplace add YegorGaidukov/monet
/plugin install monet@monet
```

On first use monet sets up its own Python environment. That takes a minute or two.

Plugins from this source do not update by themselves unless you turn it on: type `/plugin`, open Marketplaces, choose monet and turn on auto-update.

## Get a key

1. Get a key at https://aistudio.google.com/apikey. Making images needs a key with billing turned on.
2. Create a text file called `.env` in your project folder with this line:

```
GEMINI_API_KEY=your-key
```

On Windows, Notepad may save the file as `.env.txt` without showing it. Choose "All files" as the file type when you save.

To use the same key for all projects, put the file into a folder called `.monet` in your home folder instead. Do not paste the key into the conversation, and keep `.env` out of git.

## First image

Open Claude Code in your project folder and type:

```
/monet:monet the capture captures/pond.png as a photo on a bright July midday
```

Claude asks once what the images are for, writes a short brief and makes two variants. From there you go on talking: "more haze", "I like v2, but remove the bench", "this timber for the facade" with a picture, "v2 as an A1 poster".

| Command | What it does |
|---|---|
| `/monet:monet` | Everything. Makes images unless your words say otherwise |
| `/monet:edit v7 remove the bench` | Changes one area |
| `/monet:layers v7 people, trees, track` | Layers or single objects for Photoshop |
| `/monet:enlarge v7 4K` | Enlarges for print |

Every image gets its own folder in `monet/`, with the brief, the view and all versions. Nothing is overwritten.

## Cost

You pay Google for each image. These are the prices of December 2026.

| | About |
|---|---|
| One image or one edit at 2K | 7 cents |
| Six layers | 34 to 39 cents |
| Enlarging to 4K | 12 cents |
| Enlarging to 8K | 34 cents |

Claude says the price before and after each run. It asks first for more than four images at once and for anything at 4K or 8K. A failed call is not repeated on its own.

## What goes to Google

- The view, the brief, the sketch and the reference pictures named for that image.
- For an edit, an adjustment, layers or enlarging: the finished version, for an edit also the mask, for layers also a marked copy if there is one.
- A picture of your own that you give to enlarge.

Nothing else from your project is sent. Monet asks Google not to store the request. The [terms of the Gemini API](https://ai.google.dev/gemini-api/terms) apply. Check with your client before you send pictures of confidential projects.

## Good to know

- The model can move or invent things. Compare every image with your view before you use it.
- Tested on Windows. Untested on macOS and Linux.

## Licence

MIT
