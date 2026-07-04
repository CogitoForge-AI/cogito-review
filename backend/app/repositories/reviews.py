from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

_REVIEW_SELECT = """
    id, provider, repo_full_name, pr_number, pr_title,
    pr_url, pr_author, head_sha, base_sha, base_ref, head_ref,
    status, delivery_id, repo_integration_id, team_id,
    error_message, started_at, completed_at, created_at,
    summary_comment_posted, inline_comments_posted, inline_comments_skipped,
    review_type, parent_review_id, comment_artifact_id, review_finding_id,
    comment_kind, thread_root_remote_comment_id, trigger_remote_comment_id,
    trigger_body, trigger_actor_login, response_remote_comment_id, response_body
"""


@dataclass(frozen=True, slots=True)
class ReviewRow:
    id: UUID
    provider: str
    repo_full_name: str
    pr_number: int
    pr_title: str
    pr_url: str
    pr_author: str
    head_sha: str
    base_sha: str
    base_ref: str
    head_ref: str
    status: str
    delivery_id: str | None
    repo_integration_id: UUID | None
    team_id: UUID
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    summary_comment_posted: bool = False
    inline_comments_posted: int = 0
    inline_comments_skipped: int = 0
    findings_count: int = 0
    review_type: str = "full_review"
    parent_review_id: UUID | None = None
    comment_artifact_id: UUID | None = None
    review_finding_id: UUID | None = None
    comment_kind: str | None = None
    thread_root_remote_comment_id: str | None = None
    trigger_remote_comment_id: str | None = None
    trigger_body: str | None = None
    trigger_actor_login: str | None = None
    response_remote_comment_id: str | None = None
    response_body: str | None = None


@dataclass(frozen=True, slots=True)
class ReviewFindingRow:
    id: UUID
    review_id: UUID
    severity: str
    file_path: str | None
    line_start: int | None
    line_end: int | None
    title: str
    body: str
    created_at: datetime


