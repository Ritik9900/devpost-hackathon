from fastapi import Response


def xml(content: str) -> Response:
    """A TwiML response."""
    return Response(content=content, media_type="application/xml")
