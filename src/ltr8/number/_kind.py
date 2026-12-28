"""The type of a value, told by the type it is and never by the class it claims."""

from typing import TypeGuard, TypeVar

T = TypeVar("T")


def is_a(value: object, kind: type[T]) -> TypeGuard[T]:
    """
    Whether the value is of the type or of a subclass of it, by ``type(value)``: an object's
    ``__class__`` can claim a class it is not, which ``isinstance`` believes.
    """
    return issubclass(type(value), kind)
