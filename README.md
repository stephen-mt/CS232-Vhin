# Vhin

Process multimodal documents, retrieve source evidence and turn extracted fields into queryable data. The ontology branch adds versioned modeled Pages, learned snippets, authority-aware context retrieval and local MCP integration.

![Architecture](assets/architecture.svg)

## Quick start

Requires Docker Engine and Compose v2.

```sh
git clone https://github.com/stephen-mt/CS232-Vhin.git
cd CS232-Vhin
cp .env.example .env
docker compose up -d --build
```

Open [localhost:8000](http://127.0.0.1:8000). Configure optional models in `.env`.

## Documentation

[Architecture](docs/architecture.md) · [Setup & usage](docs/deployment.md) · [Evaluation](docs/evaluation.md)