class ReviewRepository:
    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    def _review_filter_clauses(
        self,
        *,
        team_ids: list[UUID] | None = None,
        status: str | None = None,
        review_type: str | None = None,
        repo_full_names: list[str] | None = None,
        pr_number: int | None = None,
        search: str | None = None,
    ) -> tuple[list[str], list[object]]:
        clauses = ["1=1"]
        args: list[object] = []
        idx = 1
        if team_ids is not None:
            clauses.append(f"team_id = ANY(${idx}::uuid[])")
            args.append(team_ids)
            idx += 1
        if status:
            clauses.append(f"status = ${idx}")
            args.append(status)
            idx += 1
        if review_type:
            clauses.append(f"review_type = ${idx}")
            args.append(review_type)
            idx += 1
        if repo_full_names:
            clauses.append(f"repo_full_name = ANY(${idx}::text[])")
            args.append(repo_full_names)
            idx += 1
        if pr_number is not None:
            clauses.append(f"pr_number = ${idx}")
            args.append(pr_number)
            idx += 1
        if search:
            pattern = f"%{search}%"
            clauses.append(
                f"(repo_full_name ILIKE ${idx} OR pr_title ILIKE ${idx} "
                f"OR pr_author ILIKE ${idx} OR head_ref ILIKE ${idx} "
                f"OR base_ref ILIKE ${idx} "
                f"OR CAST(pr_number AS TEXT) ILIKE ${idx})"
            )
            args.append(pattern)
        return clauses, args

    async def list_reviews(
        self,
        *,
        team_ids: list[UUID] | None = None,
        status: str | None = None,
        review_type: str | None = None,
        repo_full_names: list[str] | None = None,
        pr_number: int | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ReviewRow]:
        clauses, args = self._review_filter_clauses(
            team_ids=team_ids,
            status=status,
            review_type=review_type,
            repo_full_names=repo_full_names,
            pr_number=pr_number,
            search=search,
        )
        idx = len(args) + 1
        args.extend([limit, offset])
        query = f"""
            SELECT r.id, r.provider, r.repo_full_name, r.pr_number, r.pr_title,
                   r.pr_url, r.pr_author, r.head_sha, r.base_sha, r.base_ref,
                   r.head_ref, r.status, r.delivery_id, r.repo_integration_id,
                   r.team_id, r.error_message, r.started_at,
                   r.completed_at, r.created_at, r.summary_comment_posted,
                   r.inline_comments_posted, r.inline_comments_skipped,
                   r.review_type, r.parent_review_id, r.comment_artifact_id,
                   r.review_finding_id, r.comment_kind,
                   r.thread_root_remote_comment_id, r.trigger_remote_comment_id,
                   r.trigger_body, r.trigger_actor_login,
                   r.response_remote_comment_id, r.response_body,
                   (
                       SELECT COUNT(*)::int
                       FROM review_findings rf
                       WHERE rf.review_id = r.id
                   ) AS findings_count
            FROM reviews r
            WHERE {" AND ".join(clauses)}
            ORDER BY r.created_at DESC
            LIMIT ${idx} OFFSET ${idx + 1}
        """
        rows = await self._conn.fetch(query, *args)
        return [_row_to_review(row) for row in rows]

    async def count_reviews(
        self,
        *,
        team_ids: list[UUID] | None = None,
        status: str | None = None,
        review_type: str | None = None,
        repo_full_names: list[str] | None = None,
        pr_number: int | None = None,
        search: str | None = None,
    ) -> int:
        clauses, args = self._review_filter_clauses(
            team_ids=team_ids,
            status=status,
            review_type=review_type,
            repo_full_names=repo_full_names,
            pr_number=pr_number,
            search=search,
        )
        query = f"SELECT COUNT(*)::int FROM reviews WHERE {' AND '.join(clauses)}"
        return await self._conn.fetchval(query, *args) or 0

    async def count_reviews_by_status(
        self,
        *,
        team_ids: list[UUID] | None = None,
    ) -> dict[str, int]:
        clauses, args = self._review_filter_clauses(team_ids=team_ids)
        query = f"""
            SELECT status, COUNT(*)::int AS count
            FROM reviews
            WHERE {" AND ".join(clauses)}
            GROUP BY status
        """
        rows = await self._conn.fetch(query, *args)
        counts = {"pending": 0, "running": 0, "completed": 0, "failed": 0}
        for row in rows:
            status = row["status"]
            if status in counts:
                counts[status] = row["count"]
        return counts

    async def get(self, review_id: UUID) -> ReviewRow | None:
        row = await self._conn.fetchrow(
            f"SELECT {_REVIEW_SELECT} FROM reviews WHERE id = $1",
            review_id,
        )
        return _row_to_review(row) if row else None

    async def get_by_delivery_id(self, delivery_id: str) -> ReviewRow | None:
        row = await self._conn.fetchrow(
            f"SELECT {_REVIEW_SELECT} FROM reviews WHERE delivery_id = $1",
            delivery_id,
        )
        return _row_to_review(row) if row else None

    async def get_by_repo_pr_sha(
        self,
        repo_full_name: str,
        pr_number: int,
        head_sha: str,
    ) -> ReviewRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_REVIEW_SELECT}
            FROM reviews
            WHERE repo_full_name = $1 AND pr_number = $2 AND head_sha = $3
              AND review_type = 'full_review'
            """,
            repo_full_name,
            pr_number,
            head_sha,
        )
        return _row_to_review(row) if row else None

    async def create(
        self,
        *,
        provider: str,
        repo_full_name: str,
        pr_number: int,
        head_sha: str,
        delivery_id: str | None,
        repo_integration_id: UUID | None = None,
        team_id: UUID | None = None,
        pr_title: str = "",
        pr_url: str = "",
        pr_author: str = "",
        base_sha: str = "",
        base_ref: str = "",
        head_ref: str = "",
    ) -> ReviewRow:
        try:
            row = await self._conn.fetchrow(
                f"""
                INSERT INTO reviews (
                    provider, repo_full_name, pr_number, pr_title, pr_url, pr_author,
                    head_sha, base_sha, base_ref, head_ref, status,
                    delivery_id, repo_integration_id, team_id
                )
                VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                    'pending', $11, $12, $13
                )
                RETURNING {_REVIEW_SELECT}
                """,
                provider,
                repo_full_name,
                pr_number,
                pr_title,
                pr_url,
                pr_author,
                head_sha,
                base_sha,
                base_ref,
                head_ref,
                delivery_id,
                repo_integration_id,
                team_id,
            )
        except asyncpg.UniqueViolationError:
            return await self._get_existing_review(
                repo_full_name=repo_full_name,
                pr_number=pr_number,
                head_sha=head_sha,
                delivery_id=delivery_id,
            )
        if row is None:
            return await self._get_existing_review(
                repo_full_name=repo_full_name,
                pr_number=pr_number,
                head_sha=head_sha,
                delivery_id=delivery_id,
            )
        return _row_to_review(row)

    async def _get_existing_review(
        self,
        *,
        repo_full_name: str,
        pr_number: int,
        head_sha: str,
        delivery_id: str | None,
    ) -> ReviewRow:
        if delivery_id:
            existing = await self.get_by_delivery_id(delivery_id)
            if existing:
                return existing
        existing = await self.get_by_repo_pr_sha(
            repo_full_name,
            pr_number,
            head_sha,
        )
        if existing:
            return existing
        msg = "Failed to create review"
        raise RuntimeError(msg)

    async def update_status(
        self,
        review_id: UUID,
        *,
        status: str,
        error_message: str | None = None,
        set_started: bool = False,
        set_completed: bool = False,
    ) -> ReviewRow | None:
        row = await self._conn.fetchrow(
            f"""
            UPDATE reviews
            SET status = $2,
                error_message = COALESCE($3, error_message),
                started_at = CASE
                    WHEN $4 THEN COALESCE(started_at, now())
                    ELSE started_at
                END,
                completed_at = CASE WHEN $5 THEN now() ELSE completed_at END
            WHERE id = $1
            RETURNING {_REVIEW_SELECT}
            """,
            review_id,
            status,
            error_message,
            set_started,
            set_completed,
        )
        return _row_to_review(row) if row else None

    async def update_request_metadata(
        self,
        review_id: UUID,
        *,
        pr_title: str = "",
        pr_url: str = "",
        pr_author: str = "",
        head_sha: str = "",
        base_sha: str = "",
        base_ref: str = "",
        head_ref: str = "",
    ) -> None:
        await self._conn.execute(
            """
            UPDATE reviews
            SET pr_title = CASE WHEN $2 <> '' THEN $2 ELSE pr_title END,
                pr_url = CASE WHEN $3 <> '' THEN $3 ELSE pr_url END,
                pr_author = CASE WHEN $4 <> '' THEN $4 ELSE pr_author END,
                head_sha = CASE WHEN $5 <> '' THEN $5 ELSE head_sha END,
                base_sha = CASE WHEN $6 <> '' THEN $6 ELSE base_sha END,
                base_ref = CASE WHEN $7 <> '' THEN $7 ELSE base_ref END,
                head_ref = CASE WHEN $8 <> '' THEN $8 ELSE head_ref END
            WHERE id = $1
            """,
            review_id,
            pr_title,
            pr_url,
            pr_author,
            head_sha,
            base_sha,
            base_ref,
            head_ref,
        )

    async def update_delivery_stats(
        self,
        review_id: UUID,
        *,
        summary_comment_posted: bool,
        inline_comments_posted: int,
        inline_comments_skipped: int,
    ) -> None:
        await self._conn.execute(
            """
            UPDATE reviews
            SET summary_comment_posted = $2,
                inline_comments_posted = $3,
                inline_comments_skipped = $4
            WHERE id = $1
            """,
            review_id,
            summary_comment_posted,
            inline_comments_posted,
            inline_comments_skipped,
        )

    async def reset_for_retry(self, review_id: UUID) -> ReviewRow | None:
        async with self._conn.transaction():
            await self._conn.execute(
                "DELETE FROM review_findings WHERE review_id = $1",
                review_id,
            )
            row = await self._conn.fetchrow(
                f"""
                UPDATE reviews
                SET status = 'pending',
                    error_message = NULL,
                    started_at = NULL,
                    completed_at = NULL,
                    summary_comment_posted = false,
                    inline_comments_posted = 0,
                    inline_comments_skipped = 0
                WHERE id = $1
                RETURNING {_REVIEW_SELECT}
                """,
                review_id,
            )
        return _row_to_review(row) if row else None

    async def list_findings(self, review_id: UUID) -> list[ReviewFindingRow]:
        rows = await self._conn.fetch(
            """
            SELECT id, review_id, severity, file_path, line_start, line_end,
                   title, body, created_at
            FROM review_findings
            WHERE review_id = $1
            ORDER BY
                CASE severity
                    WHEN 'critical' THEN 0
                    WHEN 'warning' THEN 1
                    WHEN 'info' THEN 2
                    ELSE 3
                END,
                created_at
            """,
            review_id,
        )
        return [_row_to_finding(row) for row in rows]

    async def replace_findings(
        self,
        review_id: UUID,
        findings: list[dict[str, object]],
    ) -> list[ReviewFindingRow]:
        inserted: list[ReviewFindingRow] = []
        async with self._conn.transaction():
            await self._conn.execute(
                "DELETE FROM review_findings WHERE review_id = $1",
                review_id,
            )
            for finding in findings:
                row = await self._conn.fetchrow(
                    """
                    INSERT INTO review_findings (
                        review_id, severity, file_path,
                        line_start, line_end, title, body
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING id, review_id, severity, file_path, line_start,
                              line_end, title, body, created_at
                    """,
                    review_id,
                    finding["severity"],
                    finding.get("file_path"),
                    finding.get("line_start"),
                    finding.get("line_end"),
                    finding["title"],
                    finding["body"],
                )
                if row is not None:
                    inserted.append(_row_to_finding(row))
        return inserted

    async def get_by_trigger_comment_id(
        self,
        trigger_remote_comment_id: str,
    ) -> ReviewRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_REVIEW_SELECT}
            FROM reviews
            WHERE review_type = 'followup'
              AND trigger_remote_comment_id = $1
            """,
            trigger_remote_comment_id,
        )
        return _row_to_review(row) if row else None

    async def create_followup(
        self,
        *,
        artifact,
        parsed,
        delivery_id: str | None,
    ) -> ReviewRow:
        parent = await self.get(artifact.review_id)
        if parent is None:
            msg = f"Parent review not found: {artifact.review_id}"
            raise ValueError(msg)
        head_sha = parsed.head_sha or parent.head_sha
        row = await self._conn.fetchrow(
            f"""
            INSERT INTO reviews (
                provider, repo_full_name, pr_number, pr_title, pr_url, pr_author,
                head_sha, base_sha, base_ref, head_ref, status,
                delivery_id, repo_integration_id, team_id,
                review_type, parent_review_id, comment_artifact_id,
                review_finding_id, comment_kind, thread_root_remote_comment_id,
                trigger_remote_comment_id, trigger_body, trigger_actor_login
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                'pending', $11, $12, $13,
                'followup', $14, $15, $16, $17, $18, $19, $20, $21
            )
            RETURNING {_REVIEW_SELECT}
            """,
            parent.provider,
            parent.repo_full_name,
            parent.pr_number,
            parent.pr_title,
            parent.pr_url,
            parent.pr_author,
            head_sha,
            parent.base_sha,
            parent.base_ref,
            parent.head_ref,
            delivery_id,
            parent.repo_integration_id,
            parent.team_id,
            parent.id,
            artifact.id,
            artifact.review_finding_id,
            artifact.comment_kind,
            artifact.remote_comment_id,
            parsed.trigger_remote_comment_id,
            parsed.trigger_body,
            parsed.actor_login,
        )
        if row is None:
            msg = "Failed to create follow-up review"
            raise RuntimeError(msg)
        return _row_to_review(row)

    async def update_followup_response(
        self,
        review_id: UUID,
        *,
        response_remote_comment_id: str,
        response_body: str | None = None,
    ) -> None:
        await self._conn.execute(
            """
            UPDATE reviews
            SET response_remote_comment_id = $2,
                response_body = COALESCE($3, response_body)
            WHERE id = $1 AND review_type = 'followup'
            """,
            review_id,
            response_remote_comment_id,
            response_body,
        )


