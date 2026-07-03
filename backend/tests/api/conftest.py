import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import get_current_user
from app.main import create_app
from app.rbac.catalog import RoleKey
from app.rbac.repositories import RbacRepository
from app.repositories.team_members import TeamMemberRepository
from app.repositories.teams import DEFAULT_TEAM_ID
from app.repositories.users import UserRepository, UserRow


@pytest.fixture
async def admin_client_with_db(db_conn) -> AsyncIterator[AsyncClient]:
    user = await UserRepository(db_conn).upsert_oidc_user(
        oidc_sub=f"git-conn-admin-{uuid.uuid4()}",
        email=f"git-conn-admin-{uuid.uuid4()}@test.com",
        name="Git Connection Admin",
        is_org_admin=True,
    )
    await RbacRepository(db_conn).set_organization_role(user.id, RoleKey.ORG_ADMIN)
    refreshed = await UserRepository(db_conn).get(user.id)
    assert refreshed is not None

    app = create_app()

    async def override_get_current_user() -> UserRow:
        return refreshed

    app.dependency_overrides[get_current_user] = override_get_current_user
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def member_client_with_db(db_conn) -> AsyncIterator[AsyncClient]:
    user = await UserRepository(db_conn).upsert_oidc_user(
        oidc_sub=f"git-conn-member-{uuid.uuid4()}",
        email=f"git-conn-member-{uuid.uuid4()}@test.com",
        name="Git Connection Member",
        is_org_admin=False,
    )
    await RbacRepository(db_conn).set_organization_role(user.id, RoleKey.ORG_MEMBER)
    await TeamMemberRepository(db_conn).add(
        team_id=DEFAULT_TEAM_ID,
        user_id=user.id,
        role=RoleKey.MEMBER.value,
    )
    refreshed = await UserRepository(db_conn).get(user.id)
    assert refreshed is not None

    app = create_app()

    async def override_get_current_user() -> UserRow:
        return refreshed

    app.dependency_overrides[get_current_user] = override_get_current_user
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    app.dependency_overrides.clear()
