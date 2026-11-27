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
Create a `.env` file inside the backend and discord_bot directories according to the provided `sample.env` file.

### Build and run the containers
Run the following command to build and start the containers:
```
docker-compose up --build -d
```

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
