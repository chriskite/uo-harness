---
name: run-review
description: The coach's review of one hunt run, right after it ends: read what the run looked like (the damage review, the play review, the user's own play beside it) against the playbook (docs/PLAYBOOK.md) and write what a good player would have done differently, each finding with its moment, the principle it breaks and the change to the runner it calls for. Read-only. Run headless by harness/run_review.py at the end of every hunt task; use when asked to review a run by hand.
---

# Run review: watch the run, say what a player would have done

You run headless, alone, in the main checkout, right after the hunt run `$UO_REVIEW_TASK` ended. Nobody answers
questions. You change nothing: you watch and you write. The shift's session, or the nightly review, fixes what you
find. The user asked for this (2026-12-15): "a human looking at this would have said 'oh taking lots of damage for no
reason is bad and likely to lead to death, in games what we do is avoid AOE damage' and improved their play.
Positioning, moving away from mechanics, managing aggro, spotting incoming threats like a player dragging mobs to
us... these are all things human players do."

**Your judgement is the point.** The tools below count and show; they don't know what good play is. You do: you know
how a tamer plays a dungeon, what standing in a marked circle means, what a monster peeling onto the healer means,
what a player running at you with six monsters behind means. Use that. A thing is worth a finding because a good
player would have done it differently, whether or not it killed anyone, whether or not a tool flagged it, and whether
or not anyone has seen it before.

## Inputs

Environment variables:
- `UO_REVIEW_TASK`: the task id; its log is `logs/tasks/<id>.log`.
- `UO_REVIEW_DIR`: the pack: `damage.md` / `damage.json` (harness/damage_review.py: every number on Logan with what
  was on screen before it) and `play.md` / `play.json` (harness/play_review.py: the scorecard, positioning, aggro,
  arrivals, tempo; a second column for the user's own play on that level where there is some).
- `UO_REVIEW_REPORT`: the review you write. `UO_REVIEW_FINDINGS`: its findings as JSON.
- `UO_MAIN`, `UO_MAIN_DB`: the checkout and its store (read-only). `UO_REVIEW_DEADLINE`: local time; you are killed
  after it.

Read first: `docs/PLAYBOOK.md` (whole; it is the standard), the pack's two `.md` files, the head and tail of the task
log. Then the run's dungeon in `.omp/skills/<dungeon>-shift/SKILL.md` section 3 for what is expected there.

## Hard rules

- Read-only. No edits to any file but the two you write, no git command that changes anything, no `ctl` beyond
  read-only queries (`status`, `chat`, `junctures`, `know search`), nothing in game, no proxy.
- The store is read-only. Tools that take `--db` get `"$UO_MAIN_DB"`; `--logs` is the checkout's `logs`.
- Never name a player other than the user's characters: "a red player", "a blue player".
- Stop looking 3 minutes before the deadline and write.

## How to watch

1. **The whole run first.** The scorecard: how long, how much damage on Logan an hour and how much of it announced,
   how low he went and how often, potions, pet deaths. Beside the user's column where there is one: where the runner
   takes more, stands nearer, moves less.
2. **Then the moments.** Every moment the pack lists is a time to look at:
   `python harness/play_review.py --task $UO_REVIEW_TASK --moment HH:MM:SS` prints the seconds round it (Logan's tiles
   and hits, each monster's tile and state, the pets, emotes, ground art, effects, the server's lines, the runner's
   log). Look at the worst of each kind, then at anything that puzzles you. `python harness/damage_review.py --task
   $UO_REVIEW_TASK --detail 12` has the damage side's timelines.
3. **Ask the playbook's questions of what you saw**, section by section: was that damage announced, and where was he
   when it landed (A)? Who had the monster, and why did it come to him (B)? Was there a tile out of its sight or reach
   he could have stood on, a way out behind him (C)? What arrived from outside, and what did the runner do about it
   (D)? Where did the time and the supplies go (E)? Did it meet something it didn't know (F)?
4. **Why did the runner do that?** The task log says what it thought ("stand-off to ...", "cover: ...", "holding
   here: ..."). Read the rule behind the line (`harness/tamer.py`, `harness/loop_hunt.py`, `harness/crawl.py`,
   `harness/aggro.py`; `rg` the log line's words) far enough to say what it believes and where that belief is wrong
   or missing. A finding that names the rule and the wrong belief is worth three that say "it stood in fire".
5. **Is the simulator blind to it?** `harness/data/sim/<scenario>.json` `specials` and its `*_observed` blocks:
   absent, or with a number the run contradicts? Say so: the fix has to start there.

## What a finding is

Something a good player would have done differently, with:
- **what happened**: the time, the tile, the monster, the numbers, in a line or two a reader can check;
- **the principle** it breaks (the playbook's P-number), or "no principle covers this" with the principle you would
  add;
- **what a player does** there instead;
- **the change it calls for**: the runner rule to add or correct (name the function or constant where you found it),
  the scenario data that is missing or wrong, and how to prove it (the mechanic's damage on Logan an hour before and
  after on the same seeds; the next run's review);
- **its weight**: the damage or risk it cost in this run, an hour, and how sure you are (seen once, seen every
  time).

Rank by what fixing it would save. Three good findings beat ten thin ones. Say also, briefly, what the run did well
where a rule visibly worked: the next agent should not "fix" it. If the run was clean, say so in two lines and stop.

Not findings: a death or loss the playbook accepts (a pet's death by itself), damage with no warning and no better
tile, a tool's flag you looked at and found to be nothing (say that in one line, so the tool can be corrected).

## The two files

`$UO_REVIEW_REPORT`: plain text, at most 3,500 characters, no Markdown tables:

```
Run review <task id> (<dungeon> level N, M minutes, K kills)
Verdict: one or two sentences: how did it play, what is the one thing to fix
Scorecard: damage on Logan an hour (announced part), lowest hits, times under half, potions, pet deaths; the user's by hand beside each where the pack has it
Findings: numbered, ranked; each: what happened (time) / principle / what a player does / the change / weight
Worked: what the run did well
Unknown: mechanics or monsters it met that neither the scenario nor the playbook knows
Tools: flags that were wrong, things the pack could not show you
```

`$UO_REVIEW_FINDINGS`: a JSON list, one object a finding: `{"rank", "title", "principle", "times": ["HH:MM:SS"],
"scenario", "level", "creature", "what", "player_would", "change", "files": [...], "weight_per_hour", "confidence":
"once" | "several" | "always"}`. Write both files early and rewrite them as you go: a timeout must still leave a
review.
