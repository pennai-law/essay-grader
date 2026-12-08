"""Media and live-session prices, in US dollars per unit, for practice-sim's media spend (practice_sim.usage_ledger.media_price).

PROVISIONAL. No vendor has been chosen and no key exists (practice-sim decision D-30: procurement and a data processing agreement come
first), so these are category prices, not one vendor's prices. Each is set at or near the TOP of the published list prices researched on
2026-12-08 for the vendors on the shortlist, so that a budget reserved at these prices covers whichever vendor is picked. Overestimating
only means a student reaches their media allowance (D-29: $15 a term) a little early; underestimating would let spend run past it.

Replace a row with the chosen vendor's contracted rate once a vendor is signed, and bump VERSION. practice-sim records VERSION with each
media charge, so old charges keep the price they were made at.

The units match practice_sim.livebench.providers.protocols.Usage.unit: "image", "second", "char", "minute".
"""
from __future__ import annotations

from typing import TypedDict

VERSION = "r1-provisional"  # practice-sim keeps 40 characters of "essay_grader.media_prices-<VERSION>"


class MediaPrice(TypedDict):
    unit: str
    usd_per_unit: float
    basis: str  # where the figure comes from, for the reviewer who replaces it


MEDIA_PRICES: dict[str, MediaPrice] = {
    # One still portrait of a fictional character. Image-generation list prices run about $0.02-0.08 an image.
    "media_image": {"unit": "image", "usd_per_unit": 0.08, "basis": "top of $0.02-0.08 per image, general image APIs"},
    # Idle loops and lip-synced clips. Video-model list prices ran $0.074-0.20 a second on the vendor's own page, and up to $0.24 a
    # second through third-party hosts.
    "media_clip": {"unit": "second", "usd_per_unit": 0.24, "basis": "top of $0.074-0.24 per second, video-model APIs"},
    # Text to speech, stock or designed voices (never a clone). $0.027-0.05 per 1,000 characters across the shortlist.
    "media_tts": {"unit": "char", "usd_per_unit": 0.00005, "basis": "$0.05 per 1,000 characters, top of the shortlist"},
    # Streaming speech to text. About $0.0058 a minute on the cheapest shortlisted model; $0.01 leaves room for a pricier one.
    "media_stt": {"unit": "minute", "usd_per_unit": 0.01, "basis": "about $0.006 a minute, rounded up to $0.01"},
    # A live animated face for the active speaker. $0.005-0.37 a minute across the shortlist; the top covers every vendor on it.
    "live_avatar": {"unit": "minute", "usd_per_unit": 0.37, "basis": "top of $0.005-0.37 per minute, live-avatar vendors"},
    # The media room itself (agent session minutes). About $0.01 a minute; doubled for headroom.
    "live_room": {"unit": "minute", "usd_per_unit": 0.02, "basis": "about $0.01 a minute, doubled for headroom"},
}

UNITS = {"media_image": "image", "media_clip": "second", "media_tts": "char", "media_stt": "minute", "live_avatar": "minute",
         "live_room": "minute"}
