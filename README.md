# Undervisited Radar

Rank the next Roblox breakout — before it breaks out.

Given one snapshot of Roblox games (visits, favorites, session length,
and 14 days of daily visits), this program picks the undervisited games
(under 25,000 visits) most likely to break out next, and ranks them.

## How it works

1. **Week-kind gate.** Established games (25,000+ visits) reveal what kind
   of week this is: the median ratio of their last-7-day to first-7-day
   daily visits. On a no-breakout week (median growth below 0.89) the
   answer is an empty list — the only answer that can score there. On a
   viral week (1.12 or above) it emits 10 picks; otherwise 4.
2. **Features.** For each eligible game: recent momentum (last-3-day
   level, momentum vs. the previous 3 days, 7-day growth), a Theil–Sen
   trend slope, a damped-growth projection of future visits, favorites
   ratio, session length, recency of visits, trend consistency, a jump
   ratio, a launch-acceleration term for very new games, and a
   spike-fade flag for games whose one early spike is already fading.
3. **Scoring.** Log features are z-scored within the snapshot and fed
   through a fixed logistic model (weights fitted offline on the 12
   public practice snapshots). Games rank by score, ties broken by
   game id ascending, so the output is fully deterministic.

## Usage

```sh
python3 main.py
```

The program discovers the single `*.in` file in `/input/`, reads the
snapshot, and writes `{"ranked": [...]}` to `/output/<id>.out`
(same id stem as the input). At most 10 ids, each an eligible game,
each listed once. If anything goes wrong it still writes a valid
`{"ranked": []}` answer instead of crashing.

Python 3.13, standard library only, no network, no randomness.

## Validation

```sh
node cli/makefun.mjs grade-local --kit . --bot <path-to-this-repo> --driver docker
```

Offline leave-one-out estimate on the 12 public practice snapshots:
mean DCG ≈ 0.55 (pass@0.4 on 7 of 12 cases); the week-kind gate was
correct on all 12 practice weeks, including a perfect score on
no-breakout weeks via the empty-list answer.

## Badges

[![Undervisited Radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xfreehome/undervisited-radar-01/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xfreehome/undervisited-radar-01/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## License

MIT — see [LICENSE](LICENSE).
