"""What belongs to one conversation: the request it is about, what the user has allowed for it, and what Ariel has just done.

asyncio tasks and their threads share the one object of the connection they belong to, so another connection can never answer
its questions.
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Scope:
    request: str = ""
    may_send: bool = False                    # the user has said that it is to go out
    unsure: bool = False                      # nobody knows whether the user said these words
    held: Any = None                          # the step that waits for a yes
    agreed: list[Any] = field(default_factory=list)
    spending: Any = None                      # the yes that the step now on its way uses up
    mute: str | None = None                   # the app the last click fell into, when macOS knows nothing of what is in it
    hit: tuple[str, Any] = ("", None)         # what the last click fell on, and the switch, if it is one
    typed: str = ""                           # in a terminal, since the last Enter
    unread: bool = False                      # macOS could not say whether the last words arrived
    placed: tuple[Any, Any, str] | None = None  # (field, caret, text) where the caret was put between two words
    expects: Any = None                       # what the user has just said yes to: only that very thing is done now
    search_box: Any = None                    # a one-line field that the model calls a search box
    covered: bool = False                     # a panel of Companion's has the keyboard: a field has to be clicked with the mouse to get it
    own: tuple[Any, str] | None = None        # (field, its whole content) while Ariel alone wrote it

    def begin(self, request: str, may_send: bool) -> None:
        """A new request. What was agreed to belonged to the one before."""
        self.request, self.may_send = request, may_send
        self.held, self.agreed, self.spending = None, [], None
        self.expects = self.search_box = None


_current: ContextVar[Scope] = ContextVar("ariel_scope", default=Scope())


def now() -> Scope:
    return _current.get()


def start() -> Scope:
    """A connection of its own."""
    _current.set(Scope())
    return _current.get()
