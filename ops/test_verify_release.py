import importlib.util
from pathlib import Path
from unittest import TestCase

path=Path(__file__).with_name("verify-release.py")
spec=importlib.util.spec_from_file_location("release_proof",path)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReleaseProofTests(TestCase):
    sha = "a" * 40
    digest = "sha256:" + "b" * 64

    def setUp(self):
        repo = {"full_name": module.REPO}
        self.run_info = dict(id=123, run_attempt=1, head_sha=self.sha, head_branch="main",
                             status="in_progress", event="push", repository=repo,
                             head_repository=repo, path=module.WORKFLOW)
        self.jobs=[dict(name=name, conclusion="success", status="completed") for name in ("test","publish")]
        self.jobs.append(dict(name="activate-ru / activate ru "+self.digest, status="in_progress"))
        for job in self.jobs:
            job.update(head_sha=self.sha,run_id=123,run_attempt=1)
        self.branch=self.sha
        self.blobs=dict(module.APPROVED)

    def get(self, route):
        if route.startswith("contents/"):
            return {"sha": self.blobs[route[9:].split("?")[0]]}
        if route.endswith("/jobs?per_page=100"):
            return {"jobs": self.jobs}
        if route.startswith("git/ref/heads/"):
            return {"object":{"sha":self.branch}}
        self.assertEqual(route,"actions/runs/123/attempts/1")
        return self.run_info

    def verify(self):
        module.verify("123-1",self.sha,self.digest,"ru","activate",self.get)

    def test_match(self):
        self.verify()

    def test_wrong_digest_or_role(self):
        self.jobs[-1]["name"]="activate-com / activate com "+self.digest
        with self.assertRaises(ValueError): self.verify()

    def test_unapproved_workflow(self):
        self.blobs[module.WORKFLOW]="0"*40
        with self.assertRaises(ValueError): self.verify()

    def test_stale_branch(self):
        self.branch="f"*40
        with self.assertRaises(ValueError): self.verify()

    def test_failed_or_previous_attempt(self):
        self.jobs[1]["run_attempt"]=2
        with self.assertRaises(ValueError): self.verify()

    def test_own_recovery_after_main_advances(self):
        self.branch = "f" * 40
        self.jobs[-1]["name"] = "recover-ru / abort ru " + self.digest
        module.verify("123-1", self.sha, self.digest, "ru", "abort", self.get)
        self.jobs[-1]["status"] = "completed"
        with self.assertRaises(ValueError):
            module.verify("123-1", self.sha, self.digest, "ru", "abort", self.get)

    def test_previous_attempt_must_be_terminal_and_belong_to_this_push(self):
        for conclusion, expected in (("success", "success"), ("failure", "recover"), ("cancelled", "recover")):
            self.run_info.update(status="completed", conclusion=conclusion)
            self.assertEqual(module.previous_outcome("123-1", self.sha, self.get), expected)
        self.run_info["status"] = "in_progress"
        with self.assertRaises(ValueError): module.previous_outcome("123-1", self.sha, self.get)
        self.run_info.update(status="completed", event="pull_request")
        with self.assertRaises(ValueError): module.previous_outcome("123-1", self.sha, self.get)
