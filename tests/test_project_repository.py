import pytest


from devsnap.repositories.project_repository import (
    ProjectRepository,
    ProjectNameAlreadyExistsError,
)


def test_create_returns_created_project(project_repository: ProjectRepository) -> None:
    project = project_repository.create("DevSnap")

    assert project.id is not None
    assert project.name == "DevSnap"


def test_get_returns_created_project(project_repository: ProjectRepository) -> None:
    created_project = project_repository.create("DevSnap")

    loaded_project = project_repository.get(created_project.id)

    assert loaded_project == created_project


def test_get_returns_none_for_unknown_id(project_repository: ProjectRepository) -> None:
    project = project_repository.get(123)

    assert project is None


def test_create_strips_whitespaces(project_repository: ProjectRepository) -> None:
    project = project_repository.create("    DevSnap    ")

    assert project.name == "DevSnap"


def test_create_rejects_empty_name(project_repository: ProjectRepository) -> None:
    with pytest.raises(ValueError):
        project_repository.create("")


def test_create_rejects_duplicate_name(project_repository: ProjectRepository) -> None:
    project_repository.create("DevSnap")

    with pytest.raises(ProjectNameAlreadyExistsError):
        project_repository.create("devsnap")


def test_list_all_empty_db(project_repository: ProjectRepository) -> None:
    projects = project_repository.list_all()
    assert projects == []


def test_list_all_alphabetic(project_repository: ProjectRepository) -> None:
    project1 = project_repository.create("M")
    project2 = project_repository.create("A")
    project3 = project_repository.create("I")
    project4 = project_repository.create("F")

    projects = project_repository.list_all()

    assert (
        projects[0].name == "A"
        and projects[1].name == "F"
        and projects[2].name == "I"
        and projects[3].name == "M"
    )


def test_rename(project_repository: ProjectRepository) -> None:
    project = project_repository.create("Old name")

    renamed = project_repository.rename(project.id, "New name")

    assert renamed is not None
    assert renamed.id == project.id
    assert renamed.name == "New name"

    returned = project_repository.get(project.id)
    assert returned == renamed


def test_delete_removes_existing_project(project_repository: ProjectRepository) -> None:
    project = project_repository.create("DevSnap")

    deleted = project_repository.delete(project.id)

    assert deleted is True
    assert project_repository.get(project.id) is None


def test_delete_returns_false_for_unknown_id(project_repository: ProjectRepository) -> None:
    deleted = project_repository.delete(123)

    assert deleted is False
