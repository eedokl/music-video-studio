<!-- Building block of the animation-studio plugin - a reference document, NOT a skill (it is not loaded
     into every session). User skills point here. `<plugin>` = the plugin folder, the path that
     the variable CLAUDE_PLUGIN_ROOT stands for in the SKILL.md files. -->
# ai-video

*Local AI images and video through ComfyUI - FLUX stills, Qwen-Image-Edit start images that keep a character's identity, LTX-2.3 lip-sync and image-to-video (moving stills), Wan2.2-S2V, Wan 2.2 / LTXV image-to-video, Depth Anything depth maps, lip-sync measurement (mouth openness vs. vocals) for picking seeds and offsets, a canon colour check, contact sheets, and the unattended night run (one model at a time, resumable, milestones). Used by claudia-music-video, toon-2d and other user skills.*

**Run a script of this block:** `uv run "<plugin>/skills/ai-video/scripts/<script>.py" ...` - the script names in the tables below live in `<plugin>/skills/ai-video/scripts/`; each script declares its own packages (PEP 723), so no `--with`. A script whose first line says it runs in another interpreter (Blender, gpu_python, tts_python) is started by the scripts that need it.

Everything that talks to the local ComfyUI or measures AI clips lives here, written once. User skills build
prompts and job lists; this skill computes and measures them.

Run scripts as `uv run "<plugin>/skills/ai-video/scripts/<script>.py" ...` - every script declares its
own pinned packages (PEP 723 header; the mediapipe measurement scripts also pin Python 3.12) - except
`estimate_depth.py`, which runs in `gpu_python` (see below).
From another skill: `import _studio; _studio.use("ai-video")`, then `import comfy, ltx, mouth, ...`.

## Machine config (studio-core `config.py`)

| key | what | needed for |
|---|---|---|
| `comfy_url` | ComfyUI server (default `http://127.0.0.1:8188`) | all ComfyUI scripts |
| `comfy_start` | script that starts ComfyUI (e.g. a `comfyui.cmd`) - optional; without it the user is asked to start it | night_run, `comfy.ensure()` |
| `comfy_dir` | ComfyUI's base folder (holds `input/` and `output/`) - optional | night_run `--clean-comfy`, free-space check of ComfyUI's drive |
| `comfy_models` | JSON file that overrides model file names of `assets/models.json` (only the entries that differ) - optional | every workflow builder, preflight |
| `face_landmarker` | MediaPipe `face_landmarker.task` | mouth.py, canon.py |
| `pose_landmarker` | MediaPipe `pose_landmarker_heavy.task` | pose_match.py |
| `realesrgan` | realesrgan-ncnn-vulkan executable | upscale.py (Lanczos fallback) |
| `gpu_python` | CUDA venv with torch + transformers | estimate_depth.py, near_masks.py (fall back to uv/CPU) |
| `hf_home` | model cache | estimate_depth.py |
| `gpu_lock_dir` | shared GPU lock folder | every AI run |

Model files must be in ComfyUI's model folders. Every file name and node class the workflows use lives in ONE data file,
`assets/models.json` (`files`: role -> file, `models/` folder, loader inputs; `workflows`: node classes, file roles and
option values per builder variant; `nodes`: where each node class comes from). The builders read the names from there.
Another machine with other file names or sub-folders: never edit code or models.json - write a small override such as
`{"files": {"ltx23": "video/ltx-2.3-22b-distilled-fp8.safetensors"}}` and store it once with
`check_tools.py --set comfy_models=<file>` (env `ANIMATION_STUDIO_COMFY_MODELS`).

**Preflight** before any long AI run - asks the running ComfyUI (`GET /object_info`, read-only, seconds) for every node
class, model file and option the jobs need and prints exactly what is missing (exit 1):

```
uv run "<plugin>/skills/ai-video/scripts/preflight.py" jobs.json            # or --kinds flux,ltx,s2v / --all
uv run "<plugin>/skills/ai-video/scripts/preflight.py" --list               # workflows, files and folders
```

`night_run.py` runs it automatically before the first job (`--no-preflight` skips it).

## Scripts

