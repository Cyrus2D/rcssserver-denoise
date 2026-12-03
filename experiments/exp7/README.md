# Exp7 · Value of accurate observations

[All experiments](../README.md) · [The complete experiment matrix](matrix.json) · [Manual server example](server-example.conf) · [Launch verification](verification.md) · [Match results and configuration matrix](reports/report.html)

## Results at a glance

The setup isolates how much information can improve the current Helios team's
decisions. Compact per-player records verify which settings and exact fields
each team received. The [match report](reports/report.html) compares the two
setups in each group by expected win rate and average goals. When settings
differ, the same Helios team plays with each setup on both sides of the field.
The report combines both assignments and shows the results by field side in
the group details.

[What we learned](reports/report.html#takeaways) summarizes the strongest
results and gives the confidence ranges. Wider sight and teammate messages
with adaptive view helped in both noise modes. For prediction, ball velocity
during sighting gaps is the first target. Replacing unseen-player position
with exact values hurt under the current decision rules.

[Earlier models vs exact data](reports/report.html#earlier-experiments) compares
each model’s live error reduction and expected win rate with the closest
Exp7 exact-input test.

## Setup

Both sides use the same Helios binary and standard decision code. Gaussian
ranges use the acknowledgment-aware Exp6 localizer. No learned weights or
old datasets are required. Exact state is read only under the enabled mask
on the matching simulation cycle. Both sides receive the reference packet
to keep delivery conditions symmetrical. This packet never replaces the
sensory world model.

- **Fresh** replaces only an existing visual measurement for an explicitly
  identified target. For self, the selected sensor state is exact throughout
  PlayOn. Exact self position is available before localizing other objects.
- **Stale** replaces selected current fields of a still-valid target that
  was explicitly identified in the current PlayOn block. A current
  sighting already matched to that track excludes it from this branch.
  Observation counts are preserved by default.
- **Missing** fills only an absent velocity or body field for a currently
  observed target. This explicitly gives the added field current validity.
- **Scope** can select teammates or opponents for player fields. It leaves
  self and ball policies independent. **Age** is an optional policy for the
  stale, corrected position count. The original last-seen count stays intact.

The two noise modes preserve the stock sensor and field-fading rules. The
view cone and see cadence can change independently. The hearing switch
controls incoming teammate payloads only. Extended missing-field games keep
uniform numbers on both teams so a named player can lack a motion or body
field. The server shuffles complete command batches with its own recorded seed.

With 100 pairs, the treatment plays 100 games on each side. Each asymmetric
pair uses the same simulator, player-type and command-order seeds. Actual
observations and trajectories can diverge because both actions and RNG
consumption depend on the match. Symmetric mirror groups use distinct seeds.

## Steps and reports

| Selection | Groups | Games at 100 pairs | Purpose |
|---|---:|---:|---|
| `--stage calibration` | 20 | 4,000 | Mirror controls and direct noise, view and hearing comparisons |
| `--stage fresh` | 36 | 7,200 | Exact self, player and ball measurement combinations |
| `--stage interaction` | 40 | 8,000 | Repeat selected fresh interventions with different views/hearing |
| `--stage stale` | 20 | 4,000 | Exact hidden-target estimates in visual gaps |
| `--stage extended` | 28 | 5,600 | Split cone/cadence, teammate/opponent, missing fields and stale ages |
| `--stage core` | 40 | 8,000 | Calibration plus the ten priority fresh interventions in each noise mode |
| `--stage main` | 116 | 23,200 | Everything except the extended groups |
| No stage filter | 144 | 28,800 | Full matrix |

## Reproduce

Build rcssserver and install librcsc before building Helios, using the three
`denoise` working trees with the Exp7 changes. Use the rebuilt binaries in
their `build` directories. The runner can also take explicit paths via
`--server` and `--base-bin`.

```bash
cd /home/nader/workspace/denoise/AutoTest2D
M=../rcssserver-denoise/experiments/exp7/matrix.json

./test.sh --suite "$M" --stage core --plan
./test.sh --suite "$M" --stage core -n exp7-core -p 16000 -t 10
./result.sh exp7-core
./result.sh exp7-core/fresh-self-pos-q-a-hear
```

Use `--group GROUP` one or more times to select named groups. Runner output
goes under `AutoTest2D/out/NAME`. Each group keeps score logs in `result.d`,
validated per-game records in `games`, and its aggregate in `summary.json`.
The displayed win percentage counts a draw as half a win and orients each
score as treatment vs control. Intervals use the two-game seed pairs.

Interrupt with Ctrl+C and rerun the same command to resume. Completed games
are verified and skipped. Use a new name for a different matrix selection
or binaries. Failed attempts retain their own scratch folder and diagnostics.
A sent-off player can close its audit early when another observer confirms
the referee's red card. The match score still comes from the server.
The runner discards only its own validated temporary attempts after their
scores and per-player summaries are saved. Zero delivery or zero application
for an enabled field is flagged in the group summary. A full-length group
with no requested teammate delivery stops for inspection.

By default every game uses the compact audit. For sparse CSV inspection,
add `--sample-pairs 1 --keep-samples` to keep the first two games per group.
These logs omit the raw protocol stream and landmarks. Without
`--keep-samples`, sampled CSVs are finalized and checked then removed with
the attempt. Existing experiment datasets live outside the runner's output.

### Refresh the results report

Build a new snapshot from the validated game records:

```bash
cd /home/nader/workspace/denoise/rcssserver-denoise
python3 experiments/exp7/reporting/build_report.py \
  ../AutoTest2D/out/exp7-core ../AutoTest2D/out/exp7-next
```

Open [the generated report](reports/report.html) to compare setups. The
**By field side · all settings** view shows one on/off column per field and
per side. Download the full settings as CSV from the report.

### Passing settings manually

The manifest is the usual way to pick sides and masks. Its view names are
`adaptive`, `adaptive-every`, `wide` and `wide-every`. An entry can set
shared values in `set` and override only differences under `treatment` or
`control`. `fresh`, `stale` and `missing` take lists of field names.

For a single legacy AutoTest2D run, `test.sh --server-config FILE` includes
a server config. The server options end in `_l` or `_r`. Omitting the new
options preserves default observation behavior. Noise values are -1 for
client request, 0 for quantized and 1 for Gaussian. The masks are:

| Bit | Field |
|---:|---|
| 1 | `self-pos` |
| 2 | `self-vel` |
| 4 | `self-angle` |
| 8 | `player-pos` |
| 16 | `player-vel` |
| 32 | `player-body` |
| 64 | `ball-pos` |
| 128 | `ball-vel` |

Pass `start_team -a DIR` for compact observer summaries, `-d DIR` for the
optional CSV root and `-i ID` for a shared match ID. `-g` requests Gaussian
only when the server leaves visual noise to the client. The suite sets
visual noise through server settings instead.

The old `./result.sh exp6-logs4` remains available for the historical run.
