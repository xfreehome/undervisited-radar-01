# Undervisited Radar

Spot the next Roblox breakout before it breaks out.

Handed one snapshot of Roblox games — visits, favorites, session
length, and two weeks of daily visits — this program names the
undervisited games (under 25,000 visits) most likely to break out
next, in ranked order.

## How it picks

1. **Week profile.** The established games (25,000+ visits) say
   what kind of week this is. Two numbers are measured on them: the
   median ratio of last-week to first-week daily visits, and the
   breadth — the share of them that grew at all. When the week is
   shrinking (median below 0.89, or breadth below 0.21) the answer
   is an empty list, the only answer that can score on a
   no-breakout week. When it is booming (median 1.12 or above) the
   program emits 10 picks; in between, 4.
2. **Game features.** For every eligible game: how strong the last
   three days are, momentum against the three days before, a
   Theil–Sen trend slope, the favorites ratio, session
   length, how fresh the visits are, how steadily the trend rises,
   how sharply visits jumped against the median day, a launch-burst
   term for very new games, and a flag for a single early spike
   that is already fading.
3. **Scoring.** The log features are standardised inside the
   snapshot and combined through a fixed logistic model, fitted
   offline on the 12 public practice snapshots. Games rank by
   score, ties broken by game id ascending, so the output is fully
   deterministic — the same input always gives the same bytes out.

## Hardening

Snapshots in the wild can carry malformed records: negative daily
counts, non-finite numbers, missing fields, histories shorter than
14 days. Every value is scrubbed to a safe default before it is
used (bad daily counts become 0, bad sessions fall back to 10
minutes), every log and division is guarded, and the program
always writes a valid answer file instead of crashing — one bad
game can never zero out a whole case.

## Usage

```sh
python3 main.py
```

The program reads every `*.in` file in `/input/` and writes one
`{"ranked": [...]}` answer per file to `/output/<id>.out`, using
the input file's own stem. With no input file at all it still
writes `{"ranked": []}` to `/output/answer.out`. At most 10 ids
per answer, each an eligible game, each listed once.

Python 3.13, standard library only, no network, no randomness.

## Validation

```sh
node cli/makefun.mjs grade-local --kit . --bot <path-to-this-repo> --driver docker
```

Offline leave-one-out estimate on the 12 public practice
snapshots: mean DCG 0.553 (pass@0.4 on 7 of 12 cases), identical
under the median-only gate and the breadth gate at 0.21. Direct
checker on the 13 public examples: mean DCG 0.596 (0.562 on
p01–p12). The breadth threshold 0.21 is the maximum-margin
separator on the practice weeks (no-breakout max 0.183, quiet min
0.243): the quiet week p03 (breadth 0.243) now scores 0.41 with
4 picks instead of 0, and all three genuine no-breakout weeks
still score a perfect 1.00 via the empty list.

## Badges

[![Undervisited Radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xfreehome/undervisited-radar-01/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xfreehome/undervisited-radar-01/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## License

MIT — see [LICENSE](LICENSE).
