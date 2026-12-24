"""Secrets from environment variables. For local use and tests; Key Vault comes later.

A reference such as 'training-password' is read from the variable AQS_SECRET_TRAINING_PASSWORD
(upper-cased, '-' becomes '_'). Values are never printed or logged; errors name only the variable.
"""

from __future__ import annotations

import os
import re

from aqs_runner.core.ports import SecretError

_REF = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
PREFIX = "AQS_SECRET_"


def variable_name(ref: str) -> str:
    return PREFIX + ref.upper().replace("-", "_")


class EnvSecretsProvider:
    def get(self, ref: str) -> str:
        if not _REF.match(ref):
            raise SecretError("(invalid)", "the reference may only contain letters, digits, '-' and '_'")
        name = variable_name(ref)
        value = os.environ.get(name)
        if not value:
            raise SecretError(ref, f"set the environment variable {name}")
        return value
