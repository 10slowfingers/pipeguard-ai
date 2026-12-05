from __future__ import annotations

import json

import httpx
import pytest

from app.services.git_pr_service import GitPRService, PatchPRRequest


def _sample_request(eligible: bool = True) -> PatchPRRequest:
    return PatchPRRequest(
        patch_id="c71e80b1-2c44-4d09-b88f-92831a5e1099",
        dbt_model="fct_revenue",
        file_path="models/marts/fct_revenue.sql",
        patched_code="SELECT SUM(o.gross_amount_usd) AS total_revenue FROM {{ ref('stg_orders') }} o\n",
        unified_diff="--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1 +1 @@\n-gross_amt_usd\n+gross_amount_usd\n",
        root_cause="Renamed column gross_amt_usd -> gross_amount_usd.",
        summary="Update gross_amt_usd reference in fct_revenue.sql",
        sandbox_summary="Completed successfully: 2 models, 4 tests passed, 0 errors. Row diff 0.0%.",
        eligible_for_pr=eligible,
    )


async def test_refuses_to_open_pr_when_patch_failed_sandbox() -> None:
    svc = GitPRService(github_token="", github_repo="")
    with pytest.raises(ValueError, match="not eligible"):
        await svc.open_verified_pr(_sample_request(eligible=False))


async def test_local_mode_returns_branch_and_downloadable_patch_without_github_token() -> None:
    svc = GitPRService(github_token="", github_repo="")
    result = await svc.open_verified_pr(_sample_request(eligible=True))

    assert result.mode == "local_patch"
    assert result.pr_branch == "pipeguard/fix-fct-revenue-c71e80"
    assert result.pr_url is None
    assert "+gross_amount_usd" in result.patch_content


async def test_github_mode_creates_branch_commit_and_pr_never_merges() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "abc123head"}})
        if request.method == "POST" and request.url.path.endswith("/git/refs"):
            return httpx.Response(201, json={"ref": "refs/heads/pipeguard/fix-fct-revenue-c71e80"})
        if request.method == "GET" and "/contents/" in request.url.path:
            return httpx.Response(200, json={"sha": "file-sha-999"})
        if request.method == "PUT" and "/contents/" in request.url.path:
            return httpx.Response(200, json={"commit": {"sha": "commit-sha-777"}})
        if request.method == "POST" and request.url.path.endswith("/pulls"):
            body = json.loads(request.content)
            assert "Completed successfully" in body["body"]
            return httpx.Response(201, json={"html_url": "https://github.com/org/repo/pull/42"})
        raise AssertionError(f"Unexpected call: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://api.github.com") as client:
        svc = GitPRService(github_token="ghp_test", github_repo="org/repo", http_client=client)
        result = await svc.open_verified_pr(_sample_request(eligible=True))

    assert result.mode == "github_pr"
    assert result.pr_url == "https://github.com/org/repo/pull/42"
    assert result.pr_branch == "pipeguard/fix-fct-revenue-c71e80"
    # Guarantee no merge endpoint was ever called (G5.4)
    assert not any(path.endswith("/merge") for _, path in calls)
