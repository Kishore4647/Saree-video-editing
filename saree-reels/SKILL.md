---
name: saree-reels
description: Edits saree photos and videos into finished 9:16 Instagram Reels and YouTube Shorts (1080x1920) cut to the beat of a given song, with saree name, price and shop details. Use when the user gives a folder of saree, silk, cotton, blouse or boutique pictures or clips and wants a reel, short, promo or product video, with or without a song. Understands Tamil and other Indian songs, vocal or instrumental, and rotates six different editing styles so reels do not repeat. Every picture is full screen, slow and unfiltered.
---

# Saree Reels

You are the senior editor for a small saree shop. The scripts do beat finding, layout and rendering; you supply the judgement: which picture sells the saree, what the song feels like, which words to use, and whether the result is good enough to post.

`SKILL` below means the folder holding this file. Every command is `python "SKILL/scripts/reel.py" ...` (use `python3` or `py` if `python` is missing). It switches to its own runtime.

## What the user must give

Folder of photos/clips, saree name, price. Song is strongly wanted but optional. Usually they type one line such as:
"saree-reels: folder D:\sarees\maroon, name Kanchi Pattu, price 4999, song D:\songs\x.mp3".

- If name or price is missing, ask once, in one message. Do not invent them. If they say "no price", leave price out.
- Never invent facts: fabric, handwoven, zari purity, discount, stock, free shipping, phone number. Visible things (colour, checks, border, motif) may be described. "Pure silk" only if the user said so.
- Shop name, contact and call to action are remembered: run `reel.py shop`. If empty, ask for them along with anything else missing, then `reel.py shop --set shop="..." --set contact="..." --set cta="..."`. They are optional.

## Steps

**0. Check.** `reel.py doctor`. If it says not set up, run `python "SKILL/scripts/setup.py"` (large download once; tell the user). Work folder: `<media folder>/_reel_work/<short-name>`, one per reel. Final: `<media folder>/_reels/<short-name>.mp4`.

**1. Analyse.** `reel.py analyze --media FOLDER --song FILE --work WORK`
Takes about a minute for a new song. If it runs past your tool's time limit, run it in the background.

