"""Exercise the installed controller state machine with Git and Docker stand-ins."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


OPS = Path(__file__).parent
OLD = "1" * 40
NEW = "2" * 40
OTHER = "3" * 40
OLD_ID = "sha256:" + "a" * 64
NEW_ID = "sha256:" + "b" * 64
DIGEST = "sha256:" + "c" * 64
PREVIOUS_TAG = "blog-local/rollback:" + "a" * 64
CANDIDATE = "blog-local/rollback:" + "d" * 64
CARE_COMMAND = "/usr/bin/timeout 80 /usr/bin/python3 -I /usr/local/libexec/release-care.py"

HOST = r'''
repo() {
    case "$1" in
        branch) echo main ;;
        status) cat "$state/dirty" ;;
        rev-parse)
            if [[ $2 == HEAD ]]; then cat "$state/head"; else echo "$REMOTE_SHA"; fi ;;
        reset) echo "$3" > "$state/head" ;;
        cat-file) echo tree ;;
        ls-tree) echo "100644 blob file" ;;
        fetch|merge-base|diff) return 0 ;;
        *) echo "Unexpected Git operation" >&2; return 1 ;;
    esac
}
image_id() {
    if [[ $1 == blog-local/rollback:* ]]; then echo "sha256:${1##*:}"
    elif [[ $1 == sha256:* ]]; then echo "$1"
    else echo "$NEW_ID"; fi
}
dkr() {
    if [[ $1 == --config ]]; then
        [[ $3 == login ]] && cat >/dev/null
        return 0
    fi
    if [[ $1 == tag ]]; then return 0; fi
    if [[ $1 == image && $2 == rm ]]; then echo "$*" >> "$state/removed"; return 0; fi
    local item=${!#} id
    if [[ $1 == image && $2 == inspect ]]; then
        id=$(image_id "$item")
        case "$4" in
            '{{.Id}}') echo "$id" ;;
            '{{.Id}} '*) echo "$id $OLD_SHA" ;;
            *) if [[ $id == "$OLD_ID" ]]; then echo "$OLD_SHA"; else echo "$REMOTE_SHA"; fi ;;
        esac
    elif [[ $1 == inspect ]]; then
        id=$(cat "$state/$item") || return 1
        if [[ $3 == *RestartCount* ]]; then echo "$id true 0"; else echo "$id"; fi
    else return 1; fi
}
compose() {
    local ref=$1 id service
    shift
    case "$1" in
    ps) service=${!#}; if [[ -f $state/$service ]]; then echo "$service"; fi ;;
    config|run) return 0 ;;
    up)
        id=$(image_id "$ref")
        if [[ ! -f $state/pending ]]; then echo "missing journal before Compose" >&2; return 1; fi
        if [[ $id == "$NEW_ID" && ${BREAK_SWITCH:-} ]]; then
            echo "$id" > "$state/blog_app"
            if [[ $BREAK_SWITCH == crash ]]; then kill -KILL "$$"; fi
            return 1
        fi
        if [[ $id == "$OLD_ID" && ${BREAK_RESTORE:-} ]]; then return 1; fi
        for service in "${services[@]}"; do echo "$id" > "$state/$service"; done ;;
    *) return 1 ;;
    esac
}
healthy() { [[ -z ${BREAK_HEALTH:-} ]]; }
guard_migrations() { return 0; }
care() {
    [[ $# == 4 && -z ${token+x} && -e /dev/fd/9 && ! -e $state/pending ]] || return 1
    printf '%s %s %s\n' "$1" "$2" "$3" >> "$state/calls"
    printf '%s\n' "$4" >> "$state/care-status"
    [[ -z ${BREAK_CARE:-} ]]
}
'''


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        config = self.root / "config"
        config.mkdir()
        for file in (config / "compose.yml", config / "check-migrations.py", self.root / ".env"):
            file.touch()
        (config / "role").write_text("ru\n")
        (config / "verify-release.py").write_text(
            "import os,sys\n"
            "assert sys.stdin.readline().strip() == 'fixture'\n"
            "if sys.argv[1] == '--outcome':\n"
            "    assert sys.argv[2] == '123-1'\n"
            "    print(os.environ['OUTCOME'])\n"
            "else: assert sys.argv[-2:] == [os.environ['ALLOW_ROLE'],os.environ['ALLOW_PHASE']]\n"
        )
        (self.state / "head").write_text(OLD + "\n")
        (self.state / "dirty").touch()
        for service in ("blog_app", "blog_maintenance", "blog_previews", "blog_media_sync"):
            (self.state / service).write_text(OLD_ID + "\n")
        (self.state / "prepared").write_text(f"{NEW} {DIGEST}\n")
        script = (OPS / "release-host.sh").read_text()
        script = script.replace("base=/srv/subpolare.blog", 'base="$TEST_ROOT"')
        script = script.replace("config=/etc/blog-deploy", 'config="$TEST_ROOT/config"')
        script = script.replace("state=/var/lib/blog-deploy", 'state="$TEST_ROOT/state"')
        script = script.replace("[[ $# == 1 && $EUID == 0 ]]", HOST + '\n[[ $# == 1 ]]')
        # Only immutable installation checks and the OS-specific lock are simulated.
        a = script.index("install_state=$(")
        script = script[:a] + script[script.index("IFS= read -r role", a):]
        script = script.replace("/usr/bin/flock -w 30 9", "true")
        self.assertEqual(script.count(CARE_COMMAND), 1)
        script = script.replace(CARE_COMMAND, "care")
        script = script.replace("/usr/bin/python3 -I", '"' + sys.executable + '" -I')
        script = script.replace("/usr/bin/rm", shutil.which("rm"))
        self.controller = self.root / "controller"
        self.controller.write_text(script)

    def tearDown(self):
        self.assertFalse((self.state / "removed").exists(), "The controller must never retire images directly")

    def run_phase(self, phase, *, attempt="123-1", sha=NEW, ok=True, **options):
        env = {**os.environ, "TEST_ROOT": str(self.root), "OLD_SHA": OLD,
               "REMOTE_SHA": sha, "OLD_ID": OLD_ID, "NEW_ID": NEW_ID,
               "ALLOW_ROLE": (self.root / "config/role").read_text().strip(),
               "ALLOW_PHASE": phase, "OUTCOME": "success", **options}
        result = subprocess.run(
            ["bash", str(self.controller), "--rollback" if phase == "admin" else "--ci"],
            input=f"{phase} {sha} {DIGEST}\n{attempt}\nactor\nfixture\n{options.get('PEER_CARE', 'unknown')}\n", env=env,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result

    def test_only_finish_delegates_the_former_rollback_tag_and_replay_is_safe(self):
        (self.state / "previous").write_text(f"{OTHER} {CANDIDATE}\n")
        self.run_phase("activate")
        self.assertEqual((self.state / "care-candidate").read_text(), f"{NEW} {DIGEST} 123-1 {CANDIDATE}\n")
        self.assertFalse((self.state / "calls").exists())
        self.run_phase("finish")
        self.run_phase("finish")
        self.assertEqual((self.state / "calls").read_text(), f"blog-ru {NEW} {CANDIDATE}\n")
        self.assertFalse((self.state / "care-candidate").exists())
        self.assertEqual((self.state / "previous").read_text(), f"{OLD} {PREVIOUS_TAG}\n")
        self.assertEqual((self.state / "activated").read_text(), f"{NEW} {DIGEST} 123-1\n")

    def test_com_finish_without_an_older_tag(self):
        (self.root / "config/role").write_text("com\n")
        (self.state / "blog_views_sync").write_text(OLD_ID + "\n")
        self.run_phase("activate")
        self.run_phase("finish", PEER_CARE="unrecognized", ok=False)
        self.run_phase("finish", PEER_CARE="warning")
        self.assertEqual((self.state / "care-status").read_text(), "warning\n")
        self.assertEqual((self.state / "calls").read_text(), f"blog-com {NEW} -\n")

    def test_maintenance_failure_keeps_the_release_and_record_for_an_authorized_retry(self):
        (self.state / "previous").write_text(f"{OTHER} {CANDIDATE}\n")
        self.run_phase("activate")
        result = self.run_phase("finish", BREAK_CARE="yes")
        self.assertIn("::warning::", result.stderr)
        self.assertTrue((self.state / "care-candidate").exists())
        self.assertFalse((self.state / "pending").exists())
        self.assertEqual((self.state / "blog_app").read_text().strip(), NEW_ID)
        self.run_phase("finish")
        self.assertEqual((self.state / "calls").read_text(), f"blog-ru {NEW} {CANDIDATE}\n" * 2)

    def test_finish_refuses_stale_journals_unhealthy_services_and_protected_tags(self):
        self.run_phase("activate")
        self.run_phase("finish", attempt="123-2", ok=False)
        self.run_phase("finish", BREAK_HEALTH="yes", ok=False)
        (self.state / "pending").touch()
        self.run_phase("finish", ok=False)
        (self.state / "pending").unlink()
        for name, value in (
            ("head", OTHER), ("prepared", f"{OTHER} {DIGEST}"), ("activated", f"{NEW} {DIGEST}"),
            ("blog_previews", OLD_ID), ("previous", f"{OTHER} {PREVIOUS_TAG}"),
            ("care-candidate", f"{NEW} {DIGEST} 123-2 {CANDIDATE}"),
            ("care-candidate", f"{NEW} {DIGEST} 123-1 {PREVIOUS_TAG}"),
            ("care-candidate", f"{NEW} {DIGEST} 123-1 blog-local/rollback:" + "b" * 64),
            ("care-candidate", f"{NEW} {DIGEST} 123-1 {CANDIDATE} extra"),
        ):
            with self.subTest(name=name, value=value):
                path = self.state / name
                original = path.read_text()
                path.write_text(value + "\n")
                self.run_phase("finish", ok=False)
                path.write_text(original)
        self.assertFalse((self.state / "calls").exists())

    def test_manual_rollback_never_runs_maintenance(self):
        (self.state / "previous").write_text(f"{OTHER} {CANDIDATE}\n")
        self.run_phase("activate")
        self.run_phase("admin")
        self.assertEqual((self.state / "head").read_text().strip(), OLD)
        self.assertFalse((self.state / "care-candidate").exists())
        self.assertFalse((self.state / "calls").exists())

    def test_secondary_failure_survives_and_repeated_abort_is_idempotent(self):
        self.run_phase("activate", ok=False, BREAK_SWITCH="fail", BREAK_RESTORE="yes")
        self.assertTrue((self.state / "pending").exists())
        self.assertEqual((self.state / "blog_app").read_text().strip(), NEW_ID)
        self.run_phase("abort", ok=False, attempt="123-2")
        self.run_phase("abort", ok=False, ALLOW_PHASE="media")
        self.assertTrue((self.state / "pending").exists())
        self.run_phase("abort")
        self.run_phase("abort")
        self.assertEqual((self.state / "head").read_text().strip(), OLD)
        self.assertFalse((self.state / "pending").exists())

    def test_new_prepare_recovers_a_crashed_switch_including_a_missing_service(self):
        self.run_phase("activate", ok=False, BREAK_SWITCH="crash")
        (self.state / "blog_previews").unlink()
        self.run_phase("prepare", attempt="124-1", sha=OTHER)
        self.assertEqual((self.state / "head").read_text().strip(), OLD)
        self.assertEqual((self.state / "blog_previews").read_text().strip(), OLD_ID)
        self.assertFalse((self.state / "pending").exists())

    def test_recovery_refuses_unknown_image_or_checkout(self):
        self.run_phase("activate", ok=False, BREAK_SWITCH="crash")
        (self.state / "blog_maintenance").write_text("sha256:" + "d"*64)
        self.run_phase("abort", ok=False)
        self.run_phase("prepare", attempt="124-1", ok=False)
        self.assertTrue((self.state / "pending").exists())
        (self.state / "blog_maintenance").write_text(OLD_ID)
        (self.state / "head").write_text(OTHER)
        self.run_phase("admin", ok=False)
        self.assertTrue((self.state / "pending").exists())
        (self.state / "head").write_text(NEW)
        self.run_phase("admin")
        self.assertFalse((self.state / "pending").exists())

    def test_next_prepare_recovers_previous_failed_global_run(self):
        self.run_phase("activate")
        self.run_phase("prepare", attempt="124-1", sha=OTHER, OUTCOME="recover")
        self.assertEqual((self.state / "head").read_text().strip(), OLD)
        self.assertFalse((self.state / "care-candidate").exists())
        self.assertFalse((self.state / "calls").exists())

    def test_next_run_and_full_rerun_keep_a_successfully_verified_image(self):
        self.run_phase("activate")
        self.run_phase("prepare", attempt="123-2", OUTCOME="unknown", ok=False)
        self.assertTrue((self.state / "activated").exists())
        self.run_phase("prepare", attempt="123-2")
        self.run_phase("activate", attempt="123-2")
        self.run_phase("prepare", attempt="124-1", sha=OTHER)
        self.assertEqual((self.state / "blog_app").read_text().strip(), NEW_ID)
        self.assertEqual((self.state / "prepared").read_text().strip(), f"{OTHER} {DIGEST}")

    def test_failed_abort_after_complete_activation_can_resume(self):
        self.run_phase("activate")
        self.run_phase("abort", ok=False, BREAK_RESTORE="yes")
        self.assertTrue((self.state / "pending").exists())
        self.run_phase("prepare", attempt="124-1", sha=OTHER)
        self.assertEqual((self.state / "head").read_text().strip(), OLD)
        self.assertFalse((self.state / "pending").exists())

    def test_gateway_and_host_reject_administrative_and_wrong_role_operations(self):
        for command in ("rollback", f"finish {NEW} {DIGEST} {CANDIDATE}"):
            result = subprocess.run(["bash", str(OPS / "release-ssh.sh")],
                                    env={"SSH_ORIGINAL_COMMAND": command},
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 2)
        self.run_phase("migrate", ok=False)
        self.assertFalse((self.state / "pending").exists())

    def test_prepare_keeps_a_completed_record_if_the_live_image_changed(self):
        self.run_phase("activate")
        (self.state / "blog_maintenance").write_text("sha256:" + "d"*64)
        self.run_phase("prepare", attempt="124-1", sha=OTHER, ok=False)
        self.assertTrue((self.state / "activated").exists())
        self.assertEqual((self.state / "prepared").read_text().strip(), f"{NEW} {DIGEST}")
