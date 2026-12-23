# Writing a Bunty reel (the brief for whoever writes scripts/daily)

Written 2026-12-20 after the review of the first 16 Bunty reels. Use this as the prompt when writing new daily
scripts, by hand or with a model. `tests/test_daily_plan.py` checks the mechanical parts.

## Why this exists (Instagram numbers, 60-day report of 19 Dec 2026)

| Reels | Count | Median views | Saves per 1k views | Shares per 1k views | Avg watch |
|---|---|---|---|---|---|
| Nov tips (frameworks, sample answers) | 31 | 1,778 | 5.7 | 3.0 | 14.3 s |
| Dec roast | 10 | 1,688 | 2.3 | 2.3 | 15.2 s |
| Bunty v1 (13-19 Dec) | 16 | 1,664 | 0.85 | 0.72 | 11.8 s |

Views held. Saves and shares (the signs that a viewer found something worth keeping or sending) fell 4-7x, and
comments were 0. The jokes worked; the tips were things everyone already knew: come 15 minutes early, be polite at
reception, don't lie on the resume, ask for leave in advance. The best saved reels ever (26 Nov tell me about yourself:
58 saves, 33 shares; 14 Nov 3 apply a day: 34/25; 4 Nov apply the day it's posted: 25/18; 12 Nov service bond: 17/7)
each gave a named method, a sample line or a fact the viewer didn't have.

## The six checks every script passes

1. **Myth (`# myth:` line).** Bunty does what a normal, sensible fresher actually does or believes. Not rude, lazy or
   stupid. The viewer should think "main bhi yahi karta hoon". If only a fool would do it, the fix is obvious.
2. **Value (`# value:` line).** Isha's fix carries one thing most viewers don't know: a number, a named filter, portal,
   app or form, an exact sentence to copy, or the insider reason ("referral form mein job ID daalni padti hai").
   If the fix is common sense (be on time, be polite, dress neat, don't lie, check twice), drop the topic.
3. **The why.** Isha's line says in a few words why it works ("HR shuru ki applications pehle dekhti hai").
4. **Card.** The specific, copyable thing, at most 60 characters (about 3 lines on screen). Names and numbers, not
   advice words like "confidence" or "tameez".
5. **Hook card.** `BUNTY PART N:` + the myth or the stake as a short question, with the number when there is one
   (`3.6 LPA, 30K MAHINA?`, `200 APPLY, 0 CALL?`, `GMAIL WALI HR?`). Not a topic label (`GROUP DISCUSSION`,
   `ONLINE INTERVIEW`). At most 7 words in all.
6. **Description = the long version.** The save-worthy part: the exact steps (1, 2, 3), the filter names, the template
   text, the helpline. This is what people come back for.

7. **Line 1 in 5 words or fewer (a test, 2026-12-23).** Open on the mistake or the offer itself, no scene-setting
   ("Topic hai...", "Time khatam..."). On 12 YouTube Shorts, a first line that took longer to say went with fewer people
   staying (rank correlation -0.68); the four 5-word openers kept 38-43%, the 7-word ones 22-35%. 24-30 Dec tests it: `python tools/youtube-publisher/review.py`.

8. **The viewer is right, the boss or the system is absurd (a test, 2026-12-23).** In the old scripts Bunty is wrong and gets
   corrected. In the breakout Shorts of small channels the worker does everything right, gets a silly reward for it, and
   ends with one calm line the boss can't answer. So: Bunty does what a decent employee does, the boss takes advantage,
   Isha says the line that turns it, the boss is stuck. The viewer should think "ye mere office mein hota hai", not "main
   galat hoon". Mark such a script `# test: breakout`. Take the situation from a breakout, never its lines.

## Facts

- Only things that are true across India and checkable. Give money as ranges with "lagbhag" and "company pe depend".
- No legal promises ("bond illegal hai"). Say what to ask for and get in writing.
- Name real, public tools where they help (DigiLocker, EPFO/UAN, LinkedIn and Naukri filters, AmbitionBox, 1930 /
  cybercrime.gov.in). Never name a real company as a scammer or a bad employer.

## Topics by reach (YouTube, 2026-12-23; numbers in job-shorts-playbook/NICHE.md)

What an ordinary recent Short from a channel under 20k subscribers gets (median views; share over 10k):
Gen Z vs manager 7,910, 46% (only 13 videos); sarkari vs private 893, 14%; PF 501, 10%; resignation and notice 487, 9%;
extra kaam 412, 6%; interview comedy 249, 0%; interview tips 200, 5%; job vs business 164, 9%; CTC 139, 2%;
first salary 109, 0%; **job scam 73, 11%; resume tips 61, 0%**.
So resume and scam reels are for saves on Instagram, not for reach: at most one of each a week. Not used yet: probation extended again,
sick leave proof, comp off for Sunday, exit interview, "recession" appraisal, reply-all. Refresh the list with
`python tools/youtube-publisher/trends.py` (about 2,000 of the day's 10,000 quota units).

## Topics by saves, best first (Instagram)

1. Money and offers: CTC vs in-hand, PF transfer, bond, salary date, notice period, stipend in writing.
2. Scams: task scam, fee for a job, fake HR on gmail, course "guarantee", WhatsApp/Telegram jobs.
3. Job search mechanics: posting freshness filter, job ID in referrals, resume keywords, ATS-safe resume, LinkedIn
   headline, application email format.
4. Documents and joining: DigiLocker, originals, offer letter on mail.
5. Interview and office moments, only with a non-obvious line to copy (GD summary, asking a senior for "the 2 questions
   in your round").

When one reel gets 3x the median or 5+ saves per 1k views, write the next few on the same kind of topic.

## Beats and limits (unchanged, the test checks them)

- 38-70 spoken words (20-28 s at 2.8 words/s); short lines, everyday Hinglish for low-to-mid literacy viewers.
- Order: Bunty's line, the consequence with `[stamp: ...]`, `Riya: Ruko! Phir se. [rewind]`, Riya's fix with
  `[card: ...]`, the reaction with `[ok: ...]`, Bunty's whispered joke.
- `# cast:` two of arjun, bunty, verma, malhotra (Riya is Isha and always present); `# set:` one of
  public/backgrounds/sets, both reels of a day share it, no set twice.
- Mark a rewritten script with `# rewrite: v2` plus its `# myth:` and `# value:` lines.

## How to judge

Wait 5-6 hours after posting. Compare saves and shares per 1k Instagram views against Bunty v1 (0.85 and 0.72) and the
November level (5.7 and 3.0). Views alone can't tell whether a reel was useful.

## Still to rewrite (old style, 31 Dec 2026 to 31 Jan 2027)

One reel a day from 31 Dec to 13 Jan was replaced on 2026-12-23 (`# test: breakout`); leave the other one of those days alone,
it is the comparison. Common-sense fixes worth replacing after that: 15 Jan (cafe interview), 18 Jan (phone silent, waiting room),
20 Jan (mute, WFH time), 22 Jan (wrong room), 23 Jan (old resume, resume photo), 25 Jan (email ID, PPT),
29 Jan (presentation, umm), 31 Jan (first day, probation).
Already close to v2 and need only sharper detail: 26 Jan pm (setting se job), 30 Jan (notice period).
Write 14-31 Jan after the breakout test is read (17 Jan): sarkari vs private fits 16 Jan (living room), 26 and 27 Jan.
New scripts are due before 1 Feb 2027, when the am slot falls back to the AI reel and pm makes none.
