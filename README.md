# dzp-fcs

An SRU/CQL [Federated Content Search](https://www.clarin.eu/content/federated-content-search-clarin-fcs-technical-details) endpoint for the [German Newspaper Portal](https://www.deutsche-digitale-bibliothek.de/newspaper). Translates CQL into Solr searches and returns paginated FCS 2.0 records with highlighted text. Supports terms, phrases and basic `AND`/`OR` queries.

The [German Digital Library](https://www.deutsche-digitale-bibliothek.de/) provides the searchable newspaper corpus. FCS lets clients search it alongside resources from other providers.

**Stack:** Amazon Corretto 25 LTS · Maven · Servlet 4 / Tomcat 9 · CLARIN FCS · OkHttp · Jackson · Log4j JSON logs.

**Live:** [labs.deutsche-digitale-bibliothek.de/app/dzp-fcs](https://labs.deutsche-digitale-bibliothek.de/app/dzp-fcs)

## Examples

Direct searches against the public endpoint:

| Search | Example query |
|---|---|
| Term | [Berlin](https://labs.deutsche-digitale-bibliothek.de/app/dzp-fcs?operation=searchRetrieve&query=Berlin) |
| Phrase | ["Berlin ist schön"](https://labs.deutsche-digitale-bibliothek.de/app/dzp-fcs?operation=searchRetrieve&query=%22Berlin%20ist%20sch%C3%B6n%22) |
| Boolean AND | [Berlin AND Hamburg](https://labs.deutsche-digitale-bibliothek.de/app/dzp-fcs?operation=searchRetrieve&query=Berlin%20AND%20Hamburg) |

Example integrations from the original project documentation:

- [Text+ FCS Aggregator: "Berlin ist schön"](https://fcs.text-plus.org/?query=%22Berlin%20ist%20sch%C3%B6n%22).
- [Text+ website](https://text-plus.org/en/): Search → Federated Content Search (FCS).
- [SAW Leipzig demo](https://tppssi-demo.saw-leipzig.de/): content search.

## Run

From a [source checkout](docs/development.md#get-the-sources):

```bash
docker build --platform linux/amd64 -t dzp-fcs .
docker run --rm -p 8080:8080 dzp-fcs
```

The endpoint listens at `http://localhost:8080/`. GZIP is negotiated automatically.

```bash
curl --compressed 'http://localhost:8080/?operation=explain'
curl --compressed --get 'http://localhost:8080/' \
  --data-urlencode 'operation=searchRetrieve' \
  --data-urlencode 'query="Berlin ist schön"' \
  --data-urlencode 'maximumRecords=10'
```

Omit `version` for native SRU 2.0; use `version=1.2` for SRU 1.2. Responses use embedded XML records. Unsupported CQL features return SRU diagnostics.

## Build

Requires JDK 25 and Maven. CI and the container build use Amazon Corretto 25.

```bash
mvn -B package              # tests, target/dzp-fcs.war and target/dzp-fcs-sbom.json
mvn -B spotbugs:check       # static analysis after compilation
sh config/tests/docker-entrypoint-test.sh
```

The WAR uses `javax.servlet`; Tomcat 10/11 requires Jakarta migration. The Docker build supplies the Java/Maven toolchain. [Development notes](docs/development.md) cover packages, checks and protocol limitations.

## Container releases

[CI](.github/workflows/dzp-fcs.yml) tests one Tomcat service in the pinned Corretto builder. Run `renovate mbuechner/dzp-fcs` with a GitHub token. The [configuration](renovate.json) covers Docker, Maven (including CLARIN) and Actions. Merge digests and patches manually after `dzp-fcs / checks` and GitGuardian pass. [Corretto 27](https://github.com/mbuechner/dzp-fcs/pull/7) and [Tomcat 11](https://github.com/mbuechner/dzp-fcs/pull/8) need review.

[Digestwerk](https://github.com/mbuechner/digestwerk/tree/56b281c21174a277294ab227e365f2c596605792) builds published `dzp-fcs-<commit>` releases from `.` for `linux/amd64`. At 08:17 Europe/Berlin it rescans `candidate-<commit>`, including blocked candidates. Syft inventories Jackson and OS packages. Trivy blocks all CRITICAL and fixable HIGH findings. Only after an anonymous pull, SRU Explain on port 8080 and Cosign verification of image and SBOM does `verified` move. The old `latest` and `tagged` tags are frozen.

### Evidence from 16 December 2026

| Change | Result |
|---|---|
| [Renovate #6](https://github.com/mbuechner/dzp-fcs/pull/6) · Jackson 3.3.0 → 3.3.1 | [Release](https://github.com/mbuechner/dzp-fcs/releases/tag/dzp-fcs-6b6e6eb7a419066028f83b45346cc274998acfa2) · [signed image](https://github.com/mbuechner/dzp-fcs/actions/runs/49885094899) `sha256:881f01261240b599153855d1a16009dbc1c10354fc84c2c4f7ac47dae8532523`. The WAR and signed SBOM contained 3.3.1. CycloneDX inventoried 65 Maven and 144 RPM components. Trivy reported seven MEDIUM findings and no blockers. |
| [Renovate #5](https://github.com/mbuechner/dzp-fcs/pull/5) · Corretto 25 digest only | [Release](https://github.com/mbuechner/dzp-fcs/releases/tag/dzp-fcs-1138147854d871c14b913443a474bc08b17bd16f) · [one build](https://github.com/mbuechner/dzp-fcs/actions/runs/49887034042) · [rescan without a build](https://github.com/mbuechner/dzp-fcs/actions/runs/49887798826). Both checked `sha256:233d0e87d9c4f38de33ad8aa14d424d3f2b10e703a3823e210ec242b572894d4`. |
| [Isolated Podman drill](proof/podman.json) | Three scans of the legacy image returned 45 fixable HIGH findings each. One POST to an in-memory issue tracker, unchanged local `rolling`. A wrong probe (404) triggered rollback to `881f0126…`. A new pod returned HTTP 200 with the original `imageID` (`sha256:6a0fe1e4ea0fb0a56cef470d70fdc4a21da4bfa2dcf8f47e2ee17307d145bc35`). The next attempt skipped the withdrawn image. |

[Full digests, scan times and artifact hashes](proof/releases.json) · Repeat with Bash, gh, jq and Cosign 3. The local drill requires Python 3.10+, Podman, regctl and Trivy. New advisories can change the result.

```bash
mkdir -p target
pin=$(jq -r .workflow proof/releases.json)
digest=$(jq -r .patch.image proof/releases.json)
image=ghcr.io/mbuechner/dzp-fcs/dzp-fcs@$digest
identity=(--certificate-identity "https://github.com/mbuechner/digestwerk/.github/workflows/delivery.yml@$pin"
          --certificate-oidc-issuer https://token.actions.githubusercontent.com
          --certificate-github-workflow-repository mbuechner/dzp-fcs)
cosign verify "${identity[@]}" "$image"
cosign verify-attestation "${identity[@]}" --type cyclonedx "$image" > target/attestations.json
gh workflow run dzp-fcs.yml --ref main  # add -f digest="$digest" for a historical audit only
git clone https://github.com/mbuechner/digestwerk.git target/digestwerk
git -C target/digestwerk checkout --detach "$pin"
PYTHONPATH=target/digestwerk python3 proof/rollback.py
```

**OpenShift requires an approved test namespace.** Keep `DIGESTWERK_REGISTRY_ONLY` unset or true. Before enabling rollout, configure the scoped `DZP_FCS_OPENSHIFT_KUBECONFIG` and writable ephemeral mounts for Tomcat's `webapps`, `work`, `temp` and `logs`. Verify ImageStream import, deployment trigger, Ready status and restored Pod `imageID` in the approved namespace.

## Configure

Pass environment variables with `docker run -e`, `--env-file`, or OpenShift `env`. Java environment variables override defaults in [`src/main/resources/.env`](src/main/resources/.env). **Container path, public URL and compression settings must be process environment variables**; the bundled Java `.env` does not configure Tomcat.

| Setting | Default / purpose |
|---|---|
| `DZP_FCS_CONTEXT_PATH` | `/` — actual Tomcat application path |
| `DZP_FCS_PUBLIC_PATH` | Context path — path advertised by Explain |
| `DZP_FCS_PUBLIC_HOST` | `localhost` — public hostname only |
| `DZP_FCS_PUBLIC_TRANSPORT` | `http` — public URL scheme |
| `DZP_FCS_PUBLIC_PORT` | `8080` — public port |
| `DZP_FCS_SOLR_ENDPOINT` | [DDB newspaper-issues Solr endpoint](https://api.deutsche-digitale-bibliothek.de/2/search/index/newspaper-issues/select) |
| `DZP_FCS_CLIENT_ID` | `dzp-fcs` — backend `User-Agent` product name |
| `DZP_FCS_CONTACT_EMAIL`, `DZP_FCS_CONTACT_URL` | Maintainer contact in `User-Agent`; [defaults](docs/configuration.md#environment-variables) |
| `DZP_FCS_BACKEND_*` | Connect/read/budget **10/50/50 s**, **3** attempts, **16** concurrent calls, backoff **1000–10000 ms** |
| `DZP_FCS_HTTP_COMPRESSION` | `on` — negotiated GZIP; `off` if the ingress handles compression |
| `DZP_FCS_LOG_EXCLUDED_USER_AGENT_PREFIXES` | `kube-probe/` — omit routine request summaries for matching User-Agents; [details](docs/logging.md#request-log-exceptions) |

All 20 variable names, exact defaults, retry rules and optional compression settings are in the [configuration reference](docs/configuration.md). The backend budget includes queueing, calls and retries; leave time for the response before the proxy deadline. Logs go to stdout as JSON Lines and include search text and request IDs.

For production, save this as `production.env`:

```dotenv
DZP_FCS_CONTEXT_PATH=/app/dzp-fcs
DZP_FCS_PUBLIC_HOST=labs.deutsche-digitale-bibliothek.de
DZP_FCS_PUBLIC_TRANSPORT=https
DZP_FCS_PUBLIC_PORT=443
```

```bash
docker run --rm -p 8080:8080 --env-file production.env dzp-fcs
```

This serves `/app/dzp-fcs` and publishes that path in Explain. If the proxy **strips the prefix**, use `DZP_FCS_CONTEXT_PATH=/` plus `DZP_FCS_PUBLIC_PATH=/app/dzp-fcs`. Context paths are selected at container startup; use a fresh container when changing them.

## Details

- [Configuration](docs/configuration.md): environment variables, paths, GZIP, timeouts, retries and servlet settings.
- [Development](docs/development.md): package map, tests, SRU/FCS behavior, known limitations and Solr tuning.
- [Upstream issue drafts](docs/upstream-issues.md): versioned reproductions and specification discrepancies.
- [Logging](docs/logging.md): events, timings and usage statistics.
- [Container registry](https://github.com/mbuechner/dzp-fcs/pkgs/container/dzp-fcs%2Fdzp-fcs) · [License](LICENSE)