def _row_to_review(row: asyncpg.Record) -> ReviewRow:
    return ReviewRow(
        id=row["id"],
        provider=row["provider"],
        repo_full_name=row["repo_full_name"],
        pr_number=row["pr_number"],
        pr_title=row["pr_title"],
        pr_url=row["pr_url"],
        pr_author=row["pr_author"],
        head_sha=row["head_sha"],
        base_sha=row["base_sha"],
        base_ref=row["base_ref"],
        head_ref=row["head_ref"],
        status=row["status"],
        delivery_id=row["delivery_id"],
        repo_integration_id=row["repo_integration_id"],
        team_id=row["team_id"],
        error_message=row["error_message"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        created_at=row["created_at"],
        summary_comment_posted=row["summary_comment_posted"],
        inline_comments_posted=row["inline_comments_posted"],
        inline_comments_skipped=row["inline_comments_skipped"],
        findings_count=row["findings_count"] if "findings_count" in row else 0,
        review_type=row["review_type"] if "review_type" in row else "full_review",
        parent_review_id=row["parent_review_id"] if "parent_review_id" in row else None,
        comment_artifact_id=(
            row["comment_artifact_id"] if "comment_artifact_id" in row else None
        ),
        review_finding_id=(
            row["review_finding_id"] if "review_finding_id" in row else None
        ),
        comment_kind=row["comment_kind"] if "comment_kind" in row else None,
        thread_root_remote_comment_id=(
            row["thread_root_remote_comment_id"]
            if "thread_root_remote_comment_id" in row
            else None
        ),
        trigger_remote_comment_id=(
            row["trigger_remote_comment_id"]
            if "trigger_remote_comment_id" in row
            else None
        ),
        trigger_body=row["trigger_body"] if "trigger_body" in row else None,
        trigger_actor_login=(
            row["trigger_actor_login"] if "trigger_actor_login" in row else None
        ),
        response_remote_comment_id=(
            row["response_remote_comment_id"]
            if "response_remote_comment_id" in row
            else None
        ),
        response_body=row["response_body"] if "response_body" in row else None,
    )


def _row_to_finding(row: asyncpg.Record) -> ReviewFindingRow:
    return ReviewFindingRow(
        id=row["id"],
        review_id=row["review_id"],
        severity=row["severity"],
        file_path=row["file_path"],
        line_start=row["line_start"],
        line_end=row["line_end"],
        title=row["title"],
        body=row["body"],
        created_at=row["created_at"],
    )
