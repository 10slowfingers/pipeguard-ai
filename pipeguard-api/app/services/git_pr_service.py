from __future__ import annotations

import base64
import re
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class PatchPRRequest:
    patch_id: str
    dbt_model: str | None
    file_path: str
    patched_code: str
    unified_diff: str
    root_cause: str
    summary: str
    sandbox_summary: str
    eligible_for_pr: bool
    pr_title: str | None = None


@dataclass(frozen=True)
class PRDeliveryResult:
    mode: str  # "github_pr" | "local_patch"
    pr_branch: str
    pr_url: str | None
    patch_content: str


def build_branch_name(dbt_model: str | None, file_path: str, patch_id: str) -> str:
    raw = dbt_model or file_path.rsplit("/", 1)[-1].split(".")[0]
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-") or "patch"
    short_id = re.sub(r"[^a-zA-Z0-9]", "", patch_id)[:6].lower()
    return f"pipeguard/fix-{slug}-{short_id}"


class GitPRService:
    """Opens verified GitHub PRs (NEVER auto-merges) or falls back to local .patch export."""

    def __init__(
        self,
        github_token: str = "",
        github_repo: str = "",
        base_branch: str = "main",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._token = github_token.strip()
        self._repo = github_repo.strip()
        self._base_branch = base_branch
        self._http_client = http_client

    async def open_verified_pr(self, req: PatchPRRequest) -> PRDeliveryResult:
        if not req.eligible_for_pr:
            raise ValueError("Patch is not eligible for PR (failed sandbox or safety checks)")

        branch = build_branch_name(req.dbt_model, req.file_path, req.patch_id)
        if not self._token or not self._repo:
            return PRDeliveryResult(
                mode="local_patch",
                pr_branch=branch,
                pr_url=None,
                patch_content=req.unified_diff,
            )

        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        own_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(base_url="https://api.github.com", timeout=20.0)
        try:
            ref_res = await client.get(f"/repos/{self._repo}/git/ref/heads/{self._base_branch}", headers=headers)
            ref_res.raise_for_status()
            head_sha = ref_res.json()["object"]["sha"]

            create_ref = await client.post(
                f"/repos/{self._repo}/git/refs",
                headers=headers,
                json={"ref": f"refs/heads/{branch}", "sha": head_sha},
            )
            create_ref.raise_for_status()

            existing = await client.get(
                f"/repos/{self._repo}/contents/{req.file_path}",
                params={"ref": branch},
                headers=headers,
            )
            existing_sha = existing.json().get("sha") if existing.status_code == 200 else None

            put_body: dict[str, object] = {
                "message": f"fix(dbt): {req.summary}",
                "content": base64.b64encode(req.patched_code.encode("utf-8")).decode("ascii"),
                "branch": branch,
            }
            if existing_sha:
                put_body["sha"] = existing_sha

            put_res = await client.put(
                f"/repos/{self._repo}/contents/{req.file_path}",
                headers=headers,
                json=put_body,
            )
            put_res.raise_for_status()

            pr_title = req.pr_title or f"fix(pipeguard): {req.summary}"
            pr_body = (
                f"## Kök Neden\n{req.root_cause}\n\n"
                f"## Sandbox Doğrulama Kanıtı\n`{req.sandbox_summary}`\n\n"
                f"---\n*Opened by PipeGuard AI — production dalına otomatik birleştirme kapalıdır; insan onayı gerektirir.*"
            )
            pr_res = await client.post(
                f"/repos/{self._repo}/pulls",
                headers=headers,
                json={
                    "title": pr_title,
                    "head": branch,
                    "base": self._base_branch,
                    "body": pr_body,
                },
            )
            pr_res.raise_for_status()
            return PRDeliveryResult(
                mode="github_pr",
                pr_branch=branch,
                pr_url=pr_res.json()["html_url"],
                patch_content=req.unified_diff,
            )
        finally:
            if own_client:
                await client.aclose()
