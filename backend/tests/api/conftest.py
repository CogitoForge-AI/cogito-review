import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import get_current_user
from app.main import create_app
from app.rbac.catalog import RoleKey
from app.rbac.repositories import RbacRepository
from app.repositories.team_members import TeamMemberRepository
from app.repositories.teams import DEFAULT_TEAM_ID
from app.repositories.users import UserRepository, UserRow


@asynccontextmanager
async def authenticated_client(
    *,
    is_org_admin: bool,
    team_role: str | None = None,
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async with app.router.lifespan_context(app):
        async with app.state.pool.acquire() as conn:
            user = await UserRepository(conn).upsert_oidc_user(
                oidc_sub=f"git-conn-{uuid.uuid4()}",
                email=f"git-conn-{uuid.uuid4()}@test.com",
                name="Git Connection Test User",
                is_org_admin=is_org_admin,
            )
            if is_org_admin:
                await RbacRepository(conn).set_organization_role(
                    user.id,
                    RoleKey.ORG_ADMIN,
                )
            else:
                await RbacRepository(conn).set_organization_role(
                    user.id,
                    RoleKey.ORG_MEMBER,
                )
                if team_role is not None:
                    await TeamMemberRepository(conn).add(
                        team_id=DEFAULT_TEAM_ID,
                        user_id=user.id,
                        role=team_role,
                    )
            refreshed = await UserRepository(conn).get(user.id)
        assert refreshed is not None

        async def override_get_current_user() -> UserRow:
            return refreshed

        app.dependency_overrides[get_current_user] = override_get_current_user
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client

    app.dependency_overrides.clear()


@pytest.fixture
async def admin_client_with_db() -> AsyncIterator[AsyncClient]:
    async with authenticated_client(is_org_admin=True) as client:
        yield client


@pytest.fixture
async def member_client_with_db() -> AsyncIterator[AsyncClient]:
    async with authenticated_client(
        is_org_admin=False,
        team_role=RoleKey.MEMBER.value,
    ) as client:
        yield client
