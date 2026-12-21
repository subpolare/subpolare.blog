"""Verify the selected digest against the active job of the approved Actions workflow."""

import json
import re
import sys
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

REPO = "subpolare/subpolare.blog"
BRANCH = "main"
WORKFLOW = ".github/workflows/release.yml"
REQUIRED_JOBS = ("test", "publish")
APPROVED = {'.github/workflows/release.yml': '3e39d62996a6039e09a03e887fc1dc32448c248a', '.github/workflows/mirror-phase.yml': 'c85261081f9113e3971fc7b96878c1467f14e6a0', 'ops/release.sh': '92a6a787f4429c846aa28ce99cfa3b87be785a34'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def require(condition):
    if not condition:
        raise ValueError("Release has no matching approval")


def checked_run(attempt, sha, get):
    require(re.fullmatch(r"[0-9]{1,20}-[0-9]{1,10}", attempt))
    require(re.fullmatch(r"[0-9a-f]{40}", sha))
    run_id, number = map(int, attempt.split("-"))
    route = f"actions/runs/{run_id}/attempts/{number}"
    run = get(route)
    require(
        run["id"] == run_id
        and run["run_attempt"] == number
        and run["head_sha"] == sha
        and run["head_branch"] == BRANCH
        and run["event"] == "push"
        and run["repository"]["full_name"] == REPO
        and run["head_repository"]["full_name"] == REPO
        and run["path"]
        in (WORKFLOW, WORKFLOW + "@" + BRANCH, WORKFLOW + "@refs/heads/" + BRANCH)
    )
    return run, route, run_id, number


def previous_outcome(attempt, sha, get):
    run, route, run_id, number = checked_run(attempt, sha, get)
    require(run["status"] == "completed" and isinstance(run["conclusion"], str))
    if run["conclusion"] == "success":
        return "success"
    # A maintenance job can be cancelled after the actual release succeeded.
    # Preserve the verified pair only for this exact push, attempt and job.
    jobs = get(route + "/jobs?per_page=100")["jobs"]
    if any(j["name"] == "verify-mirrors" and j["head_sha"] == sha
           and j["run_id"] == run_id and j.get("run_attempt") == number
           and j["status"] == "completed" and j["conclusion"] == "success" for j in jobs):
        return "success"
    return "recover"


def verify(attempt, sha, digest, role, phase, get):
    require(role in ("ru", "com") and phase in ("prepare", "migrate", "activate", "media", "abort", "finish"))
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest))
    run, route, run_id, number = checked_run(attempt, sha, get)
    require(run["status"] == "in_progress")
    for path, blob in APPROVED.items():
        require(get(f"contents/{path}?ref={sha}")["sha"] == blob)
    jobs = get(route + "/jobs?per_page=100")["jobs"]
    jobs = [
        job
        for job in jobs
        if job["head_sha"] == sha
        and job["run_id"] == run_id
        and job.get("run_attempt", number) == number
    ]
    for name in REQUIRED_JOBS:
        require(any(j["name"] == name and j["conclusion"] == "success" for j in jobs))
    if phase == "finish":
        require(
            any(
                j["name"] == "verify-mirrors"
                and j["status"] == "completed"
                and j["conclusion"] == "success"
                and j.get("run_attempt") == number
                for j in jobs
            )
        )
    caller = ("recover" if phase == "abort" else phase) + "-" + role
    job_name = f"{caller} / {phase} {role} {digest}"
    require(
        any(
            j["name"] == job_name and j["status"] == "in_progress"
            for j in jobs
        )
    )
    # Compensation restores only the recorded activation for this revision and digest.
    if phase != "abort":
        require(get("git/ref/heads/" + BRANCH)["object"]["sha"] == sha)


def main():
    token = sys.stdin.buffer.readline(8194).strip().decode("ascii")
    require(re.fullmatch(r"[!-~]{1,8192}", token))
    opener = build_opener(ProxyHandler({}), NoRedirect())
    headers = {
        "Authorization": "Bearer " + token,
        "User-Agent": "production-release-controller",
        "Accept": "application/vnd.github+json",
    }

    def get(route):
        request = Request(
            "https://api.github.com/repos/" + REPO + "/" + route, headers=headers
        )
        with opener.open(request, timeout=8) as response:
            body = response.read(2_000_001)
        require(len(body) <= 2_000_000)
        return json.loads(body)

    if len(sys.argv) == 4 and sys.argv[1] == "--outcome":
        print(previous_outcome(*sys.argv[2:], get))
    else:
        verify(*sys.argv[1:], get)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        sys.exit(
            "GitHub verification failed; use a full workflow run for the current branch"
        )
