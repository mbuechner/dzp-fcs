"""Exercise Digestwerk's publisher against real dzp-fcs images in an isolated Podman pod."""

import json
import os
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import HTTPError
from xml.etree import ElementTree

from delivery.audit import Inspector, smoke
from delivery.cluster import RolloutFailure
from delivery.publish import reconcile
from delivery.tools import Registry, run
from tests.registry_acceptance import REGISTRY, PodCluster, local_http
from tests.test_delivery import MemoryIssues


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "target" / "delivery-proof"
IMAGE = "ghcr.io/mbuechner/dzp-fcs/dzp-fcs"
PURL = "pkg:maven/tools.jackson.core/jackson-databind@"
READY = "/?operation=explain"


class TomcatPod(PodCluster):
    def wait_ready(self, value):
        assert self.running() == {value}
        for _ in range(60):
            try:
                with local_http("http://" + self.address + READY, timeout=2) as reply:
                    xml = ElementTree.parse(reply).getroot()
                    assert reply.status == 200 and xml.tag.endswith("}explainResponse")
                    assert xml.findtext("{*}version") == "2.0"
                    break
            except OSError:
                time.sleep(0.5)
        else:
            raise RolloutFailure(f"No SRU Explain for {value}")

        if value == self.bad_probe:
            # The signed image passes its own smoke test. Only the pod probe is misconfigured.
            try:
                with local_http("http://" + self.address + "/WEB-INF/", timeout=2):
                    raise AssertionError("Expected Tomcat to reject the wrong path")
            except HTTPError as exc:
                assert exc.code == 404
                raise RolloutFailure("GET /WEB-INF/ returned 404") from exc

    def snapshot(self):
        manifest, = self.running()
        self.wait_ready(manifest)
        obj = json.loads(run("podman", "inspect", self.container))[0]
        image_id = "sha256:" + obj["Image"].removeprefix("sha256:")
        assert image_id == self.registry.config_digest(manifest)
        return {"pod": self.pod, "manifest": manifest, "imageID": image_id, "explain": 200}


def exercise(registry, cluster, inputs):
    healthy = inputs["patch"]["image"]
    trial = inputs["initial"]["image"]
    legacy = inputs["legacy"]
    assert len({healthy, trial, legacy}) == 3
    source = Registry(IMAGE)
    signatures = Inspector(source, OUT, PURL, [], print)
    os.environ.update(GITHUB_REPOSITORY="mbuechner/dzp-fcs",
                      SIGNER_WORKFLOW="mbuechner/digestwerk/.github/workflows/delivery.yml@" + inputs["workflow"])
    for tag, value in [("healthy", healthy), ("trial", trial), ("legacy", legacy)]:
        origin = Registry("ghcr.io/mbuechner/dzp-fcs") if value == legacy else source
        run("regctl", "image", "copy", origin.ref(value), registry.image + ":" + tag)
        assert registry.lookup(tag) == value
    audit = Inspector(registry, OUT, PURL, [], print)
    # Exercise the actual deduplication logic without creating GitHub issues from a drill.
    issues = MemoryIssues()

    def approve(value):
        assert value in (healthy, trial)
        signatures.verify(value)
        ref = registry.ref(value)
        run("podman", "pull", "--tls-verify=false", ref)
        smoke("podman", ref, 8080, READY, uid=54321)

    def publish(value):
        audit.results.clear()
        return reconcile(value, registry, cluster, audit, approve, lambda: True)

    assert not publish(healthy)
    before = cluster.snapshot()
    attempts = []
    for attempt in range(3):
        problems = publish(legacy)
        assert problems and audit.results[legacy]
        issues.sync(problems, f"local/{attempt}")
        report = json.loads((OUT / (legacy[7:] + ".trivy.json")).read_bytes())
        attempts.append({"scanned": report["CreatedAt"], "blocked": len(audit.results[legacy]),
                         "rolling": registry.lookup("rolling")})
        assert attempts[-1]["rolling"] == healthy and cluster.running() == {healthy}
    assert issues.writes == ["POST"] and len({a["scanned"] for a in attempts}) == 3

    cluster.bad_probe = trial
    problems = publish(trial)
    assert "GET /WEB-INF/ returned 404" in problems
    assert registry.lookup("withdrawn-" + trial[7:]) == trial
    after = cluster.snapshot()
    assert before["pod"] != after["pod"] and before["imageID"] == after["imageID"]
    assert before["manifest"] == after["manifest"] == registry.lookup("rolling") == healthy
    assert publish(trial) and cluster.attempts == [healthy, trial, healthy]
    return {"before": before, "legacy": legacy, "attempts": attempts, "simulated_issue_writes": issues.writes,
            "failure": problems[0], "withdrawn": trial, "after": after,
            "rolling": registry.lookup("rolling"), "activations": cluster.attempts}


def main():
    if not __debug__:
        raise RuntimeError("Run acceptance checks with assertions enabled")
    inputs = json.loads((ROOT / "proof" / "releases.json").read_bytes())
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work, ExitStack() as cleanup:
        cid = run("podman", "run", "-d", "-p", "127.0.0.1::5000", REGISTRY)
        cleanup.callback(run, "podman", "rm", "-f", "-v", cid)
        host = run("podman", "port", cid, "5000/tcp").splitlines()[0]
        assert host.startswith("127.0.0.1:")
        os.environ.update(REGCTL_CONFIG=str(Path(work) / "regctl.json"),
                          NO_PROXY="127.0.0.1,localhost," + os.environ.get("NO_PROXY", ""))
        run("regctl", "registry", "set", host, "--tls", "disabled")
        registry = Registry(host + "/acceptance/dzp-fcs")
        cluster = TomcatPod(registry)
        cleanup.callback(cluster.stop)
        trace = exercise(registry, cluster, inputs)
        (OUT / "podman.json").write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(trace, indent=2))


if __name__ == "__main__":
    main()
