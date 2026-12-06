
## The top of the mail (dashboard.py, 2026-11-27)

The user found the old mail unreadable (a wall of numbers, "success" even on a broken reel). The mail now opens with:

1. **Verdict** (also the subject): the worst thing tonight, else how yesterday's reel did.
2. **Look at these first**: posting failures, the voice check, a TTS model fallback (quota), a missing episode file for
   tomorrow, yesterday's reel vs the usual (flop / hit), followers flat for 3 days, a profile link nobody taps, a
   YouTube views drop, tokens, and the `watch` notes of recent `changes.toml` entries. Passing checks share one line.
3. **Five numbers** against `[dashboard.targets]` (this week vs the week before, with an action when below):
   views at 24 h, saves+shares per 1,000 views at 24 h, followers per 1,000 views, watch time, people who came to us.
4. **Charts** (matplotlib PNGs inline; Gmail drops SVG/scripts): views at 24 h per reel vs the usual, saves+shares per
   1,000 views, followers. Reels are compared at the same age (~24 h, from the stats snapshots), never by totals.
5. **Where people drop off**: the profile path and the comment -> DM path, each with step-to-step rates.
6. **What changed**: `changes.toml` (what / why / watch) and the human commits of the last 3 days.

The old tables follow as "Details". `--preview FILE` writes the mail as one HTML file with the charts inline.
If the dashboard fails, the plain report still goes out.

Second pass (same day, user: "less text, simple words"): the mail is only the short part (Tonight chips, Fix, This week
tiles + "Do this week", charts, drop-off lines, Changed lately); every old table goes to `all-numbers-<day>.html`.

## Each post, every platform (2026-12-06)

The mail now shows the last 7 posts of each platform with their numbers as they are now (Instagram reels, YouTube
Shorts, Facebook reels, Threads posts, LinkedIn posts), then "Last reel: how long people watched": % watched and %
swiped away per platform in its own color, and YouTube's retention curve.

- Instagram's swipe number is the media insight `reels_skip_rate` (swiped in the first 3 s), added to `media_metrics`.
- YouTube's "Stayed" is engagedViews / views. The per-video Analytics query (`video_metrics`) needs `sort` with
  `dimensions=video`; without it every metric came back HTTP 400, so engagedViews / shares / subscribersGained were
  never in a report before this fix. The retention curve is `audienceWatchRatio` by `elapsedVideoTimeRatio` for the
  newest Short that has one (YouTube draws it 2-3 days late, and only with enough views).
- The reel's length (for Instagram / Facebook % watched) comes from the same day's Short (`contentDetails.duration`).
- A LinkedIn post's date is read from its share id (`id >> 22` = ms since 1970). A post LinkedIn sends no numbers for
  still gets its row, with "–".
- Facebook gives no swipe number; Threads and LinkedIn posts are text, so no watch numbers.

## LinkedIn per post (2026-11-27)

The report now sends `{"organization": "...", "shares": ["urn:li:share:...", ...]}` (newest first, up to 20) to the
stats webhook. Set up in Make on 2026-12-05 (stats scenario 10219832; the LinkedIn connection needed an extra
permission, granted the same day):

1. Webhook → LinkedIn **Get the Company Share Statistics** (Page totals) → LinkedIn **Get the Statistics of Shares**
   (Shares = mapped `{{1.shares}}`, limit 20; one bundle per post) → Tools **Text aggregator** (source: that module,
   separator `,`, one row per post: `{"urn": "<Share URN>", "impressions": <Impression Count>, "unique_impressions": ...,
   "clicks": ..., "likes": ..., "comments": ..., "shares": ..., "engagement": ...}`) → **Webhook response**.
2. The response body ends with `"posts": [<aggregator text>]`. Make has no `toJSON` function, so the rows are written by
   hand; an empty count leaves `"likes": ,`, which the report reads as null.
3. Checked 2026-12-05: 5 seed URNs came back with impressions, clicks, likes and engagement each.

Post URNs are kept in the stats history (`li.post_ids`, numbers in `li.post_stats`); `[linkedin] seed_posts` holds the
ones from before 27 Nov. `followers` (added 2026-12-05) is the SUM of "Get the Follower Statistics over Time" (daily,
from 2026-11-20) organic gains, through a Numeric aggregator: LinkedIn's numbers lag ~2 days. `networkSizes` through
"Make an API Call" doesn't work (Make re-encodes the URN in the path).
