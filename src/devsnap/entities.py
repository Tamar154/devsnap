from dataclasses import dataclass


@dataclass(frozen=True)
class Project:
    id: int
    name: str
