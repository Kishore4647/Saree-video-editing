# Saree Reels: how to use

1. Put one saree's photos and clips in one folder.
2. Open Claude Code, Codex or Antigravity and type something like:

   > Use the saree-reels skill. Folder: D:\sarees\maroon-kanchi. Saree name: Kanchi Pattu. Price: 4999. Song: D:\songs\song.mp3

   In Claude Code you can start with `/saree-reels`, in Codex with `$saree-reels`.
3. The first time, also tell it your shop name, WhatsApp or Instagram ID, and order line. It remembers them.

You get, in a `_reels` folder inside your saree folder:
- `name.mp4`: ready to post, 1080x1920
- `name_nosound.mp4`: same video without sound, for adding the song inside Instagram or YouTube
- `name_cover.jpg`: cover picture

Useful things to say: "make it calmer", "use the magazine style", "show the pallu longer", "make another version", "start the song from 1:05", "text in Tamil only".

## Every video
Full screen from edge to edge, 2 to 4 seconds for each picture, no filters or effects on the saree. The length follows the number of pictures (15 to 30 seconds).

## Styles
temple, beatdrop, magazine, scrapbook, colourpop, cinema.
The last 3 styles used are never picked again automatically.

## Better results
- Send upright (portrait) photos and clips. Sideways ones lose their left and right parts when they fill the screen.
- Send plain pictures from the phone, without frames, borders or text added in another app.
- Send at least 5 photos and one 5-second clip of the pallu moving.
- Take one close, sharp photo of the border and one of the full drape, in daylight.

## Folders here
- `saree-reels`: the skill (master copy). After changing it run `python saree-reels\scripts\install.py`.
- `runtime` (only on the shop's own computer, not on GitHub): the engine, listening models, your shop details and reel history. Do not delete or move it.
- On another computer: download this repository, install FFmpeg and Python, run `python saree-reels\scripts\setup.py` (large download, once), then `python saree-reels\scripts\install.py`.
# Saree-video-editing
