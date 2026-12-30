"""G01 deterministic chart/annotation contract tests."""
from __future__ import annotations

import datetime
import json

import pytest

import egitim_annotations as ann
import egitim_grafik


def _snapshot(include_future: bool = False):
    count = 12 + (4 if include_future else 0)
    times = [datetime.datetime(2026, 1, 2) + datetime.timedelta(days=i) for i in range(count)]
    opens = [100 + i * 0.12 for i in range(count)]
    closes = [100.2 + i * 0.12 for i in range(count)]
    highs = [101.0 + i * 0.12 for i in range(count)]
    lows = [99.0 + i * 0.12 for i in range(count)]
    return {
        "sembol": "G01",
        "zamanlar": times,
        "acilis": opens,
        "yuksek": highs,
        "dusuk": lows,
        "kapanis": closes,
        "hacim": [1000 + i for i in range(count)],
        "zone": {"cizilen": [
            {"x0": 2, "x1": 7, "alt": 99.6, "ust": 100.4, "tip": "ob", "yon": 1},
            {"x0": 5, "x1": 9, "alt": 100.7, "ust": 101.1, "tip": "fvg", "yon": -1},
        ]},
        "olay": {"olaylar": [
            {"bar": 8, "pivot_bar": 5, "seviye": 101.0, "tur": "BOS", "yon": "ust"},
            {"bar": 10, "pivot_bar": 8, "seviye": 101.2, "tur": "CHOCH", "yon": "alt"},
        ]},
        "range_blocks": [
            {"role": "support", "label": "SUPPORT RANGE", "start_candle": 2,
             "end_candle": 11, "lower_price": 99.0, "upper_price": 99.5},
            {"role": "resistance", "label": "RESISTANCE RANGE", "start_candle": 4,
             "end_candle": 11, "lower_price": 101.0, "upper_price": 101.5},
        ],
        "replay": {"kesit": 11},
        "guven": {"kaynak": "test fixture"},
    }


def test_global_to_local_candle_index_preserves_global_offset():
    from research.replay_egitim import global_to_local_candle_index

    # A 48-candle visible window starts at archive index 153; the global
    # prediction cutoff 200 is therefore local candle 47, not the end of an
    # unrelated/clamped transform index.
    assert global_to_local_candle_index(
        200, chart_window_start=153, chart_candle_count=48,
    ) == 47
    assert global_to_local_candle_index(
        208, chart_window_start=153, chart_candle_count=56,
    ) == 55
    with pytest.raises(ValueError, match="outside the chart window"):
        global_to_local_candle_index(
            200, chart_window_start=154, chart_candle_count=46,
        )


def test_transform_is_resolution_independent_and_invertible():
    snapshot = _snapshot()
    wide = ann.build_chart_transform(snapshot, width=1920, height=1080)
    vertical = ann.build_chart_transform(snapshot, width=1080, height=1920)
    point_wide = wide.data_to_normalized(6, 100.75)
    point_vertical = vertical.data_to_normalized(6, 100.75)
    assert point_wide == point_vertical
    pixel_wide = wide.data_to_pixel(6, 100.75, width=1920, height=1080)
    pixel_vertical = vertical.data_to_pixel(6, 100.75, width=1080, height=1920)
    assert pixel_wide["x"] / 1920 == pytest.approx(pixel_vertical["x"] / 1080)
    assert pixel_wide["y"] / 1080 == pytest.approx(pixel_vertical["y"] / 1920)
    recovered = vertical.pixel_to_data(pixel_vertical["x"], pixel_vertical["y"], width=1080, height=1920)
    assert recovered["candle"] == pytest.approx(6)
    assert recovered["price"] == pytest.approx(100.75)


def test_annotation_json_has_all_fields_and_result_is_hidden_from_prediction():
    base = _snapshot()
    result_snapshot = _snapshot(include_future=True)
    transform = ann.build_chart_transform(result_snapshot, width=1920, height=1080)
    prediction, prediction_context = ann.build_annotations(base, transform, stage="prediction")
    answer = {"tahmin": "yukarı", "direction": "aşağı", "start": 101.5, "end": 101.0}
    result, result_context = ann.build_annotations(
        base, transform, stage="result", answer=answer,
        start_candle=11, end_candle=13,
    )
    document = ann.build_annotations_document(
        symbol="G01", timeframe="4h", transform=transform,
        prediction=prediction, prediction_context=prediction_context,
        result=result, result_context=result_context,
        result_info={"correct": False},
    )
    assert ann.validate_annotations_document(document)
    assert not any(item["type"] == "result_range" for item in document["prediction"]["annotations"])
    assert any(item["type"] == "result_range" for item in document["result"]["annotations"])
    assert {item["type"] for item in prediction} >= {
        "order_block", "fair_value_gap", "break_of_structure", "change_of_character",
        "support_resistance_range",
    }
    for item in result:
        assert all(field in item for field in (
            "id", "type", "label", "start_candle", "end_candle", "upper_price",
            "lower_price", "color", "label_position", "reveal_at", "duration", "easing",
        ))
        assert 0 <= item["label_position"]["x"] <= 1
        assert 0 <= item["label_position"]["y"] <= 1
    assert prediction_context["market_state"] is None
    assert result_context["market_state"] is None


