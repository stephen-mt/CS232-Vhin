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

Wait for both containers to be healthy. The app runs a real model/MCP
preflight before starting the HTTP server, which may take several minutes on CPU.
`docker compose ps` should show `127.0.0.1:8000->8000/tcp` for the app.
Open **http://localhost:8000**. To check service and inference readiness:

```sh
curl -fsS http://localhost:8000/api/health
```

The initial catalog includes synthetic retail data and published knowledge.
Create an analysis using the Retail analyst profile. Ask a question, inspect
the real SQL result and sources, then ask a follow-up or request a chart.

## Optional: NVIDIA GPU

The default stack uses CPU inference. On Linux with an NVIDIA GPU, install the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
and verify that Docker can see the device (not just the host driver):

```sh
docker run --rm --gpus all ubuntu:24.04 nvidia-smi
```

After the initial CPU build finishes, select the CUDA 12.8 variant:

```sh
docker compose -f compose.yaml -f compose.gpu.yaml up --build -d --force-recreate
docker compose -f compose.yaml -f compose.gpu.yaml logs -f model
```

The optional override keeps the same model, 16K context, private endpoint and
volumes; it reuses the cached CPU model image layers and adds the pinned
CUDA binary and runtime libraries. Its default starting point for a 4 GB GPU
is **24 GPU layers with KV cache in system RAM**. Verify device usage and
offloaded layers in the logs; GPU memory and inference speed depend on the host.

If the model reports out-of-memory, reduce the requested number of layers:

```sh
env VHIN_GPU_LAYERS=16 docker compose -f compose.yaml -f compose.gpu.yaml up -d --force-recreate
```

To return to the CPU configuration, run `docker compose up --build -d --force-recreate`
without the override. Do not use `down -v`. No GPU is required for the CPU mode.
Avoid changing modes while an analysis is running.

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
env VHIN_MODE=off docker compose up --build -d --no-deps app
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
