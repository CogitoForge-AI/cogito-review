from coreview_shared.workspace.git_mirror import MirrorOperator


def test_mirror_fetch_refspec_uses_head_ref() -> None:
    operator = MirrorOperator()
    refspecs = operator._mirror_fetch_refspecs(
        head_sha="deadbeef0123456789deadbeef0123456789",
        head_ref="feature/foo",
        pr_number=2,
    )
    assert refspecs == ["refs/heads/feature/foo:refs/heads/feature/foo"]


def test_mirror_fetch_refspec_uses_bitbucket_pr_ref() -> None:
    operator = MirrorOperator()
    refspecs = operator._mirror_fetch_refspecs(
        head_sha="deadbeef0123456789deadbeef0123456789",
        head_ref="",
        pr_number=2,
    )
    assert refspecs == [
        "refs/pull-requests/2/from:refs/pull-requests/2/from",
    ]


def test_mirror_fetch_refspec_fetches_all_heads_without_branch() -> None:
    operator = MirrorOperator()
    refspecs = operator._mirror_fetch_refspecs(
        head_sha="deadbeef0123456789deadbeef0123456789",
        head_ref="",
        pr_number=None,
    )
    assert refspecs == ["+refs/heads/*:refs/heads/*"]