def test_compression_range_only_when_final_close_is_between_real_blocks():
    snapshot = _snapshot()
    transform = ann.build_chart_transform(snapshot)
    # Make the final observed close lie between the two explicit real ranges.
    snapshot["kapanis"][-1] = 100.0
    prediction, context = ann.build_annotations(snapshot, transform, stage="prediction")
    assert prediction
    assert context["market_state"] == "compression_range"
    assert context["setup_status"] == "no_clear_setup"
    assert context["education_text"] == (
        "Price is compressing between two levels. A squeeze is not a signal by itself; "
        "wait for structure and confirmation."
    )
    snapshot["kapanis"][-1] = 102.0
    _records, outside = ann.build_annotations(snapshot, transform, stage="prediction")
    assert outside["market_state"] is None
    assert outside["setup_status"] is None
    assert outside["education_text"] is None
    assert outside["data_check"]["between_levels"] is False


def test_render_states_share_transform_and_common_candles(tmp_path):
    base = _snapshot()
    full = _snapshot(include_future=True)
    transform = ann.build_chart_transform(full, width=1920, height=1080)
    prediction, _ = ann.build_annotations(base, transform, stage="prediction")
    answer = {"tahmin": "yukarı", "direction": "yukarı", "start": 101.3, "end": 101.7}
    result_records, _ = ann.build_annotations(
        base, transform, stage="result", answer=answer,
        start_candle=11, end_candle=13,
    )
    clean_path, clean_meta = egitim_grafik.kare_ciz(
        base, "4h", cikti=str(tmp_path / "clean.png"), transform=transform, annotations=[])
    prediction_path, prediction_meta = egitim_grafik.kare_ciz(
        base, "4h", cikti=str(tmp_path / "prediction.png"), transform=transform,
        annotations=prediction,
    )
    result_path, result_meta = egitim_grafik.kare_ciz(
        full, "4h", cikti=str(tmp_path / "result.png"), asama="sonuc", answer=answer,
        transform=transform, annotations=prediction,
        result_annotations=[item for item in result_records if item.get("layer") == "result"],
        render_result_layer=True,
    )
    assert all(path and path.endswith(".png") for path in (clean_path, prediction_path, result_path))
    assert clean_meta["annotation_sayisi"] == 0
    assert prediction_meta["annotation_sayisi"] == len(prediction)
    assert result_meta["result_annotation_sayisi"] == 1
    assert clean_meta["chart_transform"] == prediction_meta["chart_transform"] == result_meta["chart_transform"]
    portrait = ann.build_chart_transform(full, width=1080, height=1920)
    portrait_records, _ = ann.build_annotations(base, portrait, stage="prediction")
    assert [item["label_position"] for item in prediction] == [
        item["label_position"] for item in portrait_records
    ]
    # The first 12 candle data points use the same normalized positions in all
    # three states; result only appends measured future candles.
    assert transform.data_to_normalized(11, 101.5) == portrait.data_to_normalized(11, 101.5)
    assert (tmp_path / "clean.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (tmp_path / "prediction.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (tmp_path / "result.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert transform.data_to_normalized(5, 100.5) == transform.data_to_normalized(5, 100.5)


def test_missing_price_data_fails_closed():
    bad = {"zamanlar": [1, 2], "acilis": [None, None], "yuksek": [None, None],
           "dusuk": [None, None], "kapanis": [None, None]}
    with pytest.raises(ValueError, match="valid observed price"):
        ann.build_chart_transform(bad)


def test_chart_document_contains_real_candles_and_reference_policy():
    snapshot = _snapshot()
    transform = ann.build_chart_transform(snapshot)
    document = ann.build_chart_document(
        snapshot, symbol="G01", timeframe="4h", transform=transform,
        states={"clean": {"candle_count": 12}}, include_timestamps=False,
    )
    assert document["symbol"] == "G01"
    assert len(document["candles"]) == 12
    assert document["candles"][0]["open"] == 100.0
    assert "timestamp" not in document["candles"][0]
    assert document["data_reference"]["timestamp_policy"] == "redacted_for_quiz"
    json.dumps(document, ensure_ascii=False)


def test_document_sender_uses_send_document_without_network(tmp_path):
    from transport.telegram import belge_gonder

    path = tmp_path / "G01.zip"
    path.write_bytes(b"PK\x03\x04g01")
    calls = []

    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"ok": True, "description": "ok"}

    def api(method, token, fields, files, timeout=0):
        calls.append((method, token, fields, files, timeout))
        return Response()

    ok, detail = belge_gonder(
        path, token="123:fake", chat_id="55", caption="G01", api=api,
    )
    assert ok and detail == "ok"
    assert calls[0][0] == "sendDocument"
    assert calls[0][2]["chat_id"] == "55"
    assert calls[0][3]["document"][0] == "G01.zip"
