"""main.py."""

import logging
import sys

from .core.api import JiraClient
from .render import get_renderer
from .utils.args import parse_args
from .utils.config import get_config
from .utils.logging import setup_logging


def main() -> None:
    """Main function."""
    setup_logging()
    logger = logging.getLogger(__name__)

    try:
        args = parse_args()

        config = get_config()
        jira = JiraClient(config)
        data = jira.get_all_data(args.jql, args.limit)

        renderer = get_renderer(args.output_type)
        renderer.render(data)
    except Exception:
        logger.exception("Wystąpił nieoczekiwany błąd: %s")
        sys.exit(1)


if __name__ == "__main__":
    main()