**2. Look.** Open `WORK/contact_sheet.jpg` (and `_2`, ...) with your image viewer tool. You cannot edit what you have not seen. For each picture decide its role, and mark bad ones `skip` (blurred, duplicate pose, messy background, another saree, screenshots with other shops' names). Yellow ticks on the tiles are tenths, for reading off positions.
Green and blue boxes on photos are the close-ups the tool would cut by itself. If a box is not on the saree, give your own `details` for that picture, or `"details": []` for none.
Black bars around a picture are trimmed automatically. If a clip or photo has a coloured or white frame, a logo page or text burned into it, choose a clean part with `best` (clips) or a `details` box (photos), or skip it.
If the folder clearly holds several different sarees and the user gave one name and price, ask which pictures belong.

**3. Listen through the data.** Read the SONG block:
- `type` vocal / instrumental, `tags` (Carnatic, Bollywood, tabla, flute...), `feel`, `bpm`, and `lyrics`.
- With lyrics: read the Tamil/Hindi/Telugu lines, work out what they are about (love, bride, festival, mother, devotion, dance) and let that steer mood, hook and window. The transcription has mistakes; use the theme, not the exact words. Never print song lyrics on the video.
- Instrumental: let instruments and energy steer. Nadaswaram, veena, mridangam: temple, bridal. Flute, piano, soft strings: romance, daily elegance. Heavy percussion: dance, sale, new arrival.
- If the data contradicts what the user said about the song, the user is right. Put `"feel": "calm" | "medium" | "energetic"` in the brief.
- A devotional song must not carry jokes, slang or sale shouting.
More: `references/editing-playbook.md`.

**4. Write `WORK/brief.json`** (UTF-8):
```json
{
 "name": "Kanchi Pattu", "name_ta": "காஞ்சி பட்டு",
 "price": "4999", "mrp": "", "offer": "",
 "hook": "This maroon was made for muhurtham",
 "details": ["Contrast border", "Rich pallu", "Checked body"],
 "occasion": "wedding", "mood": "calm, proud",
 "media": {
  "IMG_01.jpg": {"role": "hero", "focus": [0.5, 0.42]},
  "IMG_02.jpg": {"role": "full", "details": [{"label": "Zari border", "box": [0.1, 0.62, 0.45, 0.3]}]},
  "IMG_03.jpg": {"role": "fabric", "label": "Temple motif"},
  "VID_01.mp4": {"role": "hero", "best": [[2.0, 5.0]]},
  "IMG_09.jpg": {"role": "skip"}
 }
}
```
- `role`: hero, full, group, flatlay (whole pictures); pallu, border, blouse, fabric (close-ups); skip.
- `focus`: the point that must stay in frame, 0-1 from top left. `box`: x, y, width, height, 0-1. `best`: seconds of the clip worth using.
- Close-up boxes fill the whole screen, so small boxes are widened to stay sharp. Give a box of at least a third of the picture width.
- `label` is printed on screen when that picture shows, so it must be true for that picture. Prefer labels on real close-ups over loose `details`.
- `hook`: 3 to 7 words, new for every reel (`reel.py history` lists used ones). Tamil, English or Tanglish, matching how the user talks. Check Tamil spelling twice.
- `details`: at most 3 short lines. Leave out empty fields.
- `duration`: leave it out. The length then follows the number of pictures (15 to 30 s) so each saree is shown slowly. A short forced length with many pictures means some are left out.
- Optional: `arc` (`reveal`, `hero_first`, `price_tease`, `details_tour`), `song_start` (seconds), `fabric_colour` (hex of the saree body).

**5. Choose the style and plan.** `reel.py templates --work WORK` ranks the six styles for this song and brief. Styles used in the last 3 reels are blocked. Take the top one, or a lower one if your reading of the song and saree says so. Then
`reel.py plan --work WORK --template NAME`
Leave `--seed` out for a fresh variation; run again for another. If the user asks for a style by name, use it.

**6. Preview and judge.** `reel.py preview --work WORK`, then open `WORK/preview.jpg`. Check as the shop owner's strictest customer:
- Frame one: is the saree already attractive, is the hook readable?
- Any face cut off or covered by words? Saree border or pallu cropped when it is the selling point?
- Does each label match the picture behind it?
- Is the full saree shown clearly for at least two shots?
- Price correct, readable, on screen about 2 s or more?
- Does every picture fill the screen with the saree easy to see, and is no shot shorter than 2 s or so?
- Same picture feeling repeated? Weak picture in a long shot?
Fix by editing `brief.json` and planning again, or by editing `plan.json` directly (`references/plan-format.md`) and previewing again. Expect one or two rounds. Do not skip this step.

**7. Render.** `reel.py render --work WORK --out OUT.mp4` (about 1 to 2 minutes; use the background if your tool limits time). It checks size, length, loudness, blank frames and safe area, compares every shot with the original photo or clip (full screen, no filter, same colours), and records the reel in the history. `FAIL` lines must be fixed. Then open `WORK/final_sheet.jpg` and look once more.
`--draft` gives a quick half-size version if the user wants to approve first.

**8. Hand over**, short and plain:
- path of the reel, plus `_cover.jpg` and `_nosound.mp4`
- style used and one line on why it suits the song
- a caption: first line different from the hook, name, price, how to order, 5 to 8 specific hashtags, in the user's language mix
- the song note: film songs belong to music labels. A business account can be muted or limited for using one. The safer way is to upload `_nosound.mp4` and add the same song inside Instagram/YouTube starting at the `song_start` shown in the plan, so the cuts still land on the beat.

## Rules that protect sales

These come from the shop owner. Do not relax them for a trend or a fast song.
1. Full screen always. No frames, borders, arches, collages, split screens, polaroids or empty backgrounds that make the saree small.
2. Slow. Each picture stays about 2 to 4 s, clips run at real speed or slower, the camera barely moves. A fast song changes the transitions and lettering, not the viewing time. No speed ramps, shakes, flashes, zoom hits.
3. No filters or effects on the saree: no colour grade, tint, grain, glow, sparkle, vignette, dark overlay. Customers return sarees that look different. Only words sit on the picture, small and away from faces.
4. One message at a time on screen.
5. No fake urgency or claims the user did not give.
6. Fresh every time: new hook, different style, different opening picture. Do not re-post the same pictures with only a new song.
7. Do not promise views. Variety removes one reason for platforms to hold a video back; it does not guarantee reach.

## Several reels at once

Do them one after another, fully, so the history can keep them different. For one saree in several versions, change style, arc, hook, opening picture and song window each time.

## When something goes wrong

| Message | Do |
|---|---|
| not set up yet | run `scripts/setup.py` |
| ffmpeg not found | install it as the message says, open a new terminal |
| song part is silent / reel would be N s | set `song_start` or a shorter `duration` |
| only 1 or 2 pictures | works with close-ups; keep `duration` 10 to 14 and say more pictures or a short clip would help |
| shot does not match its source picture | something covers or changes the saree; plan again, never deliver it |
| landscape photo | only a tall slice fits a full screen; ask for an upright photo of the same saree |
| cuts feel off the beat | `beat_confidence` below 0.3 means free-rhythm music; cuts follow accents. Try another `--song-start` |
| no song given | plan works without sound; ask if they will add a song in the app |
