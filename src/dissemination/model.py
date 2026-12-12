"""Locally owned node state and immutable wire messages."""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

HEADER_BYTES = 64


class MessageKind(StrEnum):
    DATA = "data"
    REQUEST = "request"


@dataclass(frozen=True, slots=True)
class Message:
    message_id: str
    source_id: int
    payload: bytes = b""
    kind: MessageKind = MessageKind.DATA

    @property
    def size_bytes(self) -> int:
        return HEADER_BYTES + len(self.payload)


MessageHandler = Callable[["Node", Message, int], None]


@dataclass(slots=True)
class Node:
    node_id: int
    peers: tuple[int, ...]
    alive: bool = True
    known_messages: dict[str, Message] = field(default_factory=dict)
    on_message: MessageHandler | None = field(default=None, repr=False)

    def receive(self, message: Message, sender_id: int) -> bool:
        """Return whether a data payload is new; invoke local protocol logic."""
        if not self.alive:
            return False
        is_new = message.kind is MessageKind.DATA and message.message_id not in self.known_messages
        if is_new:
            self.known_messages[message.message_id] = message
        if self.on_message is not None:
            self.on_message(self, message, sender_id)
        return is_new

    def crash(self) -> None:
        self.alive = False
