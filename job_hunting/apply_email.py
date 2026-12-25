"""apply_email: the address a posting tells you to send your application to."""

import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# not a person: a no-reply mailbox (no-reply anywhere before the @), an example domain, or a file name like logo@2x.png
NOT_AN_ADDRESS = re.compile(r"^[^@]*(?:no|do.?not).?reply[^@]*@|@example\.|\.(?:png|jpe?g|gif|svg|webp|bmp|ico)$", re.I)


def apply_email(text: str | None) -> str | None:
    """The first address in the text that is not a no-reply, example or image-file address, else None."""
    return next((a for a in EMAIL.findall(text or "") if not NOT_AN_ADDRESS.search(a)), None)
