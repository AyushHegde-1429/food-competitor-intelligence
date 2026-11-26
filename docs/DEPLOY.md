# Deployment notes

This example runs the API and scheduler on one Oracle Cloud Infrastructure
Always Free compute VM and stores SQLite on a persistent block volume mounted
into Docker. Free-tier eligibility, regional capacity, and current service
limits can change; confirm the provider's current terms before provisioning.
No deployment has been performed as part of this change.

## Prepare the VM

1. Provision an eligible Linux VM and a persistent block volume. Attach and
   format the volume, mount it at `/srv/cartly-data`, and configure the mount
   to survive reboots.
2. Install Docker Engine and the Docker Compose plugin using the provider's
   current Linux instructions.
3. Clone the repository and copy `.env.example` to `.env`.
4. Set `CARTLY_ADMIN_TOKEN` to a newly generated private random value. Set
   `CORS_ORIGINS` to the exact browser origin that hosts the frontend. Do not
   commit `.env`. `SCHEDULE_PLATFORMS` defaults to `Noon Food`; include
   `Talabat` in its comma-separated value only when you intend to enable
   Talabat collection.
5. Ensure the mounted volume is writable by the container's non-root user
   (UID 10001).
6. Start the API and scheduler with Docker Compose. Verify `GET /health` and
   `GET /health/collection`, then verify the API container's configured
   `CARTLY_DB_PATH` points inside `/data`.
7. Build the frontend with `VITE_API_BASE` set to the HTTPS API origin, and
   publish the resulting static assets on a static host. Configure that exact
   frontend origin in `CORS_ORIGINS`.

Put an HTTPS reverse proxy in front of the API and restrict the VM firewall to
the proxy and administration paths you need. Do not expose the database file
or the container volume over HTTP.

## Operational limits

- SQLite has one writer at a time. WAL and a busy timeout improve reader/writer
  coexistence but do not make SQLite a multi-writer database.
- Keep one scheduler instance. Do not autoscale the API or scheduler against
  the same SQLite file; this setup is a single-node deployment.
- The scheduler serializes targets and pauses a host after consecutive HTTP
  403/429 responses. It does not work around access blocks.
- `SCHEDULE_PLATFORMS` is a comma-separated platform allowlist for scheduled
  collection. The default is `Noon Food`; Talabat is opt-in.
- Browser-origin configuration is not authentication. All mutating API routes
  require the separately configured admin token; comparison requests remain
  read-only.
- Collection timestamps describe stored snapshots, not a live menu request.
