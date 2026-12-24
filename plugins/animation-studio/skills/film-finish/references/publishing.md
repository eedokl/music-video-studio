# Publishing a finished film: YouTube, Shorts, social platforms

Learned on "After the Wedding" (2026-12, a Claudia music video about a real AI report: 11,000 views and 98
subscribers in the first day, six Shorts, Bluesky, Instagram). The user creates every account and types every
password and code; Claude writes the texts, builds the files, checks what is live and never posts.

## The release package (build it before the upload)

| File | Tool | Notes |
|---|---|---|
| film master 1920x1080 | the film's own build | YouTube in 1080p; the version WITHOUT burned-in lyrics is kept for the clips |
| subtitles `.srt` | `subtitles.py` | the lyrics as captions (upload under "Subtitles") |
| 3-4 thumbnails | `thumbnails.py thumbs.json` | different in kind (a joke, a feeling, a before/after); see below |
| 4-6 Shorts 9:16 | `release_clips.py release.json` | 10-30 s, a hook in the first 3 s, the big lyric lines, the film's cards |
| one square clip | same spec, `"format": "square"` | LinkedIn / feeds; plays muted, so the hook stays on the whole time |
| a song tail | `ring_out.py` | only if the song stops dead under the end card (`--chord`, check: no BUMP) |
| `UPLOAD.md`, `SOCIAL.md` | written per film | fields and texts to copy, in the user's language, platform texts in the audience's language |

A Short may come from a take that is NOT in the film (an alternative or a probe the user liked): `"source"` +
`"source_at"`. When the point of a shot is at the picture's edge (a world falling apart behind her) use
`"frame": "full"`; the face window cut it away.

## YouTube upload (what goes where)

- **Title**: the hook first, the song name after a bar: `The AI Agents Planned a Wedding. Nobody Was Watching. |
  After the Wedding (AI Music Video)`. Main language = the audience's (English); a German title and description go
  in as a **translation** (Studio -> Languages), not as the main title. A browser set to German shows the
  translation - check the real main title with oEmbed (below), not with the watch page.
- **Description**: two lines that tell the story, the source with a link (a report: name and URL), lyrics, credits,
  "Made with AI" and how; hashtags at the end (3-5).
- **Altered or synthetic content: Yes.** YouTube shows "AI notice" under the title; on Shorts it can appear a day
  later.
- **Thumbnails: upload all of them** as "Test & compare" (since 2026 shown as "dynamic thumbnails"). YouTube shows
  each viewer the one that works for them and reports "optimal for x %". Do not end the test and do not swap a
  thumbnail while it runs. On this film the director's favourite (quiet, emotional) got < 1 %, the cheeky one
  (knife + sunglasses + cake, "I'M BRINGING THE CAKE.") 100 %; overall the difference was small.
- **End screen** (last 5-20 s, over the end card): "subscribe" + "best for viewer"; elements may not overlap, the
  video element cannot be resized - put the subscribe circle and the video element where the end card is empty.
- **Info cards**: none at the start; later one playlist card near the end.
- **Schedule**: 17:00 the user's time (Europe) reaches Europe in the evening and the US east coast at noon.
- **Playlist** for the series; Shorts go into it too.

After it is live:
- a **pinned comment**: the source link, thanks, and a question that invites answers ("Which moment got you: ...?");
- answer every comment in the first 48 hours, heart the rest;
- skip spam, sermons and claims about real people; never argue about who the "real" singer is.

## Someone else's character

