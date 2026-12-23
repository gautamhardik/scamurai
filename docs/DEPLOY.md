# Running Scamurai for other people

One server, one process, one SQLite file. That suits a team or a pilot. It can't be spread over several servers: the
queue, rate limits and database are local to the process.

## Start

You need a server with Docker, a domain pointing at it, and ports 80 and 443 open.

```bash
cp .env.example .env          # add the API keys and SCAMURAI_DOMAIN=scamurai.example.org
docker compose build
docker compose run --rm app token create "Asha"      # shown once; one token per person
docker compose up -d
```

The server refuses to start until at least one token exists whenever other people can reach it: a public address
(`SCAMURAI_HOST`) or a public name in `SCAMURAI_ALLOWED_HOSTS`, including behind a proxy on the same machine. The only
exception is replay (demo) mode bound to this machine. A shared `SCAMURAI_ACCESS_TOKEN` must be at least 16 characters.

| Task | Command |
|---|---|
| Add someone, with their own daily limit | `docker compose run --rm app token create "Bilal" --daily 50` |
| List or remove people | `… app token list` · `… app token revoke ID` |
| See which verdicts readers disagreed with | `… app feedback` |
| Update or restart | `docker compose up -d --build`. Running checks get up to 3 minutes to finish. |
| Back up (safe while running) | `docker compose exec app scamurai backup /data/backup-$(date +%F).sqlite3`, then copy it off the server |
| Restore | See [Restoring a backup](#restoring-a-backup) |

## Restoring a backup

The database has two side files, `scamurai.sqlite3-wal` and `scamurai.sqlite3-shm`. Remove them before copying a
backup into place: a leftover `-wal` file would be replayed over the backup and undo the restore.

```bash
docker compose stop app
# only if the backup is no longer on the server's volume:
docker compose cp backup-2026-01-31.sqlite3 app:/data/backup-2026-01-31.sqlite3
docker compose run --rm --entrypoint sh app -c \
  'rm -f /data/scamurai.sqlite3-wal /data/scamurai.sqlite3-shm && cp /data/backup-2026-01-31.sqlite3 /data/scamurai.sqlite3'
docker compose start app
```

A restore also brings back the tokens as they were then: revoke again any you revoked after the backup was taken.

## Capacity

| Limit | Setting | Default |
|---|---|---|
| AI readings a day, everyone together | `SCAMURAI_LLM_DAILY_LIMIT` | 48 (OpenRouter's free allowance is 50) |
| Searches a day, everyone together | `SCAMURAI_DAILY_SEARCH_CAP` | 80 (SerpApi's free plan is 250 a *month*) |
| Checks a day per person | `SCAMURAI_CHECKS_PER_USER_PER_DAY` | 30 |
| Checks at once / waiting | `SCAMURAI_MAX_CONCURRENT_INVESTIGATIONS` / `SCAMURAI_MAX_QUEUED_INVESTIGATIONS` | 2 / 20 |

On the free plans, expect roughly 30 to 125 full checks a month. For real use, move to paid plans and raise these.
Then also set `SCAMURAI_VISION_MODELS` and `SCAMURAI_TEXT_MODELS` (JSON lists) to paid models and turn on
`SCAMURAI_LLM_PRIVATE=true`, which only uses providers that keep nothing and don't train on requests.

## Watching it

- `GET /healthz` needs no token and says only whether the process and its database work.
- `GET /metrics` (Prometheus format, needs a token as `Authorization: Bearer …`) counts checks by verdict, errors,
  searches, AI readings, refusals, votes and queue length. Worth an alert: `scamurai_check_errors_total` rising,
  `scamurai_ai_reads_total{result!="ok"}` rising, `scamurai_queued` staying above 0.
- Logs are JSON on stderr and contain no message text, numbers or report IDs in full.

## Behind a different proxy

Set `SCAMURAI_ALLOWED_HOSTS` to the public name and `SCAMURAI_TRUSTED_PROXIES` to the proxy's address or network.
Without the second, every visitor shares one rate limit
(and ten wrong tokens from anyone block sign-in attempts for everyone for ten minutes). Never set it to a range you don't control: anyone in it can
pretend to be any visitor. The proxy must pass the `Host` header through and must not buffer responses.

## An open demo without sign-in

`SCAMURAI_PUBLIC_DEMO=true` with `SCAMURAI_MODE=replay` lets anyone use the recorded examples. It needs no keys, searches nothing,
saves nothing, and the page tells visitors that their own messages only get a basic check. It refuses to start in live mode.

```
SCAMURAI_MODE=replay
SCAMURAI_PUBLIC_DEMO=true
SCAMURAI_ALLOWED_HOSTS=<the public host name>
SCAMURAI_OPERATOR=<your name>
```

- **Docker platforms:** the app listens on the platform's `PORT`. Give it at least 512 MB.
- **Vercel:** it finds the app in `asgi.py`. Also set `SCAMURAI_DATA_DIR=/tmp/scamurai` and
  `SCAMURAI_CLIENT_IP_HEADER=x-vercel-forwarded-for`. Don't run live mode there: it has no permanent disk, so access tokens and
  daily limits would be forgotten.

## Before opening it to the public

- `/privacy` describes what the software does. Set `SCAMURAI_OPERATOR` and `SCAMURAI_OPERATOR_CONTACT` so it says who you are, and have it checked against the
  data-protection law that applies to you (in India, the DPDP Act).
- Run `uv run python scripts/evaluate.py --live --messages FILE` on messages the rules were not tuned on, labelled by
  someone else. The included set of 30 was used while fixing bugs, so it can't tell you how accurate Scamurai is.
