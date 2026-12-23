# Vhin

A local analytical workspace for exploring structured data, business knowledge, and documents through conversation, with inspectable query results and source evidence.

![Vhin architecture](assets/deployment.svg)

## Setup

Requirements: Docker Engine and Docker Compose v2 on an x86-64 machine. A Linux host with at least 16 GB RAM and 30 GB free disk space is recommended for the initial build and local CPU inference.

```sh
git clone https://github.com/stephen-mt/CS232-Vhin.git
cd CS232-Vhin
```

## Run

```sh
docker compose up --build -d
docker compose ps
```

Open **http://localhost:8000** once the application is healthy. The first build downloads the dependencies and model weights. No cloud API key is required.

To inspect startup logs:

```sh
docker compose logs -f app model
```

Inference is enabled only after the runtime completes a real tool-call preflight. If the host does not support the runtime, start the analytical workspace without inference:

```sh
VHIN_MODE=off docker compose up --build -d --no-deps app
```

## Stop

```sh
docker compose down
```

Data and conversations persist in Docker volumes. The web interface is exposed only on localhost. This is a single-owner local deployment.
