# Docker runtime recovery

Use this procedure when Docker Desktop processes exist but the Linux engine API does not answer. It is an operator action because restarting Docker Desktop can stop running containers.

## Confirm the failure

From the repository root, run the following commands with a bounded wait of eight seconds each.

```powershell
docker context ls
docker --context desktop-linux version --format "{{.Server.Version}}|{{.Server.Os}}"
docker --context desktop-linux ps --format "{{.ID}}"
```

Record the result in `docs/evidence/docker-runtime-probe-<date>.json`. A running Docker Desktop process or WSL distribution does not count as a healthy engine.

## Recovery

1. Confirm that no user workload or unrelated container needs to remain running.
2. Run `docker desktop restart` and wait up to 60 seconds.
3. Re-run `docker --context desktop-linux version` and `docker --context desktop-linux ps`.
4. If the API still does not answer, stop and escalate with Docker Desktop logs. Do not run `wsl --shutdown`, remove data, or reset Docker without explicit approval.

## Release evidence

Only after the API responds, run the Docker-dependent database lifecycle, cross-package integration and capacity checks. Preserve failed and passing logs. A successful process start alone cannot change `operations.docker_integration` from `blocked`.
