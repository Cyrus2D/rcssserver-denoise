# Exp7 launch verification

The pilot checks the experiment and runner. Match scores below the planned
200 games per group are smoke data.

| Test | Evidence |
|---|---|
| Per-side controls | A v19 server protocol check received the two different side settings. An invalid stale-self mask was rejected. The 10-match initial client smoke completed control, Gaussian vs quantized, exact self position, 360° every cycle and mixed fresh/stale/missing masks with both treatment sides. |
| Exact self position | Separate detailed traces in `AutoTest2D/out/exp7-sample-pilot` showed zero rounded self-position error on all **12,386** treatment PlayOn observer-cycles in the position-only check. |
| Target scope | In two mixed-mask detailed traces, all **18,629** eligible fresh opponent positions were exact to the saved precision. None of the **17,323** eligible fresh teammate positions was changed to truth. Fresh ball positions were exact in the same check. |
| Missing motion/body | The named-observation missing-fields group applied **11,866** player-velocity, **11,866** player-body and **768** ball-velocity updates across two short games. |
| Hearing and command order | The full-length paired hearing pilot recorded **127,526** teammate deliveries with receiving enabled and zero when disabled. The initial trace identified command ordering as the cause of missing messages in shuffle mode. In this mode, the client now sends `say` before the terminal `done`. |
| Parallel execution | The final Gaussian vs quantized pilot completed ten simultaneous short games with the full observer audit. |
| Recovery | Interrupted a four-game job after the first saved result, then resumed. The original validated record was byte-for-byte identical and the three outstanding matches completed with the expected seeds. |
| Early exit | Validated the runner's red-card exception with synthetic audit records. A witnessed send-off passed and an unwitnessed early exit failed. |

The server, librcsc, Helios launcher/planner and AutoTest2D changes each
received an independent review. The full research matrix can be printed with
`--plan`. It resolves to 40 core groups, 116 main groups and 144 total.

The earlier fullstate override default was caught by the initial audit.
Compact runs now pass `--fullstate ignore`, which still parses the same-cycle
reference packet for the masked fields. Detailed samples use
`--fullstate reference` for logging.
