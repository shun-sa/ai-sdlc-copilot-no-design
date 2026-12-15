# trace: NFR-SC-04, NFR-SC-10
"""JSON request body parser: integer literals follow the same digit rule
as every other input, and any body that cannot be decoded (including too
deep nesting) is an input error, never a system error (NFR-SC-04,
NFR-SC-10).
"""
from __future__ import annotations

import codecs

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser, get_encoding
from rest_framework.utils import json

from core.text import int_from_json_literal


class BoundedIntJSONParser(JSONParser):
    """DRF JSONParser whose integer literals never build huge values (so
    they are judged by the normal rules).
    """

    def parse(self, stream, media_type=None, parser_context=None):
        parser_context = parser_context or {}
        encoding = get_encoding(parser_context)
        try:
            decoded_stream = codecs.getreader(encoding)(stream)
            parse_constant = json.strict_constant if self.strict else None
            return json.load(
                decoded_stream, parse_constant=parse_constant, parse_int=int_from_json_literal
            )
        except ValueError as exc:
            raise ParseError(f"JSON parse error - {exc}") from exc
        except RecursionError:
            # NFR-SC-04 / ERR-01: a syntactically valid but too deeply
            # nested body is an input error (400), never a system error;
            # the parser's own recursion limit is the nesting bound.
            raise ParseError("JSON parse error - nesting too deep") from None