| script | does |
|---|---|
| `comfy_models.py` | reads `assets/models.json` + the `comfy_models` override: `file(role)`, `workflow(name)`, `load()` |
| `preflight.py` | checks a running ComfyUI against the planned jobs: missing node classes (+ node pack hint), model files (+ loader and `models/` folder), option values; `check(names, info)`, `workflows_for_jobs(jobs)`; exit 1 when anything is missing |
| `comfy.py` | client: `ensure()` (starts ComfyUI via `comfy_start`), `lock(name, model)` (GPU lock + flush on a model change), `upload()` (images AND audio through `/upload`, no file-system paths), `run()`, `outputs()`, `fetch_frames()`, `free()` |
| `comfy_image.py` | FLUX.1 schnell (default) / SDXL (+LoRA, repaint) / Qwen-Image (lettering) text-to-image; `generate(prompt, out, ...)` |
| `qwen_edit.py` | Qwen-Image-Edit 2511: the person from 1-2 reference images in a new scene - start images; `edit(refs, prompt, out, ...)` |
| `ltx.py` | LTX-2.3 image+audio -> video: `render("lipsync", img, vocals, ...)` sings the given vocals; `render("moving", img, instrumental, ...)` = moving still / B-roll; `compression=` (crowds 42, `crowd_prompt()`); strips "no text" from positive prompts |
| `s2v.py` | Wan2.2-S2V: most expressive singing, 832x480 @16 fps, ~15 min per 4 s - single held notes only |
| `infinitetalk.py` | InfiniteTalk: start image + vocals, any length (chained 81-frame passes with 9 motion frames), 832x480 @25 fps |
| `upscale.py` | shared Real-ESRGAN upscaler (config `realesrgan`): `upscale_rgba` (colour + alpha separately), `upscale_image`, `upscale_video` (480p AI clips -> 720p) |
| `seedvr.py in.mp4 out.mp4` | local video upscale with SeedVR2 3B in ComfyUI (core nodes, files `seedvr2_3b` / `seedvr2_vae` from Comfy-Org/SeedVR2): a 480p take -> 960p in 6-9 min per 4 s; `--color lab` (default) keeps the colours, `--chunk` for longer clips. Much more drawing than the hosted upscale, but harder skin: it thickened freckles and added stubble - for wide shots and shots without a near face; show a face first. Like `upscale_video` it writes no sound track and keeps the take's model sound as `<name>_model.flac` |
| `comfy_video.py` | Wan 2.2 TI2V 5B / LTXV 2B image-to-video without sound (backgrounds, weather) |
| `estimate_depth.py` | Depth Anything V2 Small depth maps (`run([images])` from any interpreter, runs in `gpu_python`) |
| `clips.py` | clip conventions: `<clip>.json` (song_start, fps, delay_frames, lead_in, clip_start, tempo ...), `frame_index()` = the ONE placement rule, `ltx_fit()`/`s2v_frames()` lengths, `cut_audio()`, `quiet_start()`, `prepare_vocal()` |
| `mouth.py` | lip measurement: mouth openness (MediaPipe 13/14 over 78/308) vs vocal curve (Rhubarb / level / mix / both), r for lags -6..+6, `rating()` for seed selection; `motion_check()` hidden cut / frozen / motion; `fit_placement()` entry frame + tempo for clips without own sound; `follows <take>` = does the mouth follow the take's OWN sound (hosted takes that return their vocal): follows / weak / no face |
| `cvio.py` | unicode-safe OpenCV file access: `imread`/`imwrite` (np.fromfile + imdecode / imencode + tofile), `video_capture` (non-ASCII paths on Windows) - use instead of `cv2.imread/imwrite/VideoCapture` |
| `face_id.py` | is a start image the character? face similarity against the character's reference images (MediaPipe + an ArcFace-type ONNX model, config `face_id_model`, CPU); below 0.40 = a stranger; used by claudia-music-video `pick.py start` for characters without a measured canon |
| `canon.py` | accent colour on the right side of the face (e.g. Claudia's streak), images and videos; `clips` = hair clips counted beside the face, `measure_frames()` for chosen frames of a video |
| `qwen21.py` | **test model** Qwen-Image 2.1 Turbo, same call as `qwen_edit.py` (at most 3 references). Qwen Research License: research and evaluation only - not for a film that is published or sold. When it is worth a try: `references/models.md` |
| `flux3.py` | **test model** FLUX 3 Image Klein (distilled, 16 steps): text only, or with up to 3 references in the call of `qwen21.py`. FLUX Kommunity License (non-commercial; pictures commercially under USD 5M revenue), gated download. Night-run kind `flux3`. Only a first comparison exists: `references/models.md` |
| `music3.py` | a whole song (up to 6 min, 44.1 kHz stereo) from a caption and lyrics with MiniMax Music 3: `--caption` / `--lyrics` (file or text), `--plain-tags` (director tags -> plain section tags), `--first N` (short trial), `--variants`, `--mp3`; writes `<out>.flac` + `<out>.json`. ~2.4 x the song length on 16 GB. MiniMax-Music3 Community License: a published song is marked as machine-generated. How to write caption and lyrics: `references/music3.md` |
| `yue2.py` | a song or an instrumental with YuE2, which writes a score (ABC) and then sings it: `--style` (one tag line) / `--lyrics`, `--mode full\|melody\|off`, `--abc` (a given or edited score: lyrics on an existing melody, the same melody in another style), `--plan-only`, `--instrumental` (vocal notes moved to the instrument line - music with no singing; config `yue2_tools`), `--cfg`, `--temperature`, `--model bf16\|int8`, `--variants`, `--mp3`; writes `<out>.flac` + `<out>.abc` + `<out>.json`. Faster than the song's length on 16 GB. Weights CC BY-NC 4.0 + permission for individual creators (companies need a commercial licence). When to take it instead of `music3.py`, style line, settings: `references/yue2.md`; covers: `song-analysis/references/song-cover.md` |
| `ace_flash.py` | a fast song or instrumental with ACE Music V1 Flash (ComfyUI >= 0.49): 40 s of music in about 20 s. Writes a plan (tempo, key, metre - YAML) and a score (ABC), then sings them: `--caption` / `--lyrics` (file or text; no lyrics = no singing), `--plan-only`, `--abc` / `--plan` (given or edited), `--no-score`, `--variants`, `--mp3`; writes `<out>.flac` + `.abc` + `.plan.yaml` + `.json`, never over an existing song without `--replace`. For sketches and quick ideas: German words came out clearer than with Music 3 in the first trial, but the sound is duller and the file clips (the script measures the peak and says so). ACE Music v1 Flash Community License: commercial use below 500,000 USD yearly revenue, the name "ACE Music" with a link to acemusic.ai on a product that shows the music. First findings: `references/ace-flash.md` |
| `sam3.py` | masks by name with SAM 3.1 (ComfyUI >= 0.49): `image <picture> "woman, man, mug" -o out` = one mask per thing found (+ boxes with scores, + a tinted check picture); `video <take> "woman" --out <folder>` = the thing followed through every frame (`--max-objects`, `--objects`, `--from` / `--to`, `--width` for long takes, `--alpha` = the format of `near_masks.py`, so the folder can be `<work>/masks/<take>`), + a six-frame check sheet and the mask's share of the frame per take (empty frames are named). Text: short nouns, at most 32 tokens. Where `near_masks.py` answers "what is near", this answers "this figure and not the other one"; a thing held in the hand belongs to the figure. 192 frames in about a minute. Weights under Meta's SAM License - read it before a published film uses the masks |
| `face_edit.py` | edit only a face: `crop` cuts a square around the head, `paste` puts the edited square's face area back with a soft edge - the rest of the picture stays pixel-identical (night_run.py kind qwen_edit with `"face": true`; used by claudia-music-video `"mic": "added"`); no GPU, no face = the picture is copied |
| `mic_repair.py` | repairs start images that fail the mic check (boom on both cheeks / wrong cheek): `retouch` = wrong boom + capsule masked, OpenCV fill + FLUX texture refine on the mask only (rest pixel-identical); `qwen` = Qwen-Edit "change only the microphone" (several seeds); every result re-checked with canon.py, before/after sheet |
| `face_pass.py` | far-face pass on a finished clip: `still` = face widths in start images at take size (before the take; under ~110 px at 1344 a sung H3 dev take is likely soft - a hint, not a rule), `who` = the lead check alone (CPU), `measure` = face width (MediaPipe track, also small faces), `fix` = **lead check first** (the tracked face against the lead's reference - `--ref`, clip json `lead_ref` or Subject 1 of a reference take; a better match is tracked instead, a wrong face or several faces without a reference/`--hint`/`--any-face` stop before any GPU time; `who.jpg` sheet), then the face crop generated anew by LTX-2.3 + the Lightricks pixel upscaler IC-LoRA x2 (file role `ltx23_upscale_x2`) with the start image's face as anchor and the vocals riding along, colour-matched and blended back with a soft ellipse -> `<clip>_g.mp4` + before/after sheet; before rendering it checks the anchor against the clip's first face (`anchor_check`, r >= 0.70, else the clip's own crop is the anchor) and whether the track stays on one person (`identity_check`, ArcFace via `face_id.py` when `face_id_model` is set: where it goes over to someone else the pass stops and the original stays); ~1.6 s GPU per frame (claudia-music-video `face_fix.py`); `--tracker retinaface` tracks with `face_track_retina.py` instead, `auto` (claudia default) only where MediaPipe lost a face under 110 px |
| `face_track_retina.py` | optional face tracker for `face_pass.py`: RetinaFace (facexlib, MIT) on the CPU in its own uv environment (CPU PyTorch, no CUDA, the GPU stays free) -> all faces of every frame as JSON (cached `<clip>.retina.json`); for faces under ~40 px, profiles, crowds, fast pans |
| `humo.py` | HuMo 1.7B (17B refused on 16 GB): start image + vocals -> singing clip, 832x480 @25 fps, ~130 s per second; rescue for plosive lines, face static (`--dry-run`) |
| `ltx25.py` | LTX-2.5 (community GGUF): `multishot` = start image + vocals -> one clip of 6-8 s with a cut inside, still lip-synced; experimental, needs gated model files + the ComfyUI-GGUF node pack (`references/multishot.md`, `--dry-run`) |
| `minimax_ref.py` | **test engine** MiniMax H3 reference-to-video: no start image - prompt + 1-9 reference pictures (`--ref`, one per figure or look) + the shot's vocal (`--audio`, modes `ref` / `guide` / `silence`; `--lock on\|auto\|off` = the vocal lock of `minimax.py`, off by default) and `--quality dev\|prod\|prod-h\|prem` (two-pass profiles: 1344x768 in ~7 min up to 2048x1152 in ~25 min per 5-s shot; need the PRISM build, the H3 latent upscaler and the node in `assets/comfy_nodes/`); several copies of one figure in different clothes in one shot, silent b-roll. 20 steps, ~120 s per second of video. Same licence limit as `minimax.py`. Prompt format and findings: `references/h3-ref2va.md`; saves the model's own sound as `<out>_model.flac` + `sound_match` (`--no-sound` off); `--context PREV.mp4` continues PREV's last 22 frames seamlessly |
| `video_ref.py <video or frame folder> --start s.png --prompt p.txt -o take.mp4` | a video as MOTION reference: a Blender blockout or depth video leads camera, set and body, the start image gives the look. `--engine h3` (default, **test engine**, keeps rich detail best, legs and arms go their own way after ~2 s), `h3-control` (H3 Fun ControlNet: **for figures**, steps right to the end, ~5 min), `ltx` (LTX-2.3 Union-Control LoRA: closest outlines, look changes most). `--dry-run`. `references/video-reference.md` |
| `blockout_ref.py` (runs in Blender) | the reference video for it out of any unrendered scene: exact depth with one grey scale for the whole clip, `--right` / `--left` = limbs in red / blue; CPU only, the scene is not saved |
| `pose_match.py <take.mp4> --ref <lit blockout.mp4>` | does the figure step like its reference? Left/right order of legs and arms in windows, strides counted, joint distance -> follows / swaps / drifts at second x (CPU, config `pose_landmarker`) |
| `h3_chain.py` | **test engine** seamless multi-shot with H3 reference-to-video: a chain JSON of shots, each `context` shot continuing the last 22 frames of the one before (`minimax_ref.py --context`), so the world can change completely around a walking figure without a visible seam; any length (the GPU holds one shot at a time), prompt check (`--dry-run`), `--redo NAME` (old take kept, following context shots redone), join without the repeated frames + `<out>.seams.json`; `end_image` on a shot fixes its last frame. Sung chains: `vocal`/`song` in the JSON, every shot gets its own slice of the stem. Checks every take and stops for a look (`approve`, `--approve NAME`). `references/h3-context-chain.md` |
| `chain_check.py` | one take of such a chain: hard cut inside, hectic camera, colour jump, and a frame sheet (4 frames a second, with the end of the take before) to look for what no number shows |
| `minimax.py` | MiniMax: `comfy` = local H3 with a start image and the vocal as audio anchor (>= 124 frames, 1024x576 @24 fps, ~42 s per second); `--quality dev\|prod\|prem` = the same on the PRISM build in two passes (**test engine**, 1344x768 at ~87 s per second: remakes a hosted model's sung take from its start image, vocal slice and unchanged prompt - `references/h3-start-image.md`); every local take also saves the sound the model wrote (`<out>_model.flac`) and measures it against the given vocal (`sound_match` in the take's json, warning under 0.5: the model sang on its own, the lips will not fit); `cloud` = hosted Hailuo image-to-video (no audio), opt-in via env `MINIMAX_API_KEY`, dry run unless `--send` (paid); **vocal lock** `--lock auto\|on\|off` (default auto with `--quality`): the audio anchor is a soft guide, so a take whose sound leaves the vocal (long silence in the clip) is rendered again with the vocal locked into the audio latent (node `assets/comfy_nodes/h3_audio_lock_own.py`), the unlocked take kept as `<out>_unlocked.mp4`; H3 renders the next 17k+5 frames (`h3_length()`: 248 -> 260), the json holds the real count; several shots with a cut inside one take: `multishot_prompt()`, `references/h3-multishot.md`; `--end-image` fixes the last frame too (holds camera and light; `h3-start-image.md` "A fixed end image") |
| `seedance.py cost\|make\|keep\|probe\|upscale\|list <work>` | **hosted, PAID**: Seedance 2.5 takes on Higgsfield through the user's higgsfield CLI (config `higgsfield`) from `<work>/seedance/takes.json` (start image or a frame of another take, prompt with `[[song second]]` marks, a piece of the vocal exactly as long as the take). `cost` is free; `make` takes ONE take and is a dry run that prints the job and its price - it sends only with `--send --confirm-credits <that price>` (the user's release; a wrong number is refused, exit 3). A job the service rejects (`nsfw`, `ip_detected`) is reported (exit 4), recorded and never retried or reworded. `probe` tries a piece of the vocal on the cheap mini model, `upscale` sends finished takes to 1080p (one release for the listed files), `keep` / `list` hold the record (`seedance/log.json`, nothing about the account). With `"deliver"` a take is copied to the project's take folder with a clip json. Guide: `references/seedance.md` |
| `muse.py cost\|make\|fetch\|keep\|upscale\|list <work>` | **hosted, PAID**: Muse Video 2 takes on Higgsfield (a singer who dances and gestures to our vocal, 720p) from `<work>/muse/takes.json`. Same release as `seedance.py`: `make` is a dry run with the finished prompt and the price, it sends ONE take only with `--send --confirm-credits <that price>`; a rejected job is reported (exit 4), never retried. Cuts the vocal, turns `[[song seconds]]` into take seconds, adds the closing lines, notes known prompt traps, never overwrites a take, `_song.mp4` with the song under it; `fetch` gets a paid take again whose download failed. Template: `references/muse.md` |
| `higgsfield.py` (imported) | what `seedance.py` and `muse.py` share: the higgsfield CLI, price, release, the plan and record of a work folder, keep / upscale / list. A script for another hosted model starts from it; model limits, options and prompts stay in that model's script |
| `night_run.py` | unattended run of a jobs.json: phases = one model each, GPU lock per phase, resume, changed jobs redone (fingerprint per output in `jobs_made.json`, old file kept in `replaced/`, `--keep-stale` adopts), retry after `/free`, hooks between phases (picks), `milestones.log`, `--dry-run` estimate; outputs written under a temp name and renamed when complete; preflight before the first job (`--no-preflight`); `--min-free-gb`, `--clean-comfy` |
| `drop_doubles.py <takes dir> [--only a,b] [--middle]` | hosted takes (Higgsfield MAGI-2 / Seedance) come at 25 fps with one doubled frame per second (24 fps model): copies without them in `takes24/` (+ `doubles.json`), originals kept; `--middle` keeps the length and replaces each double by the mean of its neighbours (`<name>_m.mp4`, for takes with fixed sung timing); `--head` holds a foreign first frame. See `references/magi2.md` |
| `even_steps.py <take.mp4> [...] [--out dir] [--check]` | Wan 3.0 downloads (30 fps with a double time step after every fifth frame): the missing in-between frame from RIFE at every double step, then RIFE to an even 24 fps, same duration, sound copied -> `<name>_24.mp4`; the phase is measured from the picture, a take without the pattern stops (exit 2); never thin such a take with `fps=24` (config `rife`, GPU lock) |
| `step_check.py <take.mp4> [...] [--json]` · `--speed 1.3 [--out dir]` | are the steps from frame to frame even? Any take or finished film: frames skipped at irregular places, doubled frames, cuts -> verdict, exit 2 when uneven (above 4 % skipped steps). Run it on every take with a camera move and on every take whose speed was changed. `--speed <s>` makes `<name>_x<s>.mp4`: an in-between frame from RIFE at each skipped step, then RIFE to round(frames / s) pictures - **the only way to speed a take up**; `setpts=PTS/s,fps=24` drops frames and stutters (measured on a flight: 25 % of the steps doubled, 1 % after `--speed`). Never below 1 (config `rife`, GPU lock) |
| `sung_risk.py --vocal lead.wav [--backing b.wav] name=from-to ...` | **before paying for a sung take**: sung seconds, note entries, held notes, longest pause and choir level of each planned piece of the lead-vocal stem -> low / medium / high with reasons (takes with under 4.5 s of singing held, 7 s and more slid); free, about 1 s per second of span - `references/sung-takes.md` |
| `take_motion.py <take.mp4 or folder> [...] [--min 3.0]` | **after every pilot take, before the batch**: does the take move? Mean frame difference, value per second, the middle of the picture; verdict STILL / EDGES / ok, exit 2 on a still. Tripod takes with only looks read 0.2-0.9, rewritten with a timed chain and a moving camera 7.7-10.7 (`references/seedance.md` "Movement") |
| `take_check.py <take.mp4 or folder> [...] [--cuts-ok] [--film]` | **on every take, next to `take_motion.py`**: is something broken? Frozen frames (a stretch that stays within encoder noise of its first frame; at the end = the model's closing freeze, with the last usable second), black, a cut nobody asked for (FAULT, exit 2), and as notes: flashes, doubled frames, soft seconds, burnt-out or dark picture, silence, clipped sound. **Every take that shows a face: add `--head --strip <folder> --from <s> --to <s>`** = where the head turns away or the face is lost (`head_turn.py`, 8 readings per second) and a strip of 16 pictures over the part the cut uses; a turn into profile is where models invent a nose. `--film` reads a finished film (cuts counted, black may open and close it). Thresholds on measured values - the strip stays the last word |
| `head_turn.py <take.mp4> [...] [--from s --to s] [--json]` | the turn of the head (yaw) over a take, MediaPipe on the CPU in its own uv environment: TURN beyond 35 degrees, face LOST; small faces are searched in enlarged cut-outs, four takes at a time. Notes, no verdict - a turn can be wanted. Usually called through `take_check.py --head` |
| `cut_check.py` | where a multi-shot clip cuts and whether it is a hard cut or a dissolve (frame differences: one jump = hard, a run of middling ones = dissolve, also through black): `find()`, `harden()`; CLI `cut_check.py clip.mp4 [--harden]` replaces the blended frames by a hard cut, length and timing kept |
| `master_crops.py` | several people in one place: ONE master picture (`make`, Qwen-Image-Edit from 1-3 references), `use` the chosen one, `crops` = the singles cut out of it (project key `"master"`: `crops` as `w:h:x:y`), `edits` = only mouth / gaze changed inside a crop - seats, place and background stay what the master shows |
| `film_motion.py` | take length and movement of a film, one measure for every film: `measure()` (takes, mean / longest take, movement median, share of still steps), `per_shot()` per project section; `uv run film_motion.py film.mp4 [--shots project.json] [--json out]` - to compare a film with a reference video or earlier films |
| `sheets.py` | contact sheets: `sheet()` start/middle/end per clip with notes (`--frames 6` / `cols=6` to check takes); `shot_sheet()` 20/50/80 % per shot of a film |

## Rules (learned the hard way)

- **One model at a time** (16 GB VRAM, 48 GB RAM): every run goes through the GPU lock; `comfy.lock()` flushes
  ComfyUI on a model change; the night run flushes at every phase start. HuMo 17B does not fit 16 GB. Never kill
  other processes and never delete a lock.
- **LTX prompts:** never "no text" in the positive prompt (garbled letters) - text/letters/logos only negative; one
  light/look sentence matching the start image in every prompt, or LTX jumps to another scene.
- **LTX timing:** clips start 0.25 s before the shot (sluggish start is cut away); the LTX picture runs ~1 frame
  early (`delay_frames = 1`); keep clips <= 121 frames at 1280x704 (RAM). The placement rule is `clips.frame_index()`.
- **Lead-in belongs to the clip, not to the cut.** Raw takes start before their shot (0.25-0.5 s) and the cut skips that
  lead. A finished insert (a composite, a re-timed or already trimmed clip) has none - with a fixed lead in the cut
  script it runs half a second off, and nobody notices because the picture still moves (one insert, three rough cuts,
  2026-12). Write `lead_in` into the `<clip>.json` of everything the cut loads, `0` for finished inserts.
- **One long shot:** render it smaller instead of splitting it - at 1024x576 (`ltx.render(..., w=1024, h=576)`)
  clips of 217 frames (9 s) went through 7 of 7 times; `clips.ltx_max_frames(w, h)` gives the limit, `ltx_fit(...,
  max_frames=)` takes it. Only these two sizes were tried.
- **A take that reads as slow motion:** render it on slowed vocals and show it faster - job audio `"speed": 1.18` (night_run stretches the vocals with `clips.stretch_audio`, the clip json gets `"tempo"`, `clips.frame_index` places it; `clips.ltx_frames(..., speed=)` gives the longer clip). A walk went from 1.38 to 1.57 steps per second with about the same lip score; prompt words ("real-time speed", negative "slow motion") did not speed it up. One of three takes looked unnatural faster - decide per shot.
- **Render a shot at its final length.** A 5 s clip stretched 1.5-1.8x by frame interpolation (ffmpeg
  `minterpolate`) smeared the fast-moving prop in it; the same shot rendered in real time was clean.
- **An action on a hit of the music** (one shot on a track, nobody sings): `ltx.render("moving", img, <the music
  under the shot>, ...)` and name the moment in the prompt: "For the first four seconds she holds her aim
  perfectly steady ... Then, exactly on the loud orchestral hit in the music, she swings ... and holds that pose
  completely still." In 6 of 7 takes the move ended 0-1.2 s after the hit, never before it; one take drifted round
  with no move at all. Not tested: whether the sound or the "four seconds" wording set the time (no take was
  rendered without the music). So render 3-4 seeds, find the frame where the move ends in each take, and shift the
  take in the cut (film-finish `sting.py build --clip-start`).
- **Refining a take the user likes:** the same seed with a slightly changed prompt gives almost the same take
  (same move, same timing); a new seed gives another performance. Change one or the other, not both.
- **Seeds vary a lot:** render 2-4 seeds per sung shot, measure (`mouth.py`), reject clips whose mouth stays closed
  (range < 0.1), apply the measured lag: lag > 0 = mouth late -> show the clip dt = +lag/24 s later.
- **Measurement depends on the vocal curve:** Rhubarb on separated vocals fails in loud choruses (choir, bleed) -
  use `--curve mix` (Rhubarb + loudness) there. Faces in profile are not measurable.
- **Mic canon:** Qwen-Edit draws a second headset boom in about half the variants - `canon.py` rejects them,
  `mic_repair.py` repairs the best one (retouch first; Qwen-Edit alone failed on some images in the reference V5 run).
- **Hosted takes that return their vocal (MAGI-2, Seedance): place them by sound, not by mouth.** Sound against
  the vocal stem gives the offset; the mouth against the song was ambiguous over +-1.5 s and once 1 s wrong.
  `mouth.py follows` only flags takes whose lips are weak (`references/magi2.md`); with a second person in the picture add `--faces 2` (the mouth that moves is measured).
- **Identity comes from the originals, never from generated pictures (no drift chains).** Every picture or take
  that shows a known figure gets that figure's ORIGINAL reference (character library `characters/<name>/`, the
  figure sheet or photo it was defined from) as an image reference, plus its full identity text - also when an
  earlier generated still (a start image, a master, a frame of a take) is passed along for place, light or the
  other figures. A generated still may carry place and composition, never be the only source of a face: each
  generation drifts a little, and a still made from a still adds it up (2026-12: a man's broad round face became a
  narrow long one in a group still, and eleven masters made from that still all inherited the wrong face). Check
  new stills with `face_id.py` against the original references before takes are rendered from them.
