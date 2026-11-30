# Journal

A Django app to keep track of attendance, absences, holidays with Discord bot and Superset integration.

## Run Locally using Docker

### Clone the repository
Clone the GitHub repository to your local machine:
```
git clone https://github.com/sandbox-pokhara/journal.git
cd journal
```

### Setup the .env file
Copy `backend/sample.env` to `.env` in the repository root and fill it in. All containers (backend, Discord bot and the Postgres database) read this one file; `POSTGRES_HOST` is always set to the database container, so you can leave it as `localhost`.

### Build and run the containers
Run the following command to build and start the containers:
```
docker compose up --build -d
```
The app is then available at http://127.0.0.1:8010 (set `HOST_PORT` in `.env` to change it). The database runs in its own `postgres` container and its data is kept in the `postgres_data` Docker volume.

## Deploying to a VPS

Every push to `master` deploys automatically via `.github/workflows/deploy.yml`, which runs `scripts/deploy.sh`. The script copies the code to `~/journal/src` on the server and runs `docker compose up -d --build` there.

One-time setup:
1. On the VPS: install Docker, then create `~/journal/.env` (same format as above).
2. In the GitHub repo, add these Actions secrets:
   - `SSH_TARGET`: e.g. `ubuntu@1.2.3.4`
   - `SSH_PRIVATE_KEY`: a private key whose public key is in the server's `~/.ssh/authorized_keys`
   - `SSH_PORT`: the server's SSH port (optional, defaults to 22)
   - `SSH_KNOWN_HOSTS`: output of `ssh-keyscan -p <ssh-port> <server-ip>`
3. The app listens on `127.0.0.1:8010` on the server only; expose it through a reverse proxy (e.g. an nginx `proxy_pass http://127.0.0.1:8010;` site).

To deploy by hand from your machine: `task deploy SSH_TARGET=ubuntu@1.2.3.4` or `scripts/deploy.sh ubuntu@1.2.3.4`.

## Local Development

Dependencies are managed with [uv](https://docs.astral.sh/uv/):
```
uv sync                      # create .venv and install dependencies
uv run pre-commit install    # install git hooks
cd backend && uv run python manage.py runserver
```
Add or remove dependencies with `uv add <pkg>` / `uv remove <pkg>` (use `--dev` for dev-only tools).

## License

This project is licensed under the terms of the MIT license.
