"""src.utils.logging.py."""

import logging


def setup_logging() -> None:
    """Setup logging config."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
