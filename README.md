# Open Access Academic Resource Repository

## Project

This project aims to make academic resources easier to discover. It provides a platform to organize and explore databases, journals, and other research sources, with intelligent guidance to help researchers find resources relevant to their needs.

## Architecture

### Frontend

A Next.js application that provides the user interface and connects researchers with the catalog and its discovery features.

### Backend

A Django REST API that manages the catalog, research resources, and harvesting operations.

### Worker

A Celery worker that processes resource harvesting tasks outside the API request cycle.

### Optional CPU agent

The root [docker-compose.yml](docker-compose.yml) also defines the private
FastAPI agent and llama.cpp CPU inference. Both images use targets of the single
[Agent/Dockerfile](Agent/Dockerfile). Only one model is loaded at a time.
Create `Agent/.env` from [Agent/.env.example](Agent/.env.example), then run:

```bash
# General services, without local inference:
docker compose up -d
# Agent only (also starts its llama.cpp dependency):
docker compose --env-file Agent/.env --profile local-agent up -d --build agent-api
# General services plus the local agent:
docker compose --env-file Agent/.env --profile local-agent up -d --build
# Agent unit tests, without model loading:
docker compose --env-file Agent/.env --profile test run --build --rm --no-deps agent-tests
```

Set `AGENT_URL=http://biblioteca-agent:8000` in the Backend environment and match
its `AGENT_SERVICE_API_KEY` to the agent's `AGENT_API_KEY`. The agent's model
cache and state volumes persist across restarts. See [Agent/README.md](Agent/README.md).

### Message broker

RabbitMQ delivers tasks from the API to the worker. Its data is kept in a persistent Docker volume.

### Scheduler

A single Celery Beat service schedules HTTP dispatch tasks in UTC. The tasks use
the existing RabbitMQ broker and Celery worker to call the backend endpoints;
the backend then queues long-running harvest and link-check work. Configure
`SCHEDULER_API_TOKEN` as a random deployment secret shared by the backend and
Celery worker, and `SCHEDULER_API_URL` as the backend URL. Running
`python manage.py migrate` creates the internal Scheduler account automatically
with only `platforms.platforms.check_link` and `harvesting.schedules.run_due`
permissions. No user ID is required in the environment. The Scheduler and system
accounts cannot log in, recover passwords, or be listed or changed through the
account management API. Do not run multiple Beat instances. Link-check endpoints return an
existing unfinished run for duplicate/idempotent requests, and a database
constraint prevents overlapping runs of the same mode.

## Design decisions

The frontend and backend run as separate services so each can evolve and scale independently. Harvesting runs asynchronously through Celery and RabbitMQ to keep long running work from delaying user requests. The scheduler calls the backend API instead of duplicating its business logic. The database is configured through environment variables and can run outside the Docker Compose stack, allowing the application and database to be managed independently.
