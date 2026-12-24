"""Allow python -m grok_agent_rules_kit."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
