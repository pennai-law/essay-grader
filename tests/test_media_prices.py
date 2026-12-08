"""The media price table practice-sim reads (practice_sim.usage_ledger.media_price): every kind priced, in its unit, finite and positive,
and the version recorded. A deterministic guard, so a missing or malformed row fails here rather than refusing media at run time."""
from __future__ import annotations

import math

from essay_grader import media_prices as mp

KINDS = ("media_image", "media_clip", "media_tts", "media_stt", "live_avatar", "live_room")  # practice_sim.usage_ledger.MEDIA_KINDS


def test_every_media_kind_has_a_price_in_its_unit():
    assert set(mp.MEDIA_PRICES) == set(KINDS)
    for kind, row in mp.MEDIA_PRICES.items():
        assert row["unit"] == mp.UNITS[kind]
        v = float(row["usd_per_unit"])
        assert math.isfinite(v) and v > 0, kind
        assert row["basis"].strip(), kind


def test_the_version_is_recorded_and_says_provisional_until_a_vendor_is_signed():
    assert mp.VERSION and len(f"essay_grader.media_prices-{mp.VERSION}") <= 40  # practice-sim keeps the first 40 characters
    assert "provisional" in mp.VERSION


def test_a_full_bench_session_fits_inside_one_term_allowance():
    """D-29: $15 a student a term. A 15-minute bench with the active judge's face on, the room, speech both ways and about 6,000
    characters of judges' speech must cost well under that, so a student gets several sessions at these deliberately high prices."""
    p = {k: r["usd_per_unit"] for k, r in mp.MEDIA_PRICES.items()}
    session = 15 * (p["live_avatar"] + p["live_room"] + p["media_stt"]) + 6000 * p["media_tts"]
    assert session < 15 / 2, session
