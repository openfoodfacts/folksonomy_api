# Folksonomy API Installation Guide

## Requirements

- PostgreSQL 13 or newer
- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/) (for dependency management)

## Setup on Debian 12 (Recommended Method)

```bash
# Start with a fresh Debian 12 install, logged as root
apt install git sudo postgresql python3-pip curl -y

# Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Add uv to the PATH (Optional)
echo 'export PATH="/root/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc

# Create a user for the application (optional but recommended)
adduser folksonomy
usermod -aG sudo folksonomy
su folksonomy
cd ~

# Clone repo
git clone https://github.com/openfoodfacts/folksonomy_api.git
cd folksonomy_api

# Install dependencies using uv
uv sync

# Set up PostgreSQL database
sudo -i -u postgres createuser $USER
sudo -i -u postgres createdb folksonomy -O $USER
sudo -u postgres psql -c "ALTER USER your_username WITH PASSWORD 'your_password';" # optional, it creates a password

# Initialize the database using yoyo-migrations (inside the uv environment)
uv run yoyo apply --database postgresql:///folksonomy

# Create local settings file
cp local_settings_example.py local_settings.py
# Edit local_settings.py to fit your environment if needed

# Run the application
uv run uvicorn folksonomy.api:app --reload --host <your-ip-address>
```

## Alternative Setup Methods

### Using uv with an existing repository

```bash
# Clone repo
git clone https://github.com/openfoodfacts/folksonomy_api.git
cd folksonomy_api

# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync

# Activate the virtual environment
source .venv/bin/activate
```

### Moving a systemd host from Poetry to uv

`confs/systemd/folksonomy.service` starts the API with `/home/folksonomy/.local/bin/uv`. A host set up with Poetry does not have uv there, so install it for the `folksonomy` user before you copy the new unit. Otherwise the service will not start again. Update the checkout before you sync and copy. The unit you copy and `uv.lock` both come from it, and an old checkout still has the Poetry unit. The pulled code can also bring new database migrations. Apply them before the restart, and stop if the migration fails.

```bash
# As the folksonomy user, for example after sudo -iu folksonomy
curl -LsSf https://astral.sh/uv/install.sh | sh
cd ~/folksonomy_api
git pull
~/.local/bin/uv sync
# Read the note below first if you use a port other than 5432 or a password with special characters
~/.local/bin/uv run python ./db-migration.py
# If the migration failed, stop here and fix it before you restart

# Then, as root, install the new unit and restart the service
cp /home/folksonomy/folksonomy_api/confs/systemd/folksonomy.service /etc/systemd/system/
systemctl daemon-reload
systemctl restart folksonomy
```

`db-migration.py` does not read `POSTGRES_PORT`. It uses the default port 5432 even when the API uses another one, and can migrate the wrong database without an error. It can also fail or send the wrong password when the password contains characters such as `#`, `/`, `?` or `%`. In either case, run this command instead of `db-migration.py`, with the user, host, port and database the API uses. It asks for the password, so you can type it as it is.

```bash
~/.local/bin/uv run yoyo apply --batch --prompt-password --database postgresql://<user>@<host>:<port>/<database>
```

### PostgreSQL Setup Options

#### Option 1: Manual PostgreSQL Setup
If you install PostgreSQL yourself, here is how to set it up:

```bash
# Create dbuser if needed
sudo -u postgres createuser $USER

# Create PostgreSQL database if needed
sudo -u postgres createdb folksonomy -O $USER
psql folksonomy < db/db_setup.sql
```

#### Option 2: Docker PostgreSQL Setup
You can use the `./start_postgres.sh` which launches a ready-to-use Postgres Docker container. You don't have to install Postgres but you need to have Docker installed. Here are some tips to use it:

```bash
# Launch Postgres Docker container
./start_postgres.sh # Have a look at the log messages

# You can also launch it in the background
./start_postgres.sh & # but log messages are not displayed anymore

# If you have launched the container in the background, stop the container like this:
docker stop fe_postgres

# If you want to use psql inside the Docker container:
docker exec -ti -u postgres fe_postgres psql -U folksonomy folksonomy

# Docker images take up space on the disk (hundreds of MBs). If you want to remove them at the end:
# List docker images
docker image -a

# Remove a docker image by its id
docker rmi ef6f102be0da
```

### Database Migration

Using uv with yoyo-migrations:

```bash
uv run yoyo apply --database postgresql:///folksonomy
```

Alternatively, you can use the original migration script:

```bash
# At the end, launch database migration tool; it will initialize the db and/or update the database if there are migrations to apply
# You can run it on a regular basis to apply new migrations
uv run python ./db-migration.py
```

## Run locally

```bash
uv run uvicorn folksonomy.api:app --reload
```

or use `--host` if you want to make it available on your local network:

```bash
uv run uvicorn folksonomy.api:app --reload --host <your-ip-address>
```

## Run with a local instance of Product Opener

To deal with CORS and/or `401 Unauthorized` issues when running in a dev environment you have to deal with two things:

* Both Folksonomy Engine server and Product Opener server have to run on the same domain (openfoodfacts.localhost by default for Product Opener)
* To allow authentication with the Product Opener cookie, you must tell Folksonomy Engine to use the local Product Opener instance as the authentication server

To do so you can:
* Edit the `local_settings.py` (copying from `local_settings_example.py`) and set `AUTH_SERVER` to your local Product Opener instance

This then should work:

```bash
uv run uvicorn folksonomy.api:app --host 127.0.0.1 --reload --port 8888
```

You can then access the API at http://api.folksonomy.openfoodfacts.localhost:8888/docs

## Authentication and Adding Data to the Database

### Prerequisites

- A local PostgreSQL database must be running.
- Your local server must be running; try http://127.0.0.1:8000 in your browser.
- You must have an account at https://world.openfoodfacts.org and your login credentials.

### Steps to Authenticate

- Open http://127.0.0.1:8000/docs.
- Click on the "Authorize" button in the API documentation interface.
- Log in with your credentials.
- Once authenticated, you can start making API requests to add data from the interface.
