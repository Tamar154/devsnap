import pytest


from devsnap.storage.database import Database
from devsnap.repositories.project_repository import (
    ProjectRepository,
    ProjectNameAlreadyExistsError,
)


@pytest.fixture
def repository():
    database = Database(":memory:")
    repository = ProjectRepository(database.connection)

    yield repository

    database.close()


def test_create_returns_created_project(repository: ProjectRepository) -> None:
    project = repository.create("DevSnap")

    assert project.id is not None
    assert project.name == "DevSnap"


def test_get_returns_created_project(repository: ProjectRepository) -> None:
    created_project = repository.create("DevSnap")

    loaded_project = repository.get(created_project.id)

    assert loaded_project == created_project


def test_get_returns_none_for_unknown_id(repository: ProjectRepository) -> None:
    project = repository.get(123)

    assert project is None


def test_create_strips_whitespaces(repository: ProjectRepository) -> None:
    project = repository.create("    DevSnap    ")

    assert project.name == "DevSnap"


def test_create_rejects_empty_name(repository: ProjectRepository) -> None:
    with pytest.raises(ValueError):
        repository.create("")


def test_create_rejects_duplicate_name(repository: ProjectRepository) -> None:
    repository.create("DevSnap")

    with pytest.raises(ProjectNameAlreadyExistsError):
        repository.create("devsnap")


def test_list_all_empty_db(repository: ProjectRepository) -> None:
    projects = repository.list_all()
    assert projects == []


def test_list_all_alphabetic(repository: ProjectRepository) -> None:
    project1 = repository.create("M")
    project2 = repository.create("A")
    project3 = repository.create("I")
    project4 = repository.create("F")

    projects = repository.list_all()

    assert (
        projects[0].name == "A"
        and projects[1].name == "F"
        and projects[2].name == "I"
        and projects[3].name == "M"
    )


def test_rename(repository: ProjectRepository) -> None:
    project = repository.create("Old name")

    renamed = repository.rename(project.id, "New name")

    assert renamed is not None
    assert renamed.id == project.id
    assert renamed.name == "New name"

    returned = repository.get(project.id)
    assert returned == renamed


def test_delete_removes_existing_project(repository: ProjectRepository) -> None:
    project = repository.create("DevSnap")

    deleted = repository.delete(project.id)

    assert deleted is True
    assert repository.get(project.id) is None


def test_delete_returns_false_for_unknown_id(repository: ProjectRepository) -> None:
    deleted = repository.delete(123)

    assert deleted is False
