# SRX Splice

Moderator and broadcaster commands:

- `!srx splice on`: enable Splice and immediately replan the pending queue.
- `!srx splice off`: disable Splice and remove pending automatic fillers.
- `!srx splice 33`: save catalog song #33, using the same lookup as `!srx 33`. This saves a pool entry rather than a manual request.
- `!srx splice remove 33`: remove that pool entry and its pending automatic copies.
- `!srx splice clear`: empty the pool and remove all pending automatic copies.

There is no list subcommand. Adding a number twice does not duplicate it. Missing catalog numbers are rejected. Manual copies and currently playing audio are preserved by pool edits and disabling Splice. Turning Splice off leaves the manual requests in their current order.

## Queue policy

Short front runs stay in their normal request order. Once the front reaches three consecutive songs from one requester, including successful playback history and the current song, that requester yields to waiting requesters. The pending queue then takes turns until drained or Splice is disabled. Each requester's own songs remain in request order. New arrivals join the turns; repeatedly requesting does not keep pushing that person's newest song to the front.

Example: A is playing with A2, A3, B1 pending. Splice changes the pending queue to B1, A2, A3. With additional B2 and C1 requests, it weaves B1, C1, A2, B2, A3.

When viewer requests cannot break a run, a saved splice song is inserted after three consecutive songs from the same requester, before a fourth. No filler is appended after the last viewer request. Playback history counts successful audio starts (skipped songs that already started count); failed starts do not count. Autoplay, system songs and automatic splice songs reset the requester streak. History is tracked even while Splice is off so enabling mid-run works.

Saved songs are randomly selected with weights favoring fewer plays and older last-played timestamps. Pool songs remain saved after use; playback updates their statistics. Already-playing songs, manual queue duplicates, missing catalog entries, songs on the existing SRX cooldown and temporarily failed fillers are excluded. Existing planned fillers stay stable where still useful. If no filler is eligible, the viewer queue continues normally. A pool song is reserved at most once per queue plan; planning runs again as playback advances.

Catalog and paid YouTube requests both participate. Request costs, per-user limits, refunds and normal autoplay remain unchanged. Fillers do not consume viewer request capacity. Explicit moderator hot-queue entries retain next-to-play priority. Failed fillers are temporarily excluded for five minutes instead of entering the paid-request retry/refund path. Pool edits or disabling Splice during a filler download prevent stale automatic playback.

## Persistence and verification

The pool and its playback counts/timestamps are atomically saved to `data/srx_splice.json`. The enabled setting is not saved: every bot restart starts with Splice off. Live streak/turn history also starts fresh on restart.

Tests: `python -m unittest tests.test_srx_splice tests.test_audio_dependencies`. Tests use temporary pool files and mocked audio/download/Sheets boundaries; they never play audio or send chat messages.
