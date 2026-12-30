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
manifest.json     state/file/render contract
```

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