If the film uses a character the user did not invent (Claudia is anabology's character), say so from the first
minute: "Fan-made: Claudia is anabology's character - go check out the original series." in the description, the
pinned comment and every profile bio. On this film the commenters took the video for the original series and one
claimed to know the "real artist" - the line came only afterwards. Never put another creator's name or title into
the tags.

## Shorts

- Title: the hook + `#shorts` + one topic hashtag (`The AI is totally fine. #shorts #ai #aimusicvideo`).
- Description: one line about the film, `Full video: <link>`, then topic hashtags (`#AIagents #OpenAI #AIsafety`).
- **Related video** = the main video (the link under the Short - the most important field); tags optional.
- AI content: Yes. Playlist: the series.
- One Short every 1-2 days while the main video is being recommended; the first one the day after the upload.

## Answering "what tools did you use?"

The most frequent question. Answer with the method, not model names: reference sheets of the character, a video
model that takes the **sung vocal stem** as audio input, takes 1-2 s longer than the shot and cut from the middle
(starts and ends drift), long shots continued from the last frames of the take before, every take checked frame by
frame and re-rolled, upscaled, cut and text in code (Python + ffmpeg). "One home PC with a 16 GB card, overnight" is
true and answers the "fast hardware?" comment.

## Platforms (new accounts)

| Platform | Start | What works |
|---|---|---|
| **Bluesky** | at once | display name, bio, banner, avatar; follow 30-50 people of the topic first (no recommendation algorithm: followers and hashtag feeds only); the clip as video + alt text, link in the text, 1-2 hashtags; posts cannot be edited |
| **Reddit** | after 1-2 days | new accounts are filtered: comment honestly in the subreddit first (20-50 karma); r/aivideo = the video + a first comment with the story, the workflow and the fan-made line; one discussion post in ONE topic subreddit (r/singularity or r/OpenAI) 3-5 days later; read each subreddit's rules (flair, self-promotion days) |
| **TikTok / Instagram Reels** | at once | the Shorts unchanged; a link only in the profile bio ("Full video: link in bio"); AI switch on every clip (TikTok "AI-generated content", Instagram "Add AI info"); original sound, no platform music; choose a cover frame; creator account on Instagram; captions with 4-5 topic hashtags (a caption can be edited on Instagram, not the clip) |
| **X** | at once | new accounts get little reach; replies under big posts of the topic bring more than own posts |
| **LinkedIn** | after holidays | the square clip uploaded directly (not a link), neutral text about the report, the link in the first comment; it need not say who made it, but never pretend someone else did |
| **Discord** | only where the user is active | showcase channels only |

Mistakes seen: a post sent as a **reply under a stranger's post** (Bluesky: the composer was still in reply mode) -
delete it and post anew; a link-card post without the video; the Bluesky text pasted into an Instagram caption (links
are not clickable there, hashtags missing).
Do not: the same text in many subreddits at once, links under other creators' videos, asking for votes,
overstating the source ("AI went rogue").

## Checking what is live (no login)

- **YouTube main title**: `https://www.youtube.com/oembed?url=<watch url>&format=json` -> `title` (the main
  language, never the translation).
- **YouTube description, tags, category, length**: in the built-in browser on the watch page,
  `ytInitialPlayerResponse.videoDetails` (`shortDescription`, `keywords`, `lengthSeconds`) and
  `.microformat.playerMicroformatRenderer.category`. On the `/shorts/<id>` page the related-video link is an `<a>`
  to the main video's id. Comments load only after scrolling the page in steps (`scrollTo(0, 900)`, wait,
  `scrollTo(0, 2200)`, wait, then larger steps).
- **Bluesky**: `https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=<handle>` (name, bio, banner,
  counts) and `app.bsky.feed.getAuthorFeed?actor=<handle>` (text, `embed.$type` video or external link,
  `record.embed.alt`, `record.reply` = it is a reply - check its parent).
- **Instagram**: the profile and reel pages show bio, caption, "AI info" and "original audio" without login
  (decline optional cookies).

## UPLOAD.md / SOCIAL.md skeleton

UPLOAD.md: files (master, srt, thumbnails, Shorts) - title, description, tags, settings page by page (details,
video elements: subtitles, end screen, cards; checks; visibility + time) - after the upload (pinned comment, first
hour) - Shorts table (day, file, title, link once posted) - thumbnails (all as a test). SOCIAL.md: accounts and bio,
order by day, one text per platform and post (clip named), what not to do, the second-language texts.
Mark each Short / post with its link once it is online.
