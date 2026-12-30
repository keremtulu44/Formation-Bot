# G01 video-ready replay bundle

G01 is an additive layer on the existing Telegram `/test` journey. The four
TF question album and the existing result album are unchanged. After a user
answers with a TF and direction, the selected TF also produces one ZIP document
containing:

```text
clean.png         base candles, wicks, axes and grid only
prediction.png    the same base candles + deterministic annotations; no result
result.png        the same transform + revealed future candles + result layer
chart.json        real OHLCV values, data reference, transform and state sizes
annotations.json  vector records, timing, ranges and compression QA
```

There is intentionally no `manifest.json`: this G01 contract is exactly the
five files above, and `chart.json` plus `annotations.json` carry the state,
transform and data checks needed by the renderer.

The bundle is sent to the same private Telegram chat as the existing `/test`
flow. A failed G01 document delivery does not cancel the measured result or
change the four-TF album behavior.

## Telegram usage

1. Send `/test` or `/test ASTOR` in the authorized private chat.
2. Pick one timeframe and direction, for example `4s yukarı`. The accepted
   aliases remain `1s`, `2s`, `4s`, `1g` (and `1h`, `2h`, `4h`, `1d`).
3. Telegram receives the existing result album and a `G01_...zip` document.
4. Extract the ZIP and import the three PNGs plus the two JSON files into the
   video renderer.

The question PNG and prediction PNG do not contain the final answer. The result
annotation is added only to `result` in `annotations.json` and to `result.png`.
Dates remain redacted in the user-facing quiz bundle to preserve the existing
fairness rule; candle OHLCV is real and `chart.json.data_reference` records this
policy instead of inventing timestamps.

## Renderer contract

- Use `annotations.json.transform` for every state. Do not recompute a scale
  from each PNG or from each frame.
- `coordinate_system` is `normalized_top_left`: `x` and `y` are in `[0, 1]`
  with the image origin at the top left.
- `start_candle`, `end_candle`, `upper_price` and `lower_price` are the source
  coordinates. `geometry.normalized` is a convenience representation. The
  source coordinates are authoritative.
- `data_to_pixel` and `pixel_to_data` in `egitim_annotations.ChartTransform`
  implement the same transform used by the PNG renderer.
- Use `reveal_at`, `duration` and `easing` as seconds. Draw ranges with an
  opacity/clip reveal, not by moving or scaling them. Draw trendline/triangle/
  wedge paths between their fixed points, then fade their labels.
- `prediction.result_hidden` is `true`; ignore the `result` section until the
  result state. Never copy `result_range`, `CORRECT` or `INCORRECT` into the
  prediction frame.
- The records are deterministic. There is no per-frame random position, color,
  size or easing.
- The same normalized point maps to the same candle and price in both 1920×1080
  and 1080×1920. A portrait composition may crop or add margins, but it must
  not change the chart transform.

Validate the contract against [`G01_ANNOTATIONS_SCHEMA.json`](G01_ANNOTATIONS_SCHEMA.json)
and the runtime relationship checks in `egitim_annotations.validate_annotations_document`.

## Additional rendering recommendations

1. Render at the final output size from the start. Do not resize a finished PNG
   and then try to repair annotation coordinates.
2. Keep a fixed 30 fps timeline and quantize `reveal_at`/`duration` to the
   renderer clock. This makes a rerender byte-for-byte equivalent at the same
   inputs and avoids sub-frame drift.
3. Keep chart and annotation layers separate in the compositor. The PNGs are
   compatibility previews; the JSON is the reusable vector source.
4. Disable automatic layout, autoscale, tight bounding boxes and font fallback
   in the video renderer. Those features are common causes of label drift.
5. Use a fixed font package and explicit line widths. Scale line width from the
   target pixel ratio, not from candle count.
6. Export a clean neutral background first, then reveal boxes/lines/labels, and
   only reveal `result` after the chosen horizon. Do not animate zoom/pan unless
   the edit explicitly calls for it.
7. Keep `data_check` visible to the editor. If it says
   `insufficient_data` or `final_close_outside_two_ranges`, leave
   `market_state`, `setup_status` and `education_text` null; do not fill them
   for visual effect.
8. The compression sentence is an educational chart-reading explanation, not a
   personal trading recommendation. It must not be converted into a buy/sell
   CTA.

## Programmatic use

The reusable entry point is:

```python
from research.replay_egitim import g01_bundle_hazirla

# question and answer must come from the existing causal /test session.
files = g01_bundle_hazirla(question, answer["tf"], answer, "/tmp/g01")
print(files["zip"])
```

It requires an actual `Soru` and measured `sonuc()` output. It intentionally
fails when the candle window, price data or result boundary is missing rather
than manufacturing a chart.

## What each file gives the editor

### `clean.png`

This is the neutral compatibility preview. It contains:

- the real visible OHLC candles and wicks,
- the right-side price axis,
- the time/grid area used by the chart,
- the symbol and timeframe identity.

It does not contain OB, FVG, BOS, CHoCH, range blocks, result text, or a
correctness badge. Use it as the first video frame or as the base layer when
you want to render the annotations yourself from JSON.

### `prediction.png`

This is the prediction-state preview. It uses the same base candles and the
same `chart.json.transform` as `clean.png`, then draws the records in
`annotations.json.prediction.annotations`.

Depending on the real causal snapshot, the records can include:

- `order_block`: solid range box, normally labelled `OB`,
- `fair_value_gap`: dashed range box, normally labelled `FVG`,
- `break_of_structure`: fixed dashed structure line labelled `BOS`,
- `change_of_character`: fixed dashed structure line labelled `CHoCH`,
- `support_resistance_range`: a real OHLC-derived or explicit support/resistance range,
- `trendline`, `triangle`, `wedge`: only when the causal snapshot actually
  supplies those geometries.

