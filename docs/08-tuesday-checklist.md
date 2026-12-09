# Real build checklist (Tuesday 8 Dec 2026)

> **Done.** The real build, the tests and the teardown were completed on 8 to 9 December 2026. Kept as the plan that was followed; the results are in the README and `docs/reports/`.

## Night before (Monday)
- [ ] Phone charged, hotspot plan has data, laptop on charger. Choose one spot and do not move.
- [ ] Apply the DNS fix once on the hotspot connection: `nmcli connection modify "Redmi A3x" ipv4.dns "1.1.1.1 8.8.8.8" ipv4.ignore-auto-dns yes` then reconnect once.
- [ ] Sign in as your IAM user (not root). New MFA registered on root.
- [ ] Cost Explorer: daily view for the last 7 days, group by Region and Service. Nothing should be running from the rehearsal.
- [ ] Screenshots from the rehearsal committed (`03-terraform`, `13-cost`).
- [ ] `git pull`, unzip the update, `bash scripts/preflight.sh` passes.

## Start of day
1. `bash scripts/preflight.sh` (repeat after any network drop).
2. Set `AWS_ROLE_ARN` only after apply (the pipeline reads it).
3. `terraform plan` then `apply` (about 20 to 25 minutes). If apply errors, run `plan` again before anything else; never delete state.
4. Stages 4 to 7, then tests 1 to 5, then teardown. Stop for a break only after a stage finishes.

## Rules for the day
- IP changed or `kubectl` times out: `preflight.sh`, fix `my_ip_cidr`, apply.
- `errored.tfstate` appears: `terraform state push errored.tfstate`.
- Check Billing every 2 hours. Planning rate is about $1 to $1.50/hour.
- Teardown the same day, then `scripts/verify-clean.sh`, then screenshot, then `scripts/destroy-state.sh` last.