- **Cloud models are opt-in:** keys only from environment variables, never printed or stored; dry run by default.
- **Label AI content** in every film (LTX-2 Community License; plugin rule).

Models, timings and the comparison of lip-sync models: `references/models.md`. LTX against MiniMax H3 on the same shots (where movement comes from, small faces, a second stage for LTX): `references/ltx-vs-h3.md`. H3 PRISM from a start image (a hosted model's sung take remade locally: inputs, prompt shapes, parts over 8 s, the model's own sound as a lip check): `references/h3-start-image.md`. A cut inside one H3 take (two shots, one continuous vocal; `minimax.multishot_prompt`, `minimax.h3_length`): `references/h3-multishot.md`. Scene profiles for H3 prompts (music video, 3D animation, dance, drama; MiniMax's 8 official creative skills and T8's directing methods in our words) and the scene catalogue page: prompt-factory `references/h3-scene-profiles.md`. Spoken dialogue (how the audio track must look for H3 lips, MAGI-2 with two speakers in one take): `references/spoken-dialogue.md`.
A seamless long take from several H3 shots, each continuing the end of the one before (context chain, prompt rules, pilot): `references/h3-context-chain.md`.
One place for many shots: a plain Blender model of the set, rendered from every camera and turned into photographs (when it pays, prompts, what held): `references/blender-set.md`.
A Blender blockout or a depth video leading a take in H3 or LTX (which engine follows what, from the blockout to the start image, prompt lines, limits): `references/video-reference.md`.
Night-run job format and the selection hand-off: `references/night-run.md`.
Seedance 2.5 on Higgsfield (hosted, paid per second; ask the user before every job): the CLI, what it costs, the lip-sync limits, the audio check, prompts: `references/seedance.md`. The cut for such takes: film-finish `take_cut.py`.
MAGI-2 on Higgsfield (silent and sung takes, two worlds in one film, placing sung takes, the mouth check): `references/magi2.md`.
Other Higgsfield models and workflows (location stills, character sheets, GIF/SVG, sound effects, 3D props from pictures, fixing one thing in a finished take with `draw_to_video`, `reframe`; media roles, free look-up calls, prices): `references/higgsfield-models.md`.

Muse Video 2 on Higgsfield (hosted, paid; a singer who dances, turns and gestures to our own vocal in one take: recipe, prompt template, what four takes taught, Meta's guide): `references/muse.md`.

Sung takes that must be lip-sync (which hosted model for which shot: Wan 3.0, Happy Wan, Seedance with the black-video trick; feeding the vocal, take lengths, the script prompt, cut lengths, frame rates): `references/sung-takes.md`.
