# Cleanup Plan
1. Move discarded frontends to `archive/frontends-discarded/`:
   - `bluemetrics-landing`, `bluemetrics-scada`, `bluemetrics-scada-v2`, `bluemetrics-scada-v3`, `epanet-js`, `epanet-js-repo`, `epanet-js-toolkit-repo`, `model-view`, `watermain-shutdown`.
2. Move old documentation to `archive/docs/`:
   - `00-*.md`, `06-*.md`, `07-*.md`, `08-*.md`, `AUDITORIA_*.md`, `ESTADO_*.md`
3. Move database backups and raw outputs to `archive/db-backups/`:
   - `backup.sql`, `pre_demo_v8.sql`, `db_nodos*.txt`, `tmp_security.sql`, `update_admin.sql`
4. Move temp logs and outputs to `archive/logs-temp/`:
   - `temp.bin`, `temp.inp`, `temp.rpt`, `log_error.txt`, `ps_output.txt`
5. Move loose scripts to `scripts/`:
   - `fix_hash.py`, `query_db.py`, `test_api.py`, `test_auth.py`, `test_hash.py`
6. Move `src/main.py` to `scripts/legacy_cli.py` to avoid entrypoint confusion with `src/api/main.py`.
7. Update `docker-compose.yml` mounts to prevent injecting frontend node_modules into python backend.
