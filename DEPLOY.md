# Release checklist

The repository includes a multi-stage Dockerfile and a Render blueprint. The web UI, API and MCP share one origin. There is no public URL configured in this checkout.

## Local release rehearsal

Run `docker compose up --build` from the repository root with Docker Compose. The local PostgreSQL service uses development credentials and a named volume. Open http://localhost:8000. The equivalent native build is in [README.md](README.md).

## Public service

1. Push the reviewed files, including the Dockerfile, .dockerignore, render.yaml and frontend lockfile, to the public repository. Keep .env and database files outside version control.
2. In an authorized Render account, create a Blueprint from that repository or create a Docker web service at the repository root. Choose capacity that will stay available through 31 January. Review any hosting charges before accepting them.
3. Supply DATABASE_URL through the host's secret settings. Use a persistent PostgreSQL database with TLS and permission to create tables. Keep LLM_PROVIDER=deterministic for the evaluated configuration. The image includes the data and UI. Leave DATASET_DIR and VITE_API_BASE unset. The server takes PORT from the environment.
4. Wait for /health to report 120 restaurants. Open the public root in a private browser, create an instant sandbox profile and test the example, refusal, new preview, confirmation and status updates.
5. With the Python dependencies installed, run `python backend/tests/test_remote.py https://YOUR-HOST`. This creates a fresh evaluation user, makes a simulated order through all eight MCP tools and cancels it. Check again after a restart. Use the same HTTPS origin for the submission link and append /mcp for the MCP client.
6. Verify the GitHub creation timestamp against the unlock date, inspect the public branch for secrets, add the live URL to the README and confirm availability through the challenge window. Keep the submitted links stable.

The hosting configuration is a template. Local HTTP tests do not certify the hosted proxy, database, uptime or cold-start behavior.
