# Vhin

A local analytical workspace for exploring structured data, business knowledge, and documents through conversation, with inspectable query results and source evidence.

![Vhin architecture](assets/deployment.svg)

## Prerequisites

- Linux / Docker Desktop for Linux on an x86-64 machine.
- Docker Engine (running), Docker Compose v2, Git.
- Recommended: 16 GB RAM, 30 GB free disk and at least 4 CPU cores.
- Internet access for the initial build (base images, packages and model weights).
  No API key or paid model is required.

Check Docker before starting:

```sh
docker version
docker compose version
docker context show
docker pull docker/dockerfile:1
```

## Setup and run

```sh
git clone https://github.com/stephen-mt/CS232-Vhin.git
cd CS232-Vhin

docker compose --progress plain build
docker compose up -d
docker compose ps -a
```

The first build compiles native services, installs dependencies and downloads
the local model. It can take a while; subsequent builds reuse cached layers.

Follow startup progress in another terminal:

```sh
docker compose logs -f app model
```

Wait for both containers to be healthy. Open **http://localhost:8000**.
To check service and inference readiness:

```sh
curl -fsS http://localhost:8000/api/health
```

The initial catalog includes synthetic retail data and published knowledge.
Create an analysis using the Retail analyst profile. Ask a question, inspect
the real SQL result and sources, then ask a follow-up or request a chart.

## Validate the agent

After the app is healthy:

```sh
docker compose exec app .local/omnigent/.venv/bin/python scripts/smoke_agent_e2e.py
```

This checks actual ontology retrieval, SQL results, retained session context
and model-created charts. The default inference mode runs a real tool-call
preflight before enabling chat.

## Troubleshooting

**Docker credentials / GPG.** If image downloads fail with
`error getting credentials`, `waiting for lock`, or `No secret key`, the
problem is in the Docker CLI credential helper, before Vhin builds.
Check your Docker Desktop / GPG setup. As a temporary workaround for public
images, use an isolated Docker config without credentials; this does not
change your normal configuration or login. Copy the entire block below. The `bash -c` wrapper also works from the Fish shell:

```bash
bash -c 'set -e
original="${DOCKER_CONFIG:-$HOME/.docker}"
context="$(docker context show)"
temporary="$(mktemp -d)"
printf "%s\n" "{\"auths\":{\"https://index.docker.io/v1/\":{}}}" > "$temporary/config.json"

for dir in contexts cli-plugins; do
  if [ -d "$original/$dir" ]; then
    ln -s "$original/$dir" "$temporary/$dir"
  fi
done

export DOCKER_CONFIG="$temporary"
export DOCKER_CONTEXT="$context"
docker pull docker/dockerfile:1
docker compose --progress plain build
docker compose up -d'
```

If your Docker installation uses a custom plugin directory, ensure Compose and
Buildx are available in the temporary config. Do not log in or store secrets
there. The subshell exits back to your normal Docker configuration. Anonymous
pulls are subject to registry rate limits. If the problem persists, repair your
GPG/credential store rather than deleting credentials or Docker volumes.

**A service fails to start.** Check the service status and logs:

```sh
docker compose ps -a
docker compose logs --tail 100 app model
```

The application retains its catalog, runtime and preflight logs in
`/data/vhin`. See [deployment notes](docs/deployment.md) for details. If model
preflight fails, run the application without inference to use SQL, ontology,
document ingestion and manual charts:

```sh
VHIN_MODE=off docker compose up --build -d --no-deps app
```

## Stop, restart and update

```sh
docker compose down
# Start again from existing images and persistent volumes:
docker compose up -d

# Update the application:
git pull --ff-only
docker compose up --build -d
```

Data and conversations persist in Docker volumes. Do not use `down -v` unless
you intend to permanently reset the workspace. The interface binds to localhost;
this is a single-owner local deployment.