The current `/test` path deliberately disables formasyon and Stabil hints so
that the quiz is not biased. Therefore a normal `/test` prediction bundle is
expected to contain the objective domain records and may contain range blocks,
but it is not guaranteed to contain a triangle or wedge. The schema supports
those types for future source snapshots without inventing one in a quiz.

No future result candle or `CORRECT`/`INCORRECT` label is drawn in this state.
The question/CTA strings are metadata in the existing `uzer_katman` contract,
not burned into the neutral PNG pixels.

### `result.png`

This state keeps the exact prediction transform and base candles, then appends
only the measured closed candles through the selected answer horizon. It adds
one `result_range` record containing:

```json
{
  "label": "CORRECT",
  "start_candle": 48,
  "end_candle": 56,
  "upper_price": 102.4,
  "lower_price": 98.7,
  "correct": true,
  "prediction": "yukarı",
  "actual": "yukarı"
}
```

The numeric values above are a field example; the actual ZIP values always come
from the measured answer and archived OHLC data. Use the record's `color` and
`label`, rather than hard-coding a result. The result layer is visible only in
this state.

### `chart.json`

`chart.json` is the chart data contract, not a screenshot description. Its
main sections are:

```json
{
  "symbol": "ASTOR",
  "timeframe": "4h",
  "data_reference": {
    "source": "local_archive",
    "candle_count": 56,
    "timestamp_policy": "redacted_for_quiz",
    "causal_cutoff_index": 47,
    "price_values_observed": true
  },
  "transform": { "coordinate_system": "normalized_top_left" },
  "candles": [
    {"index": 0, "open": 100.0, "high": 101.0,
     "low": 99.0, "close": 100.2, "volume": 123456}
  ],
  "states": {
    "clean": {"candle_count": 48, "annotation_layer": false},
    "prediction": {"candle_count": 48, "annotation_layer": true},
    "result": {"candle_count": 56, "annotation_layer": true, "result_layer": true}
  }
}
```

The example numbers above are illustrative field names. The production file
contains the actual values from the archive. A missing numeric value is kept as
`null`; it is never replaced by a guessed price. Timestamps are intentionally
not included in the current user-facing `/test` bundle. Use `index` and the
selected timeframe for the reel timeline; do not reconstruct a date from an
index.

The transform has:

- `x.min`/`x.max`: candle-axis bounds,
- `price.min`/`price.max`: fixed plot price bounds for every state,
- `price.observed_min`/`observed_max`: the actual observed range,
- `plot_area.x/y/width/height`: normalized image plot rectangle,
- `reference_size`: the original PNG size.

### `annotations.json`

The root `annotations` list is the prediction annotation list for convenience.
The authoritative state sections are `prediction` and `result`:

```json
{
  "prediction": {
    "result_hidden": true,
    "market_state": null,
    "setup_status": null,
    "education_text": null,
    "data_check": {"status": "ok", "blocks": 2},
    "annotations": []
  },
  "result": {
    "result_hidden": false,
    "info": {
      "prediction": "yukarı",
      "actual": "aşağı",
      "correct": false,
      "result_visible_only_in": "result"
    },
    "annotations": []
  }
}
```

Each annotation also has:

- `source`: where the record came from, such as
  `causal_domain_snapshot`, `causal_structure_snapshot`,
  `derived_from_ohlc_pivots`, or `measured_result`,
- `geometry.data`: candle-index and price coordinates,
- `geometry.normalized`: renderer-ready normalized points,
- `label_position`: normalized label anchor,
- `reveal_at`/`duration`/`easing`: deterministic animation timing,
- `layer`: `annotation` or `result`.

Use `geometry.data` as the source of truth and `geometry.normalized` as a
precomputed convenience value. If an editor changes the output size, use the
same data coordinates and transform; never measure a new coordinate from a PNG.

## Recommended frame-by-frame renderer algorithm

At 30 FPS, let `t = frame_index / 30`. For each annotation calculate:

```text
progress = clamp((t - reveal_at) / duration, 0, 1)
```

Then:

1. Draw the base candles from `chart.json.candles` up to the state's
   `candle_count`.
2. For a range annotation, keep its data rectangle fixed and use `progress`
   only for alpha or a clip mask.
3. For `trendline`, `BOS`, `CHoCH`, `triangle` and `wedge`, interpolate a
   draw-on path between their fixed normalized/data points.
4. Start the label fade after the path reaches its end. Do not move the label
   anchor while fading.
5. In the result state only, reveal `result_range` and the result badge.

A safe composite order is:

```text
background/grid
→ candles and wicks
→ annotation fills
→ annotation outlines and structure paths
→ annotation labels
→ result_range and result badge
```

For a 1080×1920 reel, keep all JSON coordinates normalized and place the same
plot rectangle inside the portrait safe area. Do not stretch a 1920×1080 PNG to
portrait and then try to correct annotation drift.

## Compression/range fields

`data_check` is an audit result, not a visual decoration. The only valid
compression output is:

```json
{
  "market_state": "compression_range",
  "setup_status": "no_clear_setup",
  "education_text": "Price is compressing between two levels. A squeeze is not a signal by itself; wait for structure and confirmation."
}
```

This is emitted only when two valid blocks exist and the final measured close is
between their boundaries. If the final close is outside, or one block is
missing, expect `null` state fields and a reason such as
`final_close_outside_two_ranges` or
`two_valid_range_blocks_not_available`. Do not turn a `null` into a signal,
entry, exit, buy or sell message in the reel.
