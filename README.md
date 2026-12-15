# POS-SYS

Run the app locally with Docker Compose. For the architecture, CI/CD storyboard, staging, and AWS infrastructure details, see the [project delivery guide](docs/README.md).

## Run locally (Windows PowerShell)

Prerequisites: Docker Desktop and Git.

1. From the repository root, build and start the app, local PostgreSQL, Redis, and Nginx:

   ```powershell
   docker compose up --build -d
   ```

2. Apply database migrations:

   ```powershell
   docker compose exec backend /app/.venv/bin/python manage.py migrate --noinput
   ```

3. Create a local administrator:

   ```powershell
   docker compose exec backend /app/.venv/bin/python manage.py createsuperuser
   ```

4. Open <http://localhost:9000>. Follow logs with `docker compose logs -f backend`.

Stop the containers with `docker compose down`. This keeps the local database volume. Do not put production credentials in `.env`; Compose uses its own local database and Redis settings.
