"""Web address types that accept URLs as people usually write them."""

import re
from typing import Annotated, Any

from pydantic import AnyHttpUrl, BeforeValidator, HttpUrl

_BARE_DOMAIN = re.compile(
    r"^([A-Za-z0-9-]+\.)+[A-Za-z]{2,63}\.?(:\d+)?([/?#]\S*)?$"
)


def add_https(value: Any) -> Any:
    """Trim a URL and add ``https://`` to a bare domain such as ``seattle.gov``."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if _BARE_DOMAIN.match(text):
        return f"https://{text}"
    return text


#: An http(s) URL of up to 2083 characters. Surrounding whitespace is
#: removed and a bare domain (``seattle.gov``) gets ``https://``.
WebUrl = Annotated[HttpUrl, BeforeValidator(add_https)]

#: An http(s) URL of any length, such as a GIS query URL.
LongWebUrl = Annotated[AnyHttpUrl, BeforeValidator(add_https)]
