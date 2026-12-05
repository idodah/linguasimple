"""Live smoke tests against real APIs: LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live"""

import os

import pytest

from linguasimple.core.types import CLTSRequest, Lang, OutcomeStatus, StrategyName

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("LINGUASIMPLE_LIVE_TESTS") != "1", reason="live tests disabled"
    ),
]


@pytest.fixture(scope="module")
def orchestrator():
    from linguasimple.orchestrator import Orchestrator

    return Orchestrator.from_environment()


@pytest.mark.parametrize(
    ("source", "src", "tgt"),
    [
        ("The clinic is closed on Fridays. Call 101 in an emergency.", Lang.EN, Lang.HE),
        ("המרפאה סגורה בימי שישי. במקרה חירום התקשרו ל-101.", Lang.HE, Lang.EN),
    ],
)
def test_round_trip_is_validated_and_spoken(
    orchestrator, source: str, src: Lang, tgt: Lang
) -> None:
    request = CLTSRequest(
        source_text=source, source_lang=src, target_lang=tgt, strategy=StrategyName.DIRECT
    )
    result = orchestrator.run(request, speak=True)
    assert result.outcome.status is not OutcomeStatus.FAILED
    assert "101" in result.outcome.best.text
    assert result.audio is not None and len(result.audio.audio) > 1000
