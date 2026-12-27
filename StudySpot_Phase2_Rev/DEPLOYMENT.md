# StudySpot pilot deployment (Render Free + Postgres Free)

**Purpose:** short-lived, voluntary university research pilot. The configuration uses **free** resources only. Do not treat this as a permanent production deployment.

## Architecture

- The **FastAPI** app on Render Free serves 60 researched venues, K-Means/nearest-neighbor discovery, and the feedback form over Render-managed HTTPS.
- The venues catalog is seeded from the GitHub JSON into *ephemeral* local SQLite. This catalog contains no student reviews; it can safely be reconstructed after a restart.
- All **student feedback** goes into a separate, **persistent Render Postgres Free** database using the private internal connection string supplied by Blueprint. Local development without this variable continues to use SQLite feedback.
- The feedback database **expires after 30 days** on the free plan and has **no automatic backups**. It is not a reliable long-term research archive. See [Render Free documentation](https://render.com/docs/free).
- Free web services sleep after inactivity and may take up to ~1 minute to wake up. They may restart at any time. Postgres remains separate during normal web restarts.
- Never publish the connection string, local database files or respondent-level records to GitHub.

## Blueprint preparation and activation

1. Open the [Render dashboard](https://dashboard.render.com/) in the correct workspace.
2. Select **New > Blueprint**, connect the GitHub repository `zevazakiah/StudySpot` (if not yet connected), and select its root `render.yaml`.
3. Review the planned resources: **one free Singapore-region web service and one free Singapore-region PostgreSQL database**. Ensure both show **Free**; do not approve any unexpected paid plan.
4. Approve the plan yourself in Render. This creates externally reachable resources. Wait for Render to report deployed and healthy.
5. In the service dashboard, copy the **actual** HTTPS URL; never assume a guessed `.onrender.com` hostname.
6. Confirm readiness with the read-only check below. Check on a phone over cellular data as well as a desktop browser before recruiting participants.

### Read-only smoke test

From the `StudySpot_Phase2_Rev` directory:

```powershell
python scripts/smoke_deployed.py https://<actual-deployment-host>
```

The script checks `/api/health`, `/api/ready`, 60 places, ML segments and the public feedback summary; **it never writes artificial feedback**. Expected `feedback_storage` is `postgresql`.

To check data survive a restart, submit **one genuine rating** from the same browser, restart the **web service only** (not Postgres), then reopen the venue detail and confirm the aggregate remains. Immediately use the withdrawal button if this was only a consented manual test.

## Consent and practical research limitations

- Only invite people who have actually visited the selected venue, and ask them to check the voluntary research-use consent box.
- A browser identifier is pseudonymous, not proof of an individual. Visits and academic identity are not verified. The in-memory submission throttle is *not* a complete anti-abuse defense.
- Respondents can withdraw their rating on the same browser. Automatic expiry is 90 days, but the free database **may expire sooner (30 days from creation)**.
- No login, personal names, emails or exact respondent addresses are solicited.
- The aggregate score is **descriptive feedback**, not an externally evaluated ML accuracy metric. No live occupancy is claimed.
- Render may log request metadata, such as source IP address, for operating the service. The application does not write IP addresses to its own feedback database.
- Before a broader or longer-running public study, move to a reliably backed-up persistent datastore and document the actual retention/deletion policy for participants.

## Operational checks

| Check | Expected |
| --- | --- |
| `GET /api/ready` | HTTP 200 with `feedback_storage: postgresql` |
| `GET /api/places` | Exactly 60 source places |
| `GET /api/ml/summary` | Fitted K-Means report from 60 places |
| `GET /api/places/1/feedback` | Real aggregate only; no individual identifiers |
| Submit feedback | Requires checkbox confirming visit **and** research consent |
| Withdraw feedback | Only current browser's venue rating is deleted |
| Restart web instance | Real feedback survives because PostgreSQL stores it |
| Delete/reset PostgreSQL | **Destructive**; never do this as a smoke test |

## Budget and expiry reminder

The `render.yaml` Blueprint specifies `plan: free` for *both* resources. Render may change availability or constraints; always review the plan before approval. No paid upgrade or payment is authorized by this repository. Free PostgreSQL expires **30 days after creation** and may then become inaccessible. Decide on a durable paid or alternative compliant archive **before** collecting valuable long-term research responses.
