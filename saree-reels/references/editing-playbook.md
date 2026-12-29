# Editing playbook

Read when choosing the style, the hook or the song window.

## Six styles

Common to all: every shot full screen, 2 to 4 s each, true colours, nothing over the saree but words. The style shows in type, transitions, camera, pace and wording.

| Style | Looks like | Best with | Avoid with |
|---|---|---|---|
| temple | slowest; arch, diagonal and door reveals; carved Roman type, centred | veena, nadaswaram, mridangam, wedding songs; Kanchipuram, bridal | dance tracks, daily cotton |
| beatdrop | straight cuts and pushes exactly on the beat; heavy poster type | kuthu, folk drums, mass songs; new arrivals, sale | slow melody, devotional |
| magazine | pages slide over each other; big serif type set left | instrumental, lo-fi, light melody; linen, organza, office wear | very fast songs |
| scrapbook | cuts, rippling wipes, pages turning up; handwriting that writes itself | acoustic, nostalgic, love songs; cotton, handloom, gifting | heavy bridal |
| colourpop | scalloped, checked and door reveals; round springy type, bright tags | festive, playful film songs; fancy, budget, bright colours | sad or devotional |
| cinema | long dissolves from close detail to full look; small elegant type | romantic melody, strings, slow vocals; georgette, evening wear | sale messages |

Within a style each plan also changes: story order, font pair, transition set, lettering animation, text side, price tag and accent colour, chosen to be furthest from recent reels. Tag colours are taken from the saree.

## Story orders (arc)

- `reveal`: close-ups first, full saree when the song lifts. For a rich pallu or border.
- `hero_first`: best full picture first. For a striking model shot or colour.
- `price_tease`: price only near the end. Good when the price is surprisingly low.
- `details_tour`: full, then close-ups. For fabrics with a lot of work.

## Song reading

1. Beats: cuts sit on beats, big moves on the first beat of a bar. Slow songs hold 3 to 4 s a shot, fast ones about 2 to 2.5 s. Never faster: people need time to see the saree.
2. Lift: the point where the song grows. The saree reveal or name goes there.
3. Vocal: start where a line starts. A sung line is one thought, so avoid changing the message in the middle of it.
4. Instrumental: put the few cuts on tabla or mridangam strokes, let long veena, violin or flute notes carry one slow move.
5. Free rhythm (alapana, viruttam): no beat to follow. Prefer `temple` or `cinema`, few cuts.
6. The best window is not always the famous line. For a shop, 15 to 30 s with one clear lift is best. Override with `--song-start`.

## Hooks (write new ones, these are patterns)

- Name the buyer: "For the bride's sister", "அம்மாவுக்கு ஒரு பட்டு"
- Point at something visible: "Look at this border", "இந்த பார்டர பாருங்க"
- Ask: "Guess the price?" with `price_tease`
- Occasion: "Pongal saree sorted"
- Contrast that is true: "Light saree, grand look"
Avoid "Best saree ever", "Don't miss", "Limited stock" unless the user says it is so.

## Picture choice

- Order of value: moving fabric in a clip, model full length with good light, pallu spread, border close-up, folded saree, shop rack.
- Two shots of the same picture need different framing (whole, then close-up).
- A close-up needs a sharp source. If the preview looks soft, use a bigger box.
- Landscape photos: only a tall slice fits the full screen. The camera pans slowly across it (`motion: pan_l/pan_r`). Prefer upright photos and ask for them.
- Tell the user which one extra picture or 5 s clip would help most next time.

## Platform facts

- 1080x1920, H.264, 30 fps, AAC 48 kHz, about -14 LUFS. The renderer does this.
- Words stay between y 270 and y 1400: the app covers the top strip, the caption area and the right-hand buttons.
- YouTube's monetisation policy names content that "looks like it's made with a template" and "image slideshows ... with minimal or no narrative" as inauthentic content. Instagram recommends the original when it finds identical content. So: real variety, own pictures, some information in each reel. If the user can record one spoken line or a short clip of the drape, use it.
