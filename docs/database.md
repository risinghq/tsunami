# Database

The web app keeps every table in the Cloudflare D1 database `tsunami`, and the
large files in the R2 bucket beside it. `apps/web/src/lib/server/db/schema.ts`
declares the tables and `apps/web/drizzle` holds their migrations
([Web readme](../apps/web/readme.md#database)).

| Table                                        | Holds                                                                    |
| -------------------------------------------- | ------------------------------------------------------------------------ |
| `user`, `session`, `account`, `verification` | Better Auth's accounts and sessions                                      |
| `reset_mail`                                 | Recovery mails sent per address, for the rate limit                      |
| `simulation`                                 | Every run: its input, state, results and small outputs                   |
| `job`                                        | Each run's wave and flood [jobs](jobs.md): state, lease and progress     |
| `job_event`                                  | Every change of each job, its [history](jobs.md#history)                 |
| `release`                                    | The worker revisions built from `master`                                 |
| `worker`, `enrollment`                       | Enrolled simulation workers and unspent enrollment codes, both as hashes |
| `forecast`                                   | Each [forecast](forecasts.md)'s summary                                  |
| `quake`                                      | Each [quake map](quakes.md#storage)'s summary                            |

A `worker` row names the user who lent it and when an admin approved it. An
`enrollment` row names the user who created the code and whether the worker it
enrolls starts approved ([Jobs](jobs.md#enroll)).

The `simulation` row is the run's queue entry too. [Jobs](jobs.md) describes its
states, the lease columns and who may write them.

D1 takes at most 100 bound parameters per query and has no `BEGIN`. A write that
must be atomic goes through `db.batch()`, never Drizzle's `transaction()`.
