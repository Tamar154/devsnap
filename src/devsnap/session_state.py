from dataclasses import dataclass

from devsnap.entities import Project


@dataclass
class SessionState:
    active_project: Project | None = None

    @property
    def active_project_id(self) -> int | None:
        if self.active_project is None:
            return None

        return self.active_project.id
