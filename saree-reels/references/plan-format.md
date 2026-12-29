# plan.json

Written by `reel.py plan`. Edit it, then run `preview` or `render`; both validate it and explain mistakes. `plan` overwrites it.
Times are seconds. The picture is 1080x1920.

## shots
Each `t0` equals the previous `t1`. First starts at 0, last ends at `duration`. When moving a cut, move it to another beat (`beats` in song.json minus `song.start`).

| Key | Values |
|---|---|
| media | id such as `m03` |
| focus | [x, y] 0-1, the point to keep in frame |
| region | [x, y, w, h] 0-1 close-up. Remove it to show the whole picture |
| motion | push_in, pull_out, drift, pan_l, pan_r, tilt_up, tilt_down, hold (all slow) |
| amount | strength of push_in / pull_out, default 1 |
| trans, trans_len | how this shot arrives: cut, dissolve, push_l/r/u/d, page, page_up, drape, diagonal, doors, arch, iris, slats, blocks |
| src_in, src_len, src_fps | clips only: start, seconds of clip used, frame rate. `src_len` equal to the shot length is real speed, smaller is slow motion, larger is refused |

Every shot is full screen. A shot under 1.5 s is refused.

## texts
`text, x, y` (centre), `size`, `font` (list, first match wins; keep one Tamil font in it), `t0, t1`, `anim` (fade_up, letters, words, pop, track, write, rise), `color` (ink, light, dark, accent, on_accent or hex), `deco` (chip, box, ticket, tag) with `fill`, `strike`, `rot`, `maxw`, `lines`.

## Others
- `style.palette`: hex colours for words and tags.
- `song.start`: second of the song where the reel begins.
- `cover_time`: second used for the cover picture.
