"""The `curves` app's decoder setup on the in-process bus (#1620).

A `WithDecoder` builds the app as `tests/curves/test_curves.py` does, with a
pretend decoder on its bus answering each CV request from a table, and reads
the setup rows the app publishes. `R` in a test's name of a request is a
read, `(cv, None)` in `asks()`.
"""

from tc49.lib.decoder_setup import SetupRow
from tc49.lib.decoders import Decoder
from tc49.lib.inventory import DecoderAction, SetupState
from tests.curves.decoder import LENZ, WithDecoder

SETUP = DecoderAction.SETUP
RUNNING = SetupRow("11", SETUP, SetupState.RUNNING)
AT = "2026-12-02T20:14:05Z"


def test_a_lenz_decoder_is_set_up() -> None:
    setting = WithDecoder(LENZ)

    setting.wants("setup")

    assert setting.asks() == [
        (29, None),
        (1, None),
        (8, None),
        (7, None),
        (3, 0),
        (4, 0),
        (29, None),
        (29, 10),
        (51, None),
        (51, 0),
        (2, None),
        (5, 255),
        (6, 128),
    ]
    assert setting.rows == [
        RUNNING,
        SetupRow("11", SETUP, SetupState.DONE, "Lenz Silver+ mini: CV 5 at 255"),
    ]
    assert setting.store.put == [
        Decoder(
            "11",
            (),
            "lenz-silver-plus-mini",
            {2: 1, 3: 0, 4: 0, 5: 255, 6: 128, 29: 10, 51: 0},
            AT,
        )
    ]
    assert setting.decoder.cvs[5] == 255
    assert setting.decoder.cvs[6] == 128
